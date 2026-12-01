# Performance and Results

Audit date 2026-12-01. Hardware: Windows 11 Pro, Python 3.10.0 (numpy/scipy/networkx as installed). All numbers below marked [RUN] were produced during this audit. Nothing was trained, downloaded, or installed.

## 1. Three separate result sources (do not mix)

| Source | Dataset | Numbers |
|---|---|---|
| **A. IEEE paper (published)** | D_unknown 300 wild contracts; D_vulnerable CVE set; 374-sample comparison; 20-vuln GPT-4o set | Precision **78.33 %** (300 contracts); recall ≥ **2.8×–3×** compared tools; 80.65 % P / 96.15 % R on the 374 sample; **16.79 s/contract**, 1,159 comparisons/contract |
| **B. This audit (measured)** | 11 self-authored contracts / 24 candidate functions + 12 edge cases | See §3–§5 |
| **C. Reports 01–09 (unverified / partly wrong)** | Same 11 contracts | "P 100 %, R 85.71 %, F1 92.31 %, 9.16 ms, 1,830× faster". The contract-level figures **reproduce** (§3); the speedup and "better than paper" conclusions **do not hold** (§6) |

## 2. Datasets

| Set | Location | Size | Labels | Provenance | Issues |
|---|---|---|---|---|---|
| Reference DB | `data/audited_db/reference_contracts.json` | 13 snippets (9 safe, 4 vulnerable) | `category` field | Hand-written. Names cite OpenZeppelin/Solmate/Uniswap but code is **paraphrased**, and at least 2 attributions don't exist upstream (PaymentSplitter `withdraw onlyOwner`, Uniswap `setFee onlyFeeToSetter`) | **6/13 stored ACFGs differ from builder output** [RUN]; `burn` template treats a balance check as an access-control guard |
| Demo samples | `data/samples/*.sol` | 5 (3 vuln, 2 safe) | Contract-level, in `storage.py:53-89` | Self-authored | Contain unlabelled user functions (`invest`, `claimRewards`) |
| Test contracts | `test_contracts/*.sol` | 6 (4 vuln, 2 safe) | Contract-level, in `docs/run_audit_experiments.py` | Self-authored | Same author/idioms as references → **template leakage** |
| Edge cases (this audit) | scratch script, not committed | 12 | Function-level | Written for the audit | Should become the regression suite |

No duplicates between files. No overlap with the paper's datasets. The benchmark contracts overlap with the reference templates **by design** (same function names and shapes), so the existing metrics measure "recognises its own templates", not generalisation.

## 3. Detection metrics — contract level (reproduces the existing claim)

[RUN] `python docs/run_audit_experiments.py` (the tracked results file it overwrites was restored afterwards):

| TP | TN | FP | FN | Accuracy | Precision | Recall | F1 |
|---|---|---|---|---|---|---|---|
| 6 | 4 | 0 | 1 | 90.9 % | 100 % | 85.7 % | 92.3 % |

## 4. Detection metrics — function level (same run, auditor-labelled)

Labels come from the in-file comments and the obvious semantics (user deposit/claim functions are *not* access-control bugs).

| Contract | Function | Truth | Predicted | Outcome |
|---|---|---|---|---|
| ROI sample | invest | safe (user deposit) | VULNERABLE | **FP** |
| ROI sample | transferOwnership | vuln | VULNERABLE | TP |
| ROI sample | claimRewards | safe (user claim) | VULNERABLE | **FP** |
| TransferAnyERC20 | transferAnyERC20Token | vuln | VULNERABLE | TP |
| TransferAnyERC20 | setAdmin | safe | SAFE | TN |
| UnprotectedWithdraw | withdraw | vuln | VULNERABLE | TP |
| UnprotectedWithdraw | setOwner | safe | SAFE | TN |
| SafeOwnableVault | 4 functions | safe | SAFE | 4 TN |
| SafeAccessControlToken | mint, setRole | safe | SAFE (sim_orig 0.66 / 0.63 < α: rule-driven) | 2 TN |
| MissingMsgSender | transferOwnership | vuln | VULNERABLE | TP |
| MixedEscrow | releaseToSeller | safe | SAFE | TN |
| MixedEscrow | refundToBuyer | vuln | LOW_CONFIDENCE | **FN** |
| InlineIfRevert | setQuorumThreshold | safe | SAFE | TN |
| ModifierVault | 3 functions | safe | SAFE | 3 TN |
| MintAndFee | mint, setFee | vuln | VULNERABLE | 2 TP |
| TreasuryDrain | deposit | safe (user deposit) | VULNERABLE | **FP** |
| TreasuryDrain | withdraw | vuln | LOW_CONFIDENCE | **FN** |

| TP | TN | FP | FN | Precision | Recall | F1 | FP rate |
|---|---|---|---|---|---|---|---|
| 6 | 13 | 3 | 2 | **66.7 %** | **75.0 %** | **70.6 %** | 18.8 % (3/16) |

(24 candidate functions: 8 truly vulnerable, 16 safe. FPs = `invest`, `claimRewards`, `deposit`; FNs = `refundToBuyer`, TreasuryDrain `withdraw`.)

Note: **TreasuryDrain counts as a contract-level TP only because the benign `deposit()` was flagged**, while the real vulnerability (`withdraw`) was missed. The contract-level metric is right for the wrong reason.

### Edge-case behaviour (12 cases): **5 pass / 7 fail** (corrected from 6/6). See [ASTRO_END_TO_END_AUDIT.md §2.1](ASTRO_END_TO_END_AUDIT.md).

## 5. Runtime and memory [RUN]

| Measurement | Value |
|---|---|
| Benchmark contracts (1–4 candidate functions) | 1.5 – 20.7 ms per contract, mean ≈ 8.6 ms (in-process, no HTTP) |
| Edge-case contracts via TestClient (incl. HTTP stack) | 3.9 – 26.7 ms |
| Synthetic 10 / 50 / 200 functions | 236 ms / 1.13 s / **4.88 s** |
| Peak Python heap (200 functions) | ≈ 15 MB (tracemalloc) |
| Cost per graph comparison (derived from 200-fn run, ≈ 26 comparisons/fn) | ≈ 1 ms |
| Separate graph-build vs similarity timing | **UNVERIFIED**: not instrumented separately |

Scaling is roughly linear in functions × references; each comparison is O(n³) Hungarian on small n. This is fine on an 8 GB laptop. It is an availability risk on the public server without an input cap.

## 6. Comparison with the paper — what can and cannot be said

| Dimension | Valid comparison? | Statement you can defend |
|---|---|---|
| Precision / recall | **No**: different datasets (11 self-authored vs 300 wild), different labels (contract vs function), template leakage | "On our small curated benchmark we measure function-level P = 66.7 %, R = 75 %. The paper reports 78.33 % precision on 300 real contracts. These are not comparable." |
| Runtime | **No**: 13 refs vs 13,294-contract DB; ≤ 26 vs 1,159 comparisons; no Slither compilation | "Our lightweight pipeline analyses a small contract in milliseconds on a laptop." No ratio. |
| Recall improvement over tools (Slither, etc.) | **Not measured**: no baseline tool was run | Do not claim. |
| Better than the paper in any dimension | **No valid evidence** | State plainly that the project does not claim to outperform the paper. |

## 7. Minimal credible benchmark (recommended)

Target ≈ 20 contracts / ≈ 40 labelled functions, all checked into `test_contracts/` with a `labels.json` (function-level):
- 8 vulnerable: missing guard on transferOwnership, withdraw (to arbitrary recipient), mint, setFee, pause, rescueTokens, refund (escrow), setRole.
- 8 safe equivalents using **different syntaxes**: modifier with require, modifier with if-revert + custom error, inline require, inline if-revert, `_checkOwner()` helper, imported `Ownable`/`AccessControl` modifiers, `onlyRole(...)`.
- 6 benign user functions that must not be flagged: deposit, claim, vote, transfer(to, amt) with balance check, approve, stake.
- 2 invalid inputs and 2 "no counterpart" functions.
- Where possible, include **2–4 real verified snippets** (for example from SWC-105/SWC-106 registry examples or SmartBugs-curated `access_control`) with their source URL, kept small. This addresses the "self-authored only" criticism without large downloads.

Report contract-level **and** function-level metrics, and keep the reference DB and benchmark authored separately (different names/shapes) to limit leakage.

---

## 8. P0 update (2026-12-01): before and after on the same labelled data

Data: 15 contracts / 31 functions in `test_contracts/labels.json` (the 11 original files + 4 new edge cases, labelled before the fixes were run). α fixed at 0.80, no tuning. Runner: `docs/run_audit_experiments.py`, which now calls the real API handler. Non-binary verdicts are **never** counted as SAFE: a missed vulnerable function counts as FN, and an unassessed safe function is reported separately rather than as TN.

| Level | Detector | TP | FP | TN | FN | Unassessed (safe) | Precision | Recall | F1 |
|---|---|---|---|---|---|---|---|---|---|
| Contract | Before P0 | 6 | 3 | 4 | 2 | n/a | 66.7 % | 75.0 % | 70.6 % |
| Contract | **After P0** | 6 | **0** | 2 | 2 | 5 | **100 %** | 75.0 % | 85.7 % |
| Function | Before P0 | 6 | 8 | 14 | 3 | n/a | 42.9 % | 66.7 % | 52.2 % |
| Function | **After P0** | 7 | **0** | 10 | 2 | 12 | **100 %** | 77.8 % | 87.5 % |

- Before, the old detector's "TN" count included functions called SAFE by the keyword rule with similarity below α. After, those are honestly INCONCLUSIVE, which explains why TN drops.
- Remaining FNs: `MixedEscrow.refundToBuyer` (no escrow reference → INSUFFICIENT_REFERENCE) and `TreasuryDrain.withdraw` (SAFE: similarity limitation, see the audit §7).
- Small, self-authored data. The 100 % precision means "no false alarms on 31 functions", not a general claim, and it is not comparable to the paper's 78.33 %.

**Runtime after P0 (in-process):** 1.6–5.8 ms per benchmark contract (mean ≈ 3.0 ms); synthetic 10 / 50 / 200 functions = 33 ms / 138 ms / 728 ms, peak ≈ 8.6 MB. It is faster than before because unmatched functions are no longer compared against every reference.

Machine-readable results: `docs/experiment_results.json` (regenerated from this run).


---

## 9. P1 update (2026-12-01): metrics with coverage

Same development benchmark as §8 (15 contracts / 31 labelled functions), α = 0.80, no threshold tuning. **"Assessed" = functions that received SAFE or VULNERABLE.** Truly vulnerable functions that were not assessed count as FN.

| Stage | TP | FP | TN | FN | Unassessed safe | Assessed | Precision | Recall |
|---|---|---|---|---|---|---|---|---|
| Before P0 | 6 | 8 | 14 | 3 | 0 | 31/31 (rule-driven) | 42.9 % | 66.7 % |
| After P0 | 7 | 0 | 10 | 2 | 12 | 19/31 | 100 % | 77.8 % |
| + T7 similarity | 8 | 1 | 11 | 1 | 10 | 21/31 | 88.9 % | 88.9 % |
| + T6 helper inlining | 8 | 0 | 12 | 1 | 10 | 21/31 | 100 % | 88.9 % |
| + T3b templates | 9 | 0 | 13 | 0 | 9 | 22/31 | 100 % | 100 % |

**Caveat: the development benchmark is contaminated for T3b.** The escrow templates were added after the escrow miss was observed, so the final dev-set row is optimistic.

### Held-out set (written after the P1 design was frozen, run once, never used for design)
`test_contracts/labels_heldout.json` has 4 contracts / 11 functions:
- an escrow variant with a defined `onlyAgent` modifier
- an unprotected `upgradeTo`
- `kill` guarded by `if…revert` against `owner()`
- functions guarded by imported `onlyOwner` / `onlyMinter`
- a `_msgSender() == owner()` check
- a `withdrawAll` drain
- a user-funds vault

| TP | FP | TN | FN | Unassessed safe | Assessed | Precision | Recall |
|---|---|---|---|---|---|---|---|
| 3 | 1 | 5 | 0 | 2 | 9/11 | 75.0 % | 100 % |

The FP is `SavingsVault.withdraw` (a user withdrawing their own balance), a known ambiguity of similarity-based detection. **These held-out numbers are the most honest estimate available, but they are still tiny (11 functions) and self-authored.**

### Runtime (in-process)
Mean ≈ 4–5 ms per benchmark contract. Synthetic contracts with 10 / 50 / 200 functions: 33 ms / 135 ms / 587 ms, peak ≈ 8.6 MB. Frontend production bundle: 279 KB JS (85.5 KB gzip).

Results files: `docs/experiment_results.json` (dev) and `docs/experiment_results_heldout.json` (held-out). Reproduce with `python docs/run_audit_experiments.py [--labels test_contracts/labels_heldout.json]`.


---

## 10. Final results (2026-12-01): reported separately, never pooled

| Data set | Independence | TP | FP | TN | FN | Unassessed (safe) | Assessed | Precision | Recall |
|---|---|---|---|---|---|---|---|---|---|
| Development (15 contracts / 31 fn) | Used during design: **optimistic** | 9 | 0 | 15 | 0 | 7 | 24/31 | 100 % | 100 % |
| Held-out #1, **official** (4 / 11 fn), result recorded in P1 | Independent at the time | 3 | 1 | 5 | 0 | 2 | 9/11 | 75 % | 100 % |
| Held-out #1, post-fix re-run | **Not independent** (fix motivated by its FP) | 3 | 0 | 7 | 0 | 1 | 10/11 | 100 % | 100 % |
| Held-out #2 (3 / 8 fn), written after the final design freeze, run once | Independent | 2 | 2 | 3 | 0 | 1 | 7/8 | **50 %** | 100 % |

Most defensible summary for the report: **on 19 independently held-out functions (#1 official + #2), 5/5 vulnerable functions were detected (recall 100 %), with 3 false positives (precision 62.5 %), and 16/19 functions were assessed.** All data is small and self-authored; this is not comparable to the paper's 78.33 % precision on 300 real contracts.

Original 12 audit edge cases: 9 strict passes, 0 wrong verdicts, 3 unassessed.

Runtime: ≈ 7 ms per benchmark contract (in-process); 200-function synthetic contract ≈ 1.1 s; peak ≈ 8.5 MB.

Files: `docs/experiment_results.json`, `docs/experiment_results_heldout.json` (official #1), `docs/experiment_results_heldout_postfix_NOT_INDEPENDENT.json`, `docs/experiment_results_heldout2.json`.
