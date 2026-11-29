import os
import sys
import time
import json

# Dynamically resolve repository root and backend path
repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
backend_dir = os.path.join(repo_root, 'backend')
sys.path.insert(0, backend_dir)

from extractor import SolidityExtractor, match_candidate_functions
from graph_builder import ACFGBuilder
from similarity_engine import ASTROSimilarityEngine
import storage

def audit_all_contracts():
    reference_db = storage.get_reference_contracts()
    safe_refs_all = [r for r in reference_db if r.get("category", "audited_safe") == "audited_safe"]
    vuln_refs_all = [r for r in reference_db if r.get("category") == "known_vulnerable"]

    test_contracts = [
        # Core Samples
        (os.path.join(repo_root, 'data', 'samples', 'vuln_roi_transfer_ownership.sol'), True, 'ROI_Transfer_Ownership'),
        (os.path.join(repo_root, 'data', 'samples', 'vuln_transfer_any_erc20.sol'), True, 'Transfer_Any_ERC20'),
        (os.path.join(repo_root, 'data', 'samples', 'vuln_unprotected_withdraw.sol'), True, 'Unprotected_Withdraw'),
        (os.path.join(repo_root, 'data', 'samples', 'safe_ownable_vault.sol'), False, 'Safe_Ownable_Vault'),
        (os.path.join(repo_root, 'data', 'samples', 'safe_access_control_token.sol'), False, 'Safe_Access_Control_Token'),
        # Supplementary Test Contracts
        (os.path.join(repo_root, 'test_contracts', 'missing_msg_sender_check.sol'), True, 'Missing_Msg_Sender_Check'),
        (os.path.join(repo_root, 'test_contracts', 'mixed_escrow_contract.sol'), True, 'Mixed_Escrow_Contract'),
        (os.path.join(repo_root, 'test_contracts', 'protected_inline_if_revert.sol'), False, 'Protected_Inline_If_Revert'),
        (os.path.join(repo_root, 'test_contracts', 'protected_modifier_vault.sol'), False, 'Protected_Modifier_Vault'),
        (os.path.join(repo_root, 'test_contracts', 'unprotected_mint_and_fee.sol'), True, 'Unprotected_Mint_And_Fee'),
        (os.path.join(repo_root, 'test_contracts', 'unprotected_treasury_drain.sol'), True, 'Unprotected_Treasury_Drain'),
    ]

    results = []
    tp = fp = tn = fn = 0
    total_time = 0.0

    print("="*80)
    print("ASTRO AUDIT: FULL TEST SUITE EXECUTION & VERIFICATION")
    print("="*80)

    for fpath, ground_truth_vuln, label in test_contracts:
        if not os.path.exists(fpath):
            print(f"Skipping {fpath}: file not found")
            continue

        with open(fpath, 'r', encoding='utf-8') as f:
            code = f.read()

        t_start = time.perf_counter()
        extractor = SolidityExtractor(code)
        candidates = extractor.candidate_functions
        builder = ACFGBuilder(extractor.modifiers)

        matched_pairs = match_candidate_functions(candidates, reference_db)
        contract_is_vuln = False
        max_risk = 0
        fn_details = []

        for cand_fn, matched_refs in matched_pairs:
            cand_dict = cand_fn.to_dict()
            cand_acfg = builder.build_acfg(cand_fn)

            safe_refs_pool = [r for r in matched_refs if r.get("category", "audited_safe") == "audited_safe"] or safe_refs_all
            vuln_refs_pool = [r for r in matched_refs if r.get("category") == "known_vulnerable"] or vuln_refs_all

            safe_evaluations = [
                ASTROSimilarityEngine.evaluate_against_audited_safe(cand_dict, cand_acfg, s_ref)
                for s_ref in safe_refs_pool
            ]
            verdict, vote_sum, confidence, best_safe_eval = ASTROSimilarityEngine.aggregate_votes(safe_evaluations)

            vuln_evaluations = [
                ASTROSimilarityEngine.evaluate_against_vulnerable_pattern(cand_dict, cand_acfg, v_ref)
                for v_ref in vuln_refs_pool
            ]
            best_vuln_eval = max(vuln_evaluations, key=lambda x: x.get("sim_orig", 0)) if vuln_evaluations else None

            if best_vuln_eval and best_vuln_eval.get("is_direct_pattern_match") and verdict != "SAFE":
                verdict = "VULNERABLE"
                confidence = max(confidence, best_vuln_eval.get("sim_orig", 0.85))

            risk_score, severity = ASTROSimilarityEngine.calculate_risk_score(cand_fn.name, verdict, confidence, best_safe_eval)
            remediation = ASTROSimilarityEngine.generate_remediation(cand_fn.name, best_safe_eval, cand_fn.signature)
            localization = ASTROSimilarityEngine.localize_vulnerability(cand_dict)

            if verdict == "VULNERABLE":
                contract_is_vuln = True
            if risk_score > max_risk:
                max_risk = risk_score

            fn_details.append({
                "name": cand_fn.name,
                "signature": cand_fn.signature,
                "verdict": verdict,
                "risk_score": risk_score,
                "severity": severity,
                "sim_orig": best_safe_eval.get("sim_orig") if best_safe_eval else 0,
                "sim_patch": best_safe_eval.get("sim_patch") if best_safe_eval else 0,
                "gain": best_safe_eval.get("delta_sim") if best_safe_eval else 0,
                "pruning": cand_acfg.get("pruning_summary"),
                "normalization": cand_acfg.get("normalization_summary"),
                "localization": localization,
                "remediation": remediation.get("recommended_guard")
            })

        t_elapsed = (time.perf_counter() - t_start) * 1000 # ms
        total_time += t_elapsed

        # Classification stats
        if ground_truth_vuln:
            if contract_is_vuln:
                tp += 1
                classification = "TP (True Positive)"
            else:
                fn += 1
                classification = "FN (False Negative)"
        else:
            if contract_is_vuln:
                fp += 1
                classification = "FP (False Positive)"
            else:
                tn += 1
                classification = "TN (True Negative)"

        res = {
            "name": label,
            "ground_truth": "VULNERABLE" if ground_truth_vuln else "SAFE",
            "predicted": "VULNERABLE" if contract_is_vuln else "SAFE",
            "max_risk": max_risk,
            "classification": classification,
            "time_ms": round(t_elapsed, 2),
            "functions": fn_details
        }
        results.append(res)
        print(f"[{classification}] {label:<28} | GT: {'VULN' if ground_truth_vuln else 'SAFE':<4} | Pred: {'VULN' if contract_is_vuln else 'SAFE':<4} | Risk: {max_risk:>2} | Time: {t_elapsed:>6.1f} ms | Functions: {len(fn_details)}")

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0
    accuracy = (tp + tn) / (tp + tn + fp + fn) if (tp + tn + fp + fn) > 0 else 0.0

    print("="*80)
    print("CLASSIFICATION PERFORMANCE SUMMARY:")
    print(f"  Total Contracts: {len(results)}")
    print(f"  True Positives (TP):  {tp}")
    print(f"  True Negatives (TN):  {tn}")
    print(f"  False Positives (FP): {fp}")
    print(f"  False Negatives (FN): {fn}")
    print(f"  Accuracy:             {accuracy*100:.2f}%")
    print(f"  Precision:            {precision*100:.2f}%")
    print(f"  Recall:               {recall*100:.2f}%")
    print(f"  F1-Score:             {f1*100:.2f}%")
    print(f"  Avg Inference Time:   {total_time/len(results):.2f} ms / contract")
    print("="*80)

    # Save detailed evaluation evidence to json inside docs folder
    out_path = os.path.join(repo_root, 'docs', 'experiment_results.json')
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump({
            "metrics": {
                "tp": tp, "tn": tn, "fp": fp, "fn": fn,
                "accuracy": accuracy, "precision": precision,
                "recall": recall, "f1": f1,
                "total_time_ms": total_time,
                "avg_time_ms": total_time / len(results)
            },
            "contracts": results
        }, f, indent=2)
    print(f"Detailed experimental evidence saved to {out_path}")

if __name__ == '__main__':
    audit_all_contracts()
