"""
ASTRO benchmark runner.

Runs every contract listed in test_contracts/labels.json through the *real* API
handler (backend/main.py::analyze_contract) so the benchmark can never drift from
the production pipeline. Scan-history writes are disabled for the run.

Reports contract-level and function-level metrics. Non-binary verdicts
(INCONCLUSIVE, INSUFFICIENT_REFERENCE) are never counted as SAFE: for a truly
vulnerable function they count as a miss (FN); for a safe function they are
reported as "unassessed" rather than as a true negative.

Usage:
    python Codes/docs/run_audit_experiments.py                 # print only
    python Codes/docs/run_audit_experiments.py --out results.json
"""
import argparse
import json
import os
import sys
import time

repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(repo_root, 'backend'))

import storage  # noqa: E402
storage.save_history_entry = lambda entry: entry  # keep benchmark side-effect free
import main  # noqa: E402


def _metrics(tp, fp, tn, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": p, "recall": r, "f1": f1}


def run(out_path=None, labels_file='test_contracts/labels.json'):
    with open(os.path.join(repo_root, labels_file), encoding='utf-8') as f:
        labels = json.load(f)["contracts"]

    c = {"tp": 0, "fp": 0, "tn": 0, "fn": 0, "unassessed": 0}
    fl = {"tp": 0, "fp": 0, "tn": 0, "fn": 0, "unassessed_safe": 0, "unlabelled": 0}
    rows, total_ms = [], 0.0

    print("=" * 100)
    for rel_path, fn_labels in labels.items():
        with open(os.path.join(repo_root, rel_path), encoding='utf-8') as f:
            src = f.read()
        t0 = time.perf_counter()
        res = main.analyze_contract(main.AnalyzeRequest(source_code=src, filename=os.path.basename(rel_path)))
        ms = (time.perf_counter() - t0) * 1000
        total_ms += ms

        fn_rows = []
        for fr in res["function_results"]:
            truth = fn_labels.get(fr["function_name"])
            pred = fr["verdict"]
            if truth is None:
                outcome = "UNLABELLED"; fl["unlabelled"] += 1
            elif truth == "VULNERABLE":
                outcome = "TP" if pred == "VULNERABLE" else "FN"
            elif pred == "VULNERABLE":
                outcome = "FP"
            elif pred == "SAFE":
                outcome = "TN"
            else:
                outcome = "UNASSESSED"; fl["unassessed_safe"] += 1
            if outcome in ("TP", "FP", "TN", "FN"):
                fl[outcome.lower()] += 1
            ref = fr.get("matched_audited_ref") or {}
            fn_rows.append({"function": fr["function_name"], "truth": truth, "predicted": pred, "outcome": outcome,
                            "sim_orig": ref.get("sim_orig"), "sim_patch": ref.get("sim_patch"),
                            "reference": ref.get("ref_id"), "vote_sum": fr.get("vote_sum")})

        truth_vuln = "VULNERABLE" in fn_labels.values()
        exec_verdict = res["executive_summary"]["verdict"]
        if truth_vuln:
            key = "tp" if exec_verdict == "VULNERABLE" else "fn"
        elif exec_verdict == "VULNERABLE":
            key = "fp"
        elif exec_verdict == "SAFE":
            key = "tn"
        else:
            key = "unassessed"  # safe contract with INCONCLUSIVE verdict: not counted as TN
        c[key] += 1
        rows.append({"contract": rel_path, "truth": "VULNERABLE" if truth_vuln else "SAFE",
                     "predicted": res["executive_summary"]["verdict"], "outcome": key.upper(),
                     "time_ms": round(ms, 2), "functions": fn_rows})
        fn_txt = ", ".join(f"{r['function']}={r['predicted']}[{r['outcome']}]" for r in fn_rows)
        print(f"[{key.upper()}] {rel_path:<50} {ms:6.1f} ms | {fn_txt}")

    cm, fm = _metrics(c["tp"], c["fp"], c["tn"], c["fn"]), _metrics(fl["tp"], fl["fp"], fl["tn"], fl["fn"])
    print("=" * 100)
    print(f"CONTRACT level  TP={c['tp']} FP={c['fp']} TN={c['tn']} FN={c['fn']} unassessed-safe={c['unassessed']}  "
          f"P={cm['precision']*100:.1f}% R={cm['recall']*100:.1f}% F1={cm['f1']*100:.1f}%")
    print(f"FUNCTION level  TP={fl['tp']} FP={fl['fp']} TN={fl['tn']} FN={fl['fn']} "
          f"unassessed-safe={fl['unassessed_safe']} unlabelled={fl['unlabelled']}  "
          f"P={fm['precision']*100:.1f}% R={fm['recall']*100:.1f}% F1={fm['f1']*100:.1f}%")
    print(f"Avg time: {total_ms/len(rows):.2f} ms / contract (in-process, includes JSON-free handler path)")

    if out_path:
        with open(out_path, 'w', encoding='utf-8') as f:
            json.dump({"contract_level": {**c, **cm}, "function_level": {**fl, **fm},
                       "avg_time_ms": total_ms / len(rows), "contracts": rows}, f, indent=2)
        print(f"Saved to {out_path}")


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", help="optional JSON output path")
    ap.add_argument("--labels", default="test_contracts/labels.json", help="labels file (e.g. test_contracts/labels_heldout.json)")
    a = ap.parse_args()
    run(a.out, a.labels)
