import os
import re
import sys
import traceback
import hmac
from typing import List, Dict, Any, Optional
from datetime import datetime

from fastapi import FastAPI, HTTPException, UploadFile, File, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from extractor import (SolidityExtractor, match_candidate_functions, validate_solidity, grammar_check,
                       is_tx_origin_check)
from graph_builder import ACFGBuilder
from similarity_engine import ASTROSimilarityEngine
import storage

app = FastAPI(
    title="ASTRO: Smart Contract Access Control Auditor API",
    description="Vulnerability detection in smart contracts via ACFG graph similarity comparison",
    version="1.1.0"
)

# CORS: explicit allow-list (override with ASTRO_ALLOWED_ORIGINS="https://a.app,https://b.app").
# No wildcard; credentials are not used by the frontend, so they are not allowed.
DEFAULT_ORIGINS = [
    "https://astro-scac.vercel.app",
    "http://localhost:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:5174",
]
ALLOWED_ORIGINS = [o.strip() for o in os.environ.get("ASTRO_ALLOWED_ORIGINS", "").split(",") if o.strip()] or DEFAULT_ORIGINS
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-ASTRO-Admin-Token"],
)

LOCAL_CLIENTS = {"127.0.0.1", "::1", "localhost", "testclient"}


def _authorize_reference_write(request: Request) -> None:
    """
    Reference-DB writes change detection results, so they are restricted:
      * if ASTRO_ADMIN_TOKEN is set, the X-ASTRO-Admin-Token header must match it;
      * otherwise writes are accepted only from the local machine (local development).
    """
    token = os.environ.get("ASTRO_ADMIN_TOKEN")
    if token:
        if not hmac.compare_digest(request.headers.get("X-ASTRO-Admin-Token", ""), token):
            raise HTTPException(status_code=403, detail="Reference database writes require a valid admin token.")
        return
    client_host = request.client.host if request.client else ""
    if client_host not in LOCAL_CLIENTS:
        raise HTTPException(status_code=403, detail="Reference database writes are disabled on this deployment.")


def _reference_view(ref: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Provenance fields of a stored reference, returned with each comparison."""
    ref = ref or {}
    return {
        "reference_class": ref.get("reference_class") or storage.reference_class_of(ref),
        "template_origin": ref.get("template_origin"),
        "source_url": ref.get("source_url"),
        "audit_status": ref.get("audit_status"),
        "acfg": ref.get("acfg"),  # the reference's own stored graph (never the target's)
    }


def _weak_guards(fn, modifiers_db: Dict[str, Dict[str, Any]]) -> List[str]:
    """tx.origin-based identity checks in the function body or its modifiers (phishable; SWC-115)."""
    found = []
    bodies = [fn.body_raw] + [modifiers_db.get(m.split("(")[0].strip(), {}).get("body", "") for m in fn.modifiers]
    for body in bodies:
        for m in re.finditer(r'\b(require|assert|if)\s*\(', body or ""):
            depth, i = 0, m.end() - 1
            while i < len(body):
                depth += body[i] == "("
                depth -= body[i] == ")"
                if depth == 0:
                    break
                i += 1
            cond = body[m.end():i]
            if is_tx_origin_check(cond):
                found.append(f"{m.group(1)}({cond.strip()})")
    return found


class AnalyzeRequest(BaseModel):
    source_code: str
    contract_name: Optional[str] = None
    filename: Optional[str] = "Contract.sol"


class AuditDBEntry(BaseModel):
    contract_name: str
    function_name: str
    signature: str
    category: Optional[str] = "audited_safe"  # "audited_safe" or "known_vulnerable"
    parameters: Optional[List[str]] = []
    visibility: Optional[str] = "public"
    is_state_mutating: Optional[bool] = True
    guard_type: Optional[str] = "onlyOwner"
    guard_code: Optional[str] = ""
    vulnerability_type: Optional[str] = ""
    severity: Optional[str] = "Critical"
    description: Optional[str] = ""
    source_code: Optional[str] = ""
    acfg: Optional[Dict[str, Any]] = None


@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "service": "ASTRO Smart Contract Auditor API",
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }


@app.get("/api/samples")
def list_samples():
    return storage.get_samples()


@app.get("/api/samples/{sample_id}")
def get_sample(sample_id: str):
    sample = storage.get_sample_by_id(sample_id)
    if not sample:
        raise HTTPException(status_code=404, detail="Sample not found")
    return sample


@app.get("/api/audit-db")
def list_audit_db():
    return storage.get_reference_contracts()


@app.post("/api/audit-db")
def create_audit_db_entry(entry: AuditDBEntry, request: Request):
    _authorize_reference_write(request)
    entry_dict = entry.model_dump()
    # The ACFG is always generated from source with the shared builder (client-supplied graphs are ignored),
    # so stored references stay consistent with the pipeline.
    if not (entry_dict.get("source_code") or "").strip():
        raise HTTPException(status_code=422, detail="source_code is required to build the reference graph.")
    if len(entry_dict["source_code"]) > 20_000:
        raise HTTPException(status_code=422, detail="Reference source_code is too large (max 20 KB).")
    try:
        entry_dict["acfg"] = storage.build_reference_acfg(entry_dict)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Could not build a reference graph: {e}")
    entry_dict["template_origin"] = "user_submitted"
    entry_dict["reference_class"] = ("known_vulnerable" if entry_dict.get("category") == "known_vulnerable"
                                     else "user_submitted")
    entry_dict["audit_status"] = "Not independently audited (user-submitted)."

    saved = storage.add_reference_contract(entry_dict)
    return {"status": "success", "entry": saved}


@app.get("/api/history")
def list_history():
    return storage.get_history()


@app.post("/api/analyze")
def analyze_contract(req: AnalyzeRequest):
    source_code = req.source_code.strip()
    if not source_code:
        raise HTTPException(status_code=400, detail="Solidity source code cannot be empty.")
    validation_error = validate_solidity(source_code)
    if validation_error:
        raise HTTPException(status_code=422, detail=f"Invalid Solidity input: {validation_error}")
    syntax = grammar_check(source_code)  # cached: same parse as in validate_solidity
    syntax_validation = {"engine": syntax["engine"], "status": syntax["status"],
                         "errors": [f"line {l}:{c + 1} {m}" for l, c, m in syntax["errors"]]}

    try:
        # 1. Parse Solidity & extract structural AST metadata
        extractor = SolidityExtractor(source_code)
        candidates = extractor.candidate_functions

        if not candidates:
            return {
                "scan_id": f"scan-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
                "timestamp": datetime.utcnow().isoformat() + "Z",
                "filename": req.filename,
                "executive_summary": {
                    "verdict": "SAFE",
                    "overall_risk_score": 0,
                    "overall_severity": "None",
                    "total_functions_analyzed": 0,
                    "vulnerable_functions_count": 0,
                    "safe_functions_count": 0,
                    "message": "No externally callable state-modifying functions detected in the provided contract."
                },
                "contract_relationships": {},
                "function_results": [],
                "contracts_detected": list(extractor.contracts.keys()),
                "syntax_validation": syntax_validation
            }

        # 2. Retrieve audited reference database (both safe templates and known vulnerable patterns)
        reference_db = storage.get_reference_contracts()
        safe_refs_all = [r for r in reference_db if r.get("category", "audited_safe") == "audited_safe"]
        vuln_refs_all = [r for r in reference_db if r.get("category") == "known_vulnerable"]
        refs_by_id = {r.get("id"): r for r in reference_db}

        # 3. Build ACFGs, map relationships, and run dual reference comparisons
        builder = ACFGBuilder(extractor.modifiers, {f.name: f for f in extractor.all_functions})
        function_results = []
        vuln_count = 0
        safe_count = 0
        inconclusive_count = 0
        insufficient_count = 0
        max_risk_score = 0
        overall_severity = "None"

        # Contract structure summary (functions, modifiers, state variables, relationships)
        contract_structures = {
            c_name: extractor.get_contract_summary(c_name)
            for c_name in extractor.contracts.keys()
        }

        # Match candidates against reference DB
        matched_pairs = match_candidate_functions(candidates, reference_db)

        for cand_fn, matched_refs in matched_pairs:
            cand_dict = cand_fn.to_dict()
            cand_acfg = builder.build_acfg(cand_fn)

            # Separate matched references by category. No fallback to the whole DB: a function without
            # an audited counterpart is reported as INSUFFICIENT_REFERENCE (paper: unmatched => not assessed).
            safe_refs_pool = [r for r in matched_refs if r.get("category", "audited_safe") == "audited_safe"]
            vuln_refs_pool = [r for r in matched_refs if r.get("category") == "known_vulnerable"]

            # A. Evaluate against audited safe templates
            safe_evaluations = []
            for s_ref in safe_refs_pool:
                eval_res = ASTROSimilarityEngine.evaluate_against_audited_safe(
                    cand_func=cand_dict,
                    cand_acfg=cand_acfg,
                    ref_entry=s_ref
                )
                safe_evaluations.append(eval_res)

            verdict, vote_sum, confidence, best_safe_eval = ASTROSimilarityEngine.aggregate_votes(safe_evaluations)

            # B. Evaluate against known vulnerable exploit patterns
            vuln_evaluations = []
            for v_ref in vuln_refs_pool:
                v_res = ASTROSimilarityEngine.evaluate_against_vulnerable_pattern(
                    cand_func=cand_dict,
                    cand_acfg=cand_acfg,
                    vuln_entry=v_ref
                )
                vuln_evaluations.append(v_res)

            best_vuln_eval = max(vuln_evaluations, key=lambda x: x.get("sim_orig", 0)) if vuln_evaluations else None
            if best_vuln_eval:
                best_vuln_eval = {**best_vuln_eval, **_reference_view(refs_by_id.get(best_vuln_eval.get("ref_id")))}

            # Known-vulnerable pattern similarity is returned as supplementary evidence only; it never
            # overrides the audited-reference voting result.

            # C. Severity Classification & Risk Score
            risk_score, severity = ASTROSimilarityEngine.calculate_risk_score(
                function_name=cand_fn.name,
                verdict=verdict,
                confidence=confidence,
                best_eval=best_safe_eval,
                evaluations=safe_evaluations
            )

            # D. Secure Remediation & Actionable Guidance
            secure_remediation = ASTROSimilarityEngine.generate_remediation(
                function_name=cand_fn.name,
                best_eval=best_safe_eval,
                signature=cand_fn.signature
            )

            # E. Vulnerability Localization
            localization = ASTROSimilarityEngine.localize_vulnerability(cand_dict)
            weak_guards = _weak_guards(cand_fn, extractor.modifiers)
            localization["weak_guards"] = weak_guards
            if weak_guards:
                secure_remediation = {
                    **secure_remediation,
                    "actionable_steps": [
                        f"Replace the tx.origin check `{weak_guards[0]}` with a msg.sender-based check: "
                        f"tx.origin can be exploited by phishing contracts (SWC-115)."
                    ] + list(secure_remediation.get("actionable_steps", [])),
                }

            if verdict == "VULNERABLE":
                vuln_count += 1
            elif verdict == "SAFE":
                safe_count += 1
            elif verdict == "INSUFFICIENT_REFERENCE":
                insufficient_count += 1
            else:
                inconclusive_count += 1
            risk_assessed = verdict in ("VULNERABLE", "SAFE")

            if risk_score > max_risk_score:
                max_risk_score = risk_score
                overall_severity = severity

            ref_summary = None
            if best_safe_eval:
                ref_summary = {
                    "ref_id": best_safe_eval.get("ref_id"),
                    "contract_name": best_safe_eval.get("ref_contract"),
                    "function_name": best_safe_eval.get("ref_function"),
                    "guard_type": best_safe_eval.get("ref_guard_type"),
                    "guard_code": best_safe_eval.get("ref_guard_code"),
                    "sim_orig": best_safe_eval.get("sim_orig"),
                    "sim_patch": best_safe_eval.get("sim_patch"),
                    "delta_sim": best_safe_eval.get("delta_sim"),
                    "inserted_guard": best_safe_eval.get("inserted_guard"),
                    "reason": best_safe_eval.get("reason"),
                    "structural_comparison": best_safe_eval.get("structural_comparison"),
                    "node_mapping": best_safe_eval.get("mapping_orig" if verdict == "SAFE" else "mapping_patch", []),
                    # Sim_orig is computed on (target, reference) and Sim_patch on (patched target, reference);
                    # both mappings are returned so the UI can show the one matching the displayed graphs.
                    "node_mapping_orig": best_safe_eval.get("mapping_orig", []),
                    "node_mapping_patch": best_safe_eval.get("mapping_patch", []),
                    **_reference_view(refs_by_id.get(best_safe_eval.get("ref_id"))),
                }

            fn_summary = {
                "contract_name": cand_fn.contract_name,
                "function_name": cand_fn.name,
                "signature": cand_fn.signature,
                "visibility": cand_fn.visibility,
                "mutability": cand_fn.mutability,
                "modifiers": cand_fn.modifiers,
                "verdict": verdict,
                "risk_score": risk_score,
                "risk_assessed": risk_assessed,
                "severity_classification": severity,
                "severity": severity,
                "confidence": confidence,
                "vote_sum": vote_sum,
                "target_has_guard": best_safe_eval["target_has_guard"] if best_safe_eval else False,
                "acfg": cand_acfg,
                "patched_acfg": best_safe_eval.get("patched_acfg") if best_safe_eval else None,
                "pruning_summary": cand_acfg.get("pruning_summary", {}),
                "normalization_summary": cand_acfg.get("normalization_summary", {}),
                "vulnerability_localization": localization,
                "secure_remediation": secure_remediation,
                "remediation": secure_remediation,  # backward compatibility
                "weak_guards": weak_guards,
                "matched_audited_ref": ref_summary,
                "matched_vulnerable_pattern": best_vuln_eval,
                "best_reference": ref_summary,  # backward compatibility
            }
            function_results.append(fn_summary)

        # 4. Overall Contract Executive Summary
        unassessed = inconclusive_count + insufficient_count
        if vuln_count > 0:
            overall_verdict = "VULNERABLE"
            message = (f"ASTRO graph-similarity analysis flagged {vuln_count} function(s) as missing access control."
                       + (f" {unassessed} function(s) could not be assessed." if unassessed else ""))
        elif unassessed > 0:
            overall_verdict = "INCONCLUSIVE"
            message = (f"No vulnerable function detected, but {unassessed} of {len(candidates)} function(s) could not be "
                       f"assessed ({insufficient_count} without a matching audited reference, "
                       f"{inconclusive_count} inconclusive). This is not a SAFE verdict.")
        else:
            overall_verdict = "SAFE"
            message = "All analyzed state-modifying functions match audited access-control references."
        scan_id = f"scan-{datetime.utcnow().strftime('%Y%m%d%H%M%S%f')}"
        timestamp = datetime.utcnow().isoformat() + "Z"

        scan_record = {
            "id": scan_id,
            "timestamp": timestamp,
            "filename": req.filename or "Contract.sol",
            "executive_summary": {
                "verdict": overall_verdict,
                "overall_risk_score": max_risk_score,
                "overall_severity": overall_severity,
                "total_functions_analyzed": len(candidates),
                "vulnerable_functions_count": vuln_count,
                "safe_functions_count": safe_count,
                "inconclusive_functions_count": inconclusive_count,
                "insufficient_reference_count": insufficient_count,
                "message": message
            },
            "contract_structures": contract_structures,
            "function_results": function_results,
            "contracts_detected": list(extractor.contracts.keys()),
            "source_code_snippet": source_code[:500] + ("..." if len(source_code) > 500 else ""),
            "syntax_validation": syntax_validation
        }

        # 5. Persist to History
        storage.save_history_entry(scan_record)

        return scan_record

    except Exception as e:
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"ASTRO Analysis Pipeline encountered an error: {str(e)}"
        )


@app.post("/api/analyze/upload")
async def analyze_file_upload(file: UploadFile = File(...)):
    content = await file.read()
    try:
        source_code = content.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="Uploaded file must be a UTF-8 text/Solidity file.")
    req = AnalyzeRequest(source_code=source_code, filename=file.filename)
    return analyze_contract(req)


# ==========================================
# Production Static Files & SPA Fallback
# ==========================================
FRONTEND_DIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frontend", "dist")
FRONTEND_ASSETS = os.path.join(FRONTEND_DIST, "assets")

if os.path.exists(FRONTEND_ASSETS):
    app.mount("/assets", StaticFiles(directory=FRONTEND_ASSETS), name="assets")

if os.path.exists(FRONTEND_DIST):
    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path.startswith("api"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        dist_root = os.path.realpath(FRONTEND_DIST)
        file_path = os.path.realpath(os.path.join(dist_root, full_path))
        # Serve only files that resolve inside dist/ (blocks ../ and encoded traversal).
        if os.path.commonpath([dist_root, file_path]) == dist_root and os.path.isfile(file_path):
            return FileResponse(file_path)
        index_file = os.path.join(FRONTEND_DIST, "index.html")
        if os.path.exists(index_file):
            return FileResponse(index_file)
        raise HTTPException(status_code=404, detail="Frontend index.html not found")


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=False)
