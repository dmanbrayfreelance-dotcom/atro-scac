"""
Focused regression tests for the P0 corrections (guard detection, reference matching,
input validation, reference-graph consistency, paper Eq. 1 voting).

Run:  python -m pytest tests -q
Uses the real FastAPI app in-process; scan-history writes are disabled.
"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))

import storage  # noqa: E402

storage.save_history_entry = lambda entry: entry
import main  # noqa: E402
from extractor import is_access_control_condition, validate_solidity  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from similarity_engine import ASTROSimilarityEngine  # noqa: E402

client = TestClient(main.app)
H = "// SPDX-License-Identifier: MIT\npragma solidity ^0.8.20;\n"


def analyze(src):
    r = client.post("/api/analyze", json={"source_code": src, "filename": "t.sol"})
    assert r.status_code == 200, r.text
    return r.json()


def verdicts(src):
    return {f["function_name"]: f["verdict"] for f in analyze(src)["function_results"]}


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


# ---------------- P0.1 guard detection ----------------
@pytest.mark.parametrize("cond,expected", [
    ("msg.sender == owner", True),
    ("owner() != _msgSender()", True),
    ("hasRole(MINTER_ROLE, msg.sender)", True),
    ("authorized[msg.sender]", True),
    ("balances[msg.sender] >= amount", False),
    ("stakes[msg.sender] > 0", False),
    ("msg.sender != address(0)", False),
    ("msg.value > 0", False),
    ("!hasVoted[msg.sender]", False),
    ("amount <= address(this).balance", False),
    ("tx.origin == owner", False),          # SWC-115: phishable, not caller authorization
    ("owner == tx.origin", False),
    ("authorized[tx.origin]", False),
])
def test_guard_condition_classification(cond, expected):
    assert is_access_control_condition(cond) is expected


def test_balance_check_is_not_authorization():
    # Previously reported SAFE because `msg.sender` appeared in the require.
    assert verdicts(read("test_contracts/edge_balance_check_drain.sol"))["emergencyWithdraw"] == "VULNERABLE"


def test_modifier_with_if_revert_is_recognised_as_guard():
    v = verdicts(read("test_contracts/edge_modifier_if_revert.sol"))
    assert v == {"transferOwnership": "SAFE", "withdraw": "SAFE"}


# ---------------- ownership transfer: safe vs vulnerable ----------------
def test_transfer_ownership_vulnerable_and_safe():
    assert verdicts(read("data/samples/vuln_roi_transfer_ownership.sol"))["transferOwnership"] == "VULNERABLE"
    assert verdicts(read("data/samples/safe_ownable_vault.sol"))["transferOwnership"] == "SAFE"
    assert verdicts(read("test_contracts/missing_msg_sender_check.sol"))["transferOwnership"] == "VULNERABLE"


# ---------------- P0.2 reference matching ----------------
def test_user_functions_not_flagged_without_reference():
    v = verdicts(read("data/samples/vuln_roi_transfer_ownership.sol"))
    assert v["invest"] == "INSUFFICIENT_REFERENCE"
    assert v["claimRewards"] == "INSUFFICIENT_REFERENCE"
    v = verdicts(read("test_contracts/edge_user_functions.sol"))
    # vote / claimRefund have no counterpart; deposit is now assessed against the verbatim WETH9 deposit.
    assert v == {"deposit": "SAFE", "vote": "INSUFFICIENT_REFERENCE", "claimRefund": "INSUFFICIENT_REFERENCE"}


def test_insufficient_reference_is_not_safe_in_summary():
    res = analyze(H + "contract P { mapping(uint=>uint) v; function vote(uint id) external { v[id] += 1; } }")
    fr = res["function_results"][0]
    assert fr["verdict"] == "INSUFFICIENT_REFERENCE"
    assert fr["risk_assessed"] is False and fr["severity"] == "Not Assessed"
    s = res["executive_summary"]
    assert s["verdict"] == "INCONCLUSIVE"
    assert s["safe_functions_count"] == 0 and s["insufficient_reference_count"] == 1


# ---------------- P0.3 validation ----------------
@pytest.mark.parametrize("src", [
    "this is not solidity at all {{{ ;;",
    H + "contract A { function f( public { x = ; }",
    H + "uint x = 1;",
    H + 'contract A { string s = "unterminated; }',
])
def test_invalid_solidity_rejected(src):
    r = client.post("/api/analyze", json={"source_code": src})
    assert r.status_code == 422
    assert r.json()["detail"].startswith("Invalid Solidity input")


def test_empty_and_upload_validation():
    assert client.post("/api/analyze", json={"source_code": "   "}).status_code == 400
    r = client.post("/api/analyze/upload", files={"file": ("bad.sol", b"contract {{", "text/plain")})
    assert r.status_code == 422
    assert validate_solidity(read("data/samples/safe_ownable_vault.sol")) is None


# ---------------- P0.4 reference graph consistency ----------------
def test_stored_reference_graphs_match_builder():
    for ref in storage.get_reference_contracts():
        rebuilt = storage.build_reference_acfg(ref)
        assert ref["acfg"]["nodes"] == rebuilt["nodes"], ref["id"]
        assert ref["acfg"]["edges"] == rebuilt["edges"], ref["id"]


# ---------------- P0.5 Eq. 1 voting ----------------
def _eval(sim_orig, sim_patch, vote):
    return {"sim_orig": sim_orig, "sim_patch": sim_patch, "vote": vote}


def test_eq1_aggregation_rules():
    agg = ASTROSimilarityEngine.aggregate_votes
    assert agg([])[0] == "INSUFFICIENT_REFERENCE"
    assert agg([_eval(0.5, 0.6, 0)])[0] == "INCONCLUSIVE"           # no evidence => not SAFE
    assert agg([_eval(0.6, 0.9, 1)])[0] == "VULNERABLE"
    assert agg([_eval(0.9, 0.0, -1)])[0] == "SAFE"
    # M even: lowest-similarity vote dropped (0.81 VULN dropped, 0.95 SAFE kept)
    assert agg([_eval(0.95, 0.0, -1), _eval(0.5, 0.81, 1)])[0] == "SAFE"


def test_guard_keyword_cannot_override_similarity():
    # Target has an authorization guard but no audited counterpart: must not be called SAFE.
    src = H + """contract A { address owner; uint x;
      function configureOracle(uint v) external { require(msg.sender == owner); x = v; } }"""
    assert verdicts(src)["configureOracle"] == "INSUFFICIENT_REFERENCE"


def test_vulnerable_pattern_is_supplementary_only():
    res = analyze(read("data/samples/vuln_unprotected_withdraw.sol"))
    fr = next(f for f in res["function_results"] if f["function_name"] == "withdraw")
    assert fr["verdict"] == "VULNERABLE" and fr["vote_sum"] > 0  # decided by audited-reference votes
    assert fr["matched_vulnerable_pattern"] is not None
    assert "Not used for the verdict" in fr["matched_vulnerable_pattern"]["comparison_notes"]


# ---------------- full pipeline smoke ----------------
@pytest.mark.parametrize("sample", [s["filename"] for s in storage.get_samples()])
def test_samples_pipeline_runs(sample):
    res = analyze(storage.get_sample_by_id(sample)["source_code"])
    assert res["executive_summary"]["verdict"] in ("SAFE", "VULNERABLE", "INCONCLUSIVE")
    for fr in res["function_results"]:
        assert fr["verdict"] in ("SAFE", "VULNERABLE", "INCONCLUSIVE", "INSUFFICIENT_REFERENCE")
        assert fr["acfg"]["nodes"][0]["type"] == "ENTRY"


def test_treasury_withdraw_detected_after_t7():
    # Was a P0 false negative (SAFE) caused by size-biased, node-only similarity; fixed by P1 T7.
    assert verdicts(read("test_contracts/unprotected_treasury_drain.sol"))["withdraw"] == "VULNERABLE"


# ======================= P1 =======================
def _linear(types, guard_idx=()):
    nodes = [{"id": i, "type": t, "code": t, "is_guard": i in guard_idx, "reads_sender": i in guard_idx,
              "modifies_state": t == "STATE_ASSIGN"} for i, t in enumerate(types)]
    edges = [[i, i + 1] for i in range(len(types) - 1)]
    return {"nodes": nodes, "edges": edges}


def test_t7_similarity_symmetric_and_uses_edges():
    a = _linear(["ENTRY", "IF", "REVERT", "ENDIF", "STATE_ASSIGN", "RETURN"], guard_idx=(1, 2, 3))
    b = _linear(["ENTRY", "STATE_ASSIGN", "RETURN"])
    s_ab, _ = ASTROSimilarityEngine.compute_graph_similarity(a, b)
    s_ba, _ = ASTROSimilarityEngine.compute_graph_similarity(b, a)
    assert abs(s_ab - s_ba) < 1e-6                      # Dice normalisation is symmetric
    assert ASTROSimilarityEngine.compute_graph_similarity(a, a)[0] == pytest.approx(1.0)
    # Same nodes, reversed control flow => lower similarity (edge/order term matters)
    rev = {"nodes": a["nodes"], "edges": [[v, u] for u, v in a["edges"]]}
    assert ASTROSimilarityEngine.compute_graph_similarity(a, rev)[0] < 1.0


def test_t7_patch_raises_similarity_for_missing_guard():
    ref = storage.get_reference_contracts()
    oz_owner = next(r for r in ref if r["id"] == "ref-solmate-transferOwnership-02")
    res = analyze(read("test_contracts/missing_msg_sender_check.sol"))
    fr = res["function_results"][0]
    ev = ASTROSimilarityEngine.evaluate_against_audited_safe({}, fr["acfg"], oz_owner)
    assert ev["sim_patch"] > ev["sim_orig"] and ev["vote"] == 1


def test_t6_internal_helper_guard_is_inlined():
    res = analyze(read("test_contracts/edge_helper_guard.sol"))
    fr = res["function_results"][0]
    assert fr["verdict"] == "SAFE"
    assert fr["normalization_summary"]["inlined_calls"] == ["_checkOwner"]


def test_t6_imported_only_modifier_and_inherited_check():
    v = verdicts(H + """import "./Admin.sol";
      contract A is Admin { uint fee; function setFee(uint f) external onlyAdmin { fee = f; } }""")
    assert v["setFee"] != "VULNERABLE"
    v = verdicts(H + """import "@openzeppelin/contracts/access/Ownable.sol";
      contract B is Ownable { uint fee; function setFee(uint f) external { _checkOwner(); fee = f; } }""")
    assert v["setFee"] != "VULNERABLE"


def test_t3b_new_templates_have_honest_provenance_and_detect_escrow():
    synth = [r for r in storage.get_reference_contracts() if r["id"].startswith("ref-synth-")]
    assert len(synth) == 6
    for r in synth:
        assert r["template_origin"] == "synthetic"
        assert "Not independently audited" in r["audit_status"]
    v = verdicts(read("test_contracts/mixed_escrow_contract.sol"))
    assert v == {"releaseToSeller": "SAFE", "refundToBuyer": "VULNERABLE"}


def test_t11_reference_writes_restricted(monkeypatch):
    monkeypatch.setattr(storage, "add_reference_contract", lambda e: e)  # never touch the real DB
    body = {"contract_name": "X", "function_name": "kill", "signature": "kill()",
            "source_code": "function kill() public { require(msg.sender == owner); selfdestruct(payable(owner)); }"}
    monkeypatch.setenv("ASTRO_ADMIN_TOKEN", "s3cret")
    assert client.post("/api/audit-db", json=body).status_code == 403
    r = client.post("/api/audit-db", json=body, headers={"X-ASTRO-Admin-Token": "s3cret"})
    assert r.status_code == 200 and r.json()["entry"]["template_origin"] == "user_submitted"
    assert r.json()["entry"]["acfg"]["nodes"][0]["type"] == "ENTRY"  # graph always rebuilt server-side
    monkeypatch.delenv("ASTRO_ADMIN_TOKEN")
    assert client.post("/api/audit-db", json={**body, "source_code": ""}).status_code == 422


def test_t11_cors_no_wildcard():
    evil = client.options("/api/analyze", headers={"Origin": "https://evil.example",
                                                   "Access-Control-Request-Method": "POST"})
    assert evil.headers.get("access-control-allow-origin") is None
    ok = client.options("/api/analyze", headers={"Origin": "http://localhost:5173",
                                                 "Access-Control-Request-Method": "POST"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_t13_risk_is_evidence_based_not_name_based():
    body = "require(newOwner != address(0)); owner = newOwner; }"
    a = analyze(H + "contract A { address owner; function transferOwnership(address newOwner) public { " + body + " }")
    b = analyze(H + "contract B { address owner; function setOwner(address newOwner) public { " + body + " }")
    fa, fb = a["function_results"][0], b["function_results"][0]
    assert fa["verdict"] == fb["verdict"] == "VULNERABLE"
    # The risk formula ignores the name; the only residual effect is the ENTRY node's code tokens inside
    # node similarity (15 % token-overlap component), which moves the score by a point or two at most.
    if fa["matched_audited_ref"]["ref_id"] == fb["matched_audited_ref"]["ref_id"]:
        assert abs(fa["risk_score"] - fb["risk_score"]) <= 3
    assert 0 < fa["risk_score"] <= 100 and fa["risk_assessed"] is True
    un = analyze(H + "contract C { uint x; function vote(uint v) external { x = v; } }")["function_results"][0]
    assert un["risk_assessed"] is False and un["severity"] == "Not Assessed"


# ======================= Final phase =======================
def _graph(src, name):
    from extractor import SolidityExtractor
    from graph_builder import ACFGBuilder
    ex = SolidityExtractor(src)
    fn = next(f for f in ex.all_functions if f.name == name)
    return ACFGBuilder(ex.modifiers, {f.name: f for f in ex.all_functions}).build_acfg(fn)


def test_caller_scope_dataflow_marks_pull_payment_not_drain():
    pull = _graph(H + """contract A { mapping(address=>uint) bal;
      function withdraw(uint a) external { require(bal[msg.sender] >= a); bal[msg.sender] -= a; payable(msg.sender).transfer(a); } }""", "withdraw")
    drain = _graph(H + """contract B { uint reserve;
      function withdraw(uint a) external { require(a <= address(this).balance); reserve -= a; payable(msg.sender).transfer(a); } }""", "withdraw")
    scoped = lambda g: {n["type"]: n["caller_scoped"] for n in g["nodes"] if n["type"] in ("IF", "STATE_ASSIGN", "CALL_EXTERNAL")}
    assert scoped(pull) == {"IF": True, "STATE_ASSIGN": True, "CALL_EXTERNAL": True}
    assert scoped(drain) == {"IF": False, "STATE_ASSIGN": False, "CALL_EXTERNAL": False}


def test_low_level_call_is_external_call_node():
    g = _graph(H + 'contract A { function f(address payable to) external { (bool ok, ) = to.call{value: 1}(""); require(ok); } }', "f")
    assert [n["type"] for n in g["nodes"]][1] == "CALL_EXTERNAL"


def test_user_withdraw_of_own_balance_vs_drains():
    assert verdicts(read("test_contracts/heldout/heldout_user_vault.sol"))["withdraw"] == "SAFE"
    assert verdicts(read("test_contracts/edge_balance_check_drain.sol"))["emergencyWithdraw"] == "VULNERABLE"
    assert verdicts(read("data/samples/vuln_unprotected_withdraw.sol"))["withdraw"] == "VULNERABLE"


def test_verbatim_references_have_source_and_honest_status():
    refs = storage.get_reference_contracts()
    verbatim = [r for r in refs if r.get("template_origin") == "verbatim"]
    assert len(verbatim) == 12  # 9 original + 3 OpenZeppelin v4.9.3 references added in the final round
    for r in verbatim:
        assert r["source_url"].startswith("https://github.com/") and r["license"] in ("MIT", "GPL-3.0")
        assert "does not claim" in r["audit_status"] or "No audit report was verified" in r["audit_status"]
    assert all(r.get("template_origin") in ("verbatim", "synthetic", "paraphrased") for r in refs)
    oz = next(r for r in refs if r["id"] == "ref-real-oz493-transferOwnership")
    assert oz["acfg"]["normalization_summary"]["inlined_calls"] == ["_checkOwner"]  # onlyOwner -> _checkOwner()


def test_parser_state_variables_exclude_locals_and_handle_types():
    from extractor import SolidityExtractor
    src = H + """contract T { address public owner; mapping(address => mapping(address => uint256)) public allowance;
      uint256[] public list; IERC20 public token; address payable public treasury; uint8 private constant DEC = 18;
      struct S { uint a; } event Ev(uint x); error Er();
      function f(uint x) external { uint256 local = x; allowance[msg.sender][owner] = x; list.push(x); g(); if (owner == msg.sender) {} }
      function g() internal { owner = address(0); } }"""
    ex = SolidityExtractor(src)
    names = {s.name: s.var_type for s in ex.state_variables["T"]}
    assert names == {"owner": "address", "allowance": "mapping", "list": "uint256[]", "token": "IERC20",
                     "treasury": "address payable", "DEC": "uint8"}
    fns = {f.name: f for f in ex.all_functions}
    assert sorted(fns["f"].state_writes) == ["allowance", "list"]   # `owner ==` is a read, not a write
    assert fns["g"].state_writes == ["owner"]
    assert fns["f"].internal_calls == ["g"]                          # forward reference resolved


def test_structural_relationships_exposed_in_api():
    res = analyze(read("test_contracts/edge_helper_guard.sol"))
    rels = res["contract_structures"]["HelperGuardedFees"]["relationships"]
    kinds = {(r["source"], r["type"], r["target"]) for r in rels}
    assert ("setFee", "CALLS_INTERNAL", "_checkOwner") in kinds
    assert ("setFee", "MODIFIES_STATE", "fee") in kinds
    vault = analyze(read("test_contracts/protected_modifier_vault.sol"))["contract_structures"]
    rels = next(iter(vault.values()))["relationships"]
    assert any(r["type"] == "APPLIES_MODIFIER" and r["target"].startswith("onlyOwner") for r in rels)
