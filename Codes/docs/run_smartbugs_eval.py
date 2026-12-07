"""
Independent evaluation on the SmartBugs-curated access_control set.

  --freeze   record SHA-256 of the detector code, thresholds, reference DB, labels and contracts
             (run BEFORE the first evaluation)
  (default)  verify the freeze manifest is unchanged, run the real API handler on every contract once,
             and report metrics. Refuses to run if anything frozen has changed.

Counting rules (stricter than run_audit_experiments.py):
  * a labelled-VULNERABLE function that ASTRO does not analyse at all (not extracted, e.g. an unnamed
    fallback, or not a public state-modifying candidate) is counted as a FALSE NEGATIVE (missed);
  * INCONCLUSIVE / INSUFFICIENT_REFERENCE on a vulnerable function = FN; on an assumed-safe function =
    unassessed (not a true negative);
  * negatives are SAFE_ASSUMED (dataset annotates only vulnerable lines), so precision / FPR / accuracy
    are computed against assumed negatives and are reported as such.

Usage:
  python Codes/docs/run_smartbugs_eval.py --freeze
  python Codes/docs/run_smartbugs_eval.py --out Codes/docs/final_round/smartbugs_independent_results.json
"""
import argparse
import glob
import hashlib
import json
import os
import sys
import time

CODES = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(CODES, "backend"))
LABELS = os.path.join(CODES, "test_contracts", "labels_smartbugs.json")
MANIFEST = os.path.join(CODES, "docs", "final_round", "FREEZE_MANIFEST.json")

import storage  # noqa: E402
storage.save_history_entry = lambda entry: entry  # side-effect free
import main  # noqa: E402
from similarity_engine import ASTROSimilarityEngine  # noqa: E402


def frozen_files():
    files = sorted(glob.glob(os.path.join(CODES, "backend", "*.py")))
    files += [storage.AUDITED_DB_FILE, LABELS]
    files += sorted(glob.glob(os.path.join(CODES, "test_contracts", "smartbugs_access_control", "*.sol")))
    return files


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()


def snapshot():
    return {
        "thresholds": {"ALPHA_THRESHOLD": ASTROSimilarityEngine.ALPHA_THRESHOLD,
                       "EDGE_WEIGHT": ASTROSimilarityEngine.EDGE_WEIGHT},
        "reference_count": len(storage.get_reference_contracts()),
        "files": {os.path.relpath(p, CODES).replace("\\", "/"): sha(p) for p in frozen_files()},
    }


def freeze():
    os.makedirs(os.path.dirname(MANIFEST), exist_ok=True)
    snap = snapshot()
    snap["frozen_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(snap, f, indent=2)
    print(f"Frozen {len(snap['files'])} files -> {MANIFEST}")


def evaluate(out_path=None):
    with open(MANIFEST, encoding="utf-8") as f:
        frozen = json.load(f)
    now = snapshot()
    changed = [k for k in set(frozen["files"]) | set(now["files"]) if frozen["files"].get(k) != now["files"].get(k)]
    if changed or frozen["thresholds"] != now["thresholds"]:
        sys.exit(f"Frozen configuration changed, refusing to report an 'independent' result: {sorted(changed)}")

    with open(LABELS, encoding="utf-8") as f:
        labels = json.load(f)["contracts"]
    tp = fp = tn = fn = unassessed_neg = missed_not_analysed = 0
    rows, total_ms = [], 0.0
    for rel, fn_labels in labels.items():
        with open(os.path.join(CODES, rel), encoding="utf-8") as f:
            src = f.read()
        t0 = time.perf_counter()
        res = main.analyze_contract(main.AnalyzeRequest(source_code=src, filename=os.path.basename(rel)))
        ms = (time.perf_counter() - t0) * 1000
        total_ms += ms
        predicted = {}
        for fr in res["function_results"]:
            # a name can occur in two contracts of one file: VULNERABLE wins, then SAFE
            prev = predicted.get(fr["function_name"])
            if prev != "VULNERABLE" and not (prev == "SAFE" and fr["verdict"] != "VULNERABLE"):
                predicted[fr["function_name"]] = fr["verdict"]
        fn_rows = []
        for name, truth in fn_labels.items():
            pred = predicted.get(name, "NOT_ANALYSED")
            if truth == "VULNERABLE":
                if pred == "VULNERABLE":
                    outcome = "TP"; tp += 1
                else:
                    outcome = "FN"; fn += 1
                    missed_not_analysed += pred == "NOT_ANALYSED"
            else:
                if pred == "VULNERABLE":
                    outcome = "FP"; fp += 1
                elif pred == "SAFE":
                    outcome = "TN"; tn += 1
                elif pred == "NOT_ANALYSED":
                    outcome = "NOT_ANALYSED"  # view/internal/unnamed: outside the candidate set
                else:
                    outcome = "UNASSESSED"; unassessed_neg += 1
            fn_rows.append({"function": name, "truth": truth, "predicted": pred, "outcome": outcome})
        rows.append({"contract": rel, "time_ms": round(ms, 1), "functions": fn_rows})
        print(f"{os.path.basename(rel):<38} {ms:7.1f} ms | " +
              ", ".join(f"{r['function']}={r['predicted']}[{r['outcome']}]" for r in fn_rows if r["outcome"] != "NOT_ANALYSED"))

    all_fns = [x for row in rows for x in row["functions"]]
    analysed = sum(x["predicted"] != "NOT_ANALYSED" for x in all_fns)
    assessed_fns = [x for x in all_fns if x["predicted"] in ("VULNERABLE", "SAFE")]
    assessed = len(assessed_fns)
    correct_assessed = sum(x["outcome"] in ("TP", "TN") for x in assessed_fns)
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    metrics = {
        "tp": tp, "fp": fp, "tn": tn, "fn": fn,
        "fn_not_analysed": missed_not_analysed,
        "unassessed_assumed_negatives": unassessed_neg,
        "candidate_functions_analysed": analysed,
        "assessed_functions": assessed,
        "assessment_coverage": assessed / analysed if analysed else 0.0,
        "precision_vs_assumed_negatives": p,
        "recall": r,
        "f1": f1,
        "fpr_vs_assumed_negatives": fp / (fp + tn) if fp + tn else 0.0,
        "accuracy_on_assessed": correct_assessed / assessed if assessed else 0.0,
        "labelled_functions": len(all_fns),
        "contracts": len(rows),
        "total_time_ms": round(total_ms, 1),
        "avg_time_ms_per_contract": round(total_ms / len(rows), 1),
    }
    print(json.dumps(metrics, indent=2))
    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump({"manifest": os.path.relpath(MANIFEST, CODES), "metrics": metrics, "contracts": rows}, f, indent=2)
        print("Saved to", out_path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--freeze", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args()
    freeze() if a.freeze else evaluate(a.out)
