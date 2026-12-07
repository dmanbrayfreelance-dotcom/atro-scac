# ASTRO: Detecting Access Control Vulnerabilities in Smart Contracts via Graph Similarity Comparison

Final-year major project. A web application that reads Solidity source code and builds a small control-flow graph (ACFG) for every externally callable, state-modifying function. It compares each graph with reference functions from audited code using the Hungarian (bipartite) matching algorithm, and reports which functions appear to be **missing access control**, with similarity scores, a risk score, a severity level, the function's line range and a suggested fix.

It is a **simplified and functionally enhanced implementation of the ASTRO method** (IEEE TSE 2025). It is not a full reproduction of the paper.

> **About this README.** It holds the complete, latest audit (final round, 2026-12-07), which replaces the first-round audit of the same day.
> The 14 earlier reports in [`Final Document/Previous Audit Reports/`](Final%20Document/Previous%20Audit%20Reports/) are kept unmodified for history. Where they disagree with this README, this README takes precedence.
> Earlier reports 01–09 contain claims that cannot be supported, for example "100 % compliance", "exact reproduction of the paper" and "1,830× faster than the paper".

---

## Contents
1. [Overview and objectives](#1-overview-and-objectives)
2. [Abstract requirements](#2-abstract-requirements)
3. [Base paper methodology](#3-base-paper-methodology)
4. [Our implemented methodology](#4-our-implemented-methodology)
5. [System architecture and workflow](#5-system-architecture-and-workflow)
6. [Technology stack](#6-technology-stack)
7. [Reference database and evaluation datasets](#7-reference-database-and-evaluation-datasets)
8. [Abstract compliance matrix](#8-abstract-compliance-matrix)
9. [Base paper methodology comparison](#9-base-paper-methodology-comparison)
10. [Experimental results and comparison](#10-experimental-results-and-comparison)
11. [Verified novelty and enhancements](#11-verified-novelty-and-enhancements)
12. [Testing results](#12-testing-results)
13. [Bugs corrected in the final round](#13-bugs-corrected-in-the-final-round)
14. [Completion percentages](#14-completion-percentages)
15. [Remaining limitations](#15-remaining-limitations)
16. [Remaining tasks](#16-remaining-tasks)
17. [Folder structure, screenshots and diagrams](#17-folder-structure-screenshots-and-diagrams)
18. [Installation and execution](#18-installation-and-execution)
19. [Final submission readiness](#19-final-submission-readiness)
20. [Audit date and execution time](#20-audit-date-and-execution-time)
21. [Project explanation document (Tinglish)](#21-project-explanation-document-tinglish)

---

## 1. Overview and objectives

**Problem.** If a smart contract function lacks proper access control (for example an unprotected `withdraw`, `mint` or `transferOwnership`), any caller can drain funds or take over the contract. Rule-based tools miss these weaknesses when the same check is written differently (`require` vs `if … revert` vs a modifier).

**Objectives (from the approved abstract):**
1. Accept Solidity source code and extract functions, modifiers, variables and their relationships.
2. Represent contract logic as graphs, with pruning and normalization to handle different coding styles.
3. Compare target graphs with reference patterns from audited and known-vulnerable contracts using graph similarity.
4. Generate similarity and vulnerability (risk) scores and identify suspicious functions.
5. Present results through a web interface.
6. Future work (not mandatory): vulnerability localization, severity classification, intelligent recommendations.

## 2. Abstract requirements

Source: [`Final Document/approved_abstract.pdf`](Final%20Document/approved_abstract.pdf) (unmodified).

| Area | Requirement |
|---|---|
| Existing system | Manual auditing, static/rule-based scanning, pattern matching. Limitations: pattern dependency, structural variations, manual effort, limited relationship analysis, false positives |
| Proposed system | Accept Solidity source → extract functions, modifiers, variables and relationships → graph representation → pruning and normalization → similarity comparison with **audited and known-vulnerable** reference patterns → identify vulnerable functions from similarity scores → show indicators, similarity scores and results in a **web interface** |
| Outputs | Vulnerability scores, suspicious functions, detection results |
| Software | Windows 10/11 or Linux, Python 3.10+, Solidity, Flask/FastAPI, HTML/CSS/JS/React, "Solidity Parser", graph analysis libraries, VS Code |
| Hardware | i5, 8 GB RAM, 10 GB disk, 64-bit |
| Future enhancements | Automated vulnerability localization, severity classification, intelligent recommendations |

## 3. Base paper methodology

Source: Li et al., *"ASTRO: Detecting Access Control Vulnerabilities in Smart Contracts via Graph Similarity Comparison"*, IEEE Transactions on Software Engineering, vol. 51, no. 12, Dec. 2025 ([`Final Document/ieee_base_paper.pdf`](Final%20Document/ieee_base_paper.pdf), unmodified).

1. **Candidate function extraction**: `public`/`external`, non-`view`/`pure` functions, including state changes reached through internal, inherited and imported code.
2. **Reference selection**: audited functions with **identical name and parameters**.
3. **ACFG construction**: an ICFG built with Sailfish and Slither, then ICFG pruning (remove events and reconnect, Alg. 2) and ICFG normalization (inline callees and modifiers; `require`/`assert`/`if-revert` → **IF-form Node Group, IFNG**), then AST feature embedding.
4. **Two-step comparison**: Sim_orig (Hungarian bipartite matching) → insert an IFNG at mapping-derived points → Sim_patch.
5. **Eq. 1 voting**: +1 if Sim_patch ≥ α and Sim_patch ≥ Sim_orig; −1 if Sim_orig ≥ α and Sim_orig > Sim_patch; otherwise 0. Keep the non-zero votes; if their count is even, drop the lowest; a positive sum means vulnerable. α = 0.8.
6. **Audited database**: D_audit, from DAppSCAN, holding 13,294 audited contracts.

**Results reported in the paper (verified from the PDF text):**

| Experiment | Dataset | Result |
|---|---|---|
| RQ1 precision (Table II) | 300 of the 3,621 flagged D_unknown contracts (13,659 mainnet contracts), checked manually | **precision 78.33 %** (235/300) |
| RQ2 recall (Table III) | D_vulnerable: 22 real CVE / DeFiHackLabs contracts | ASTRO **63.63 %**, AChecker 27.27 %, SpCon 22.73 % |
| RQ2 (Table IV) | 374 sampled contracts, 78 verified vulnerabilities | **P 80.65 %, R 96.15 %** |
| "≥ 2.8× recall" | Table III | 63.63 / 22.73 = 2.80× vs SpCon. Against AChecker it is **2.33×** |
| RQ4 runtime | D_unknown | **16.79 s per contract** |

## 4. Our implemented methodology

All code is in [`Codes/backend/`](Codes/backend/). Detection is deterministic: no machine learning, no compiler, CPU only.

| Step | What our code does | Where |
|---|---|---|
| Input validation | Empty input, over 200 KB, unbalanced brackets, unterminated strings/comments, no `contract`/`library`/`interface` → rejected. **Then a full grammar parse with the `solidity-parser` library (ANTLR4 Solidity grammar)**: a syntax error gives HTTP 422 with line and column | `extractor.py` `validate_solidity`, `grammar_check` |
| Parsing / extraction | Project's own regex and brace-matching extractor: contracts, inheritance, state variables, modifiers (with bodies), functions (visibility, mutability, modifiers, parameters, body, **exact start/end lines**) and statement types | `extractor.py` `SolidityExtractor` |
| Relationships | `APPLIES_MODIFIER`, `MODIFIES_STATE`, `EXTERNAL_CALL`, `CALLS_INTERNAL` | `_build_relationships` |
| Candidates | `public`/`external` and not `view`/`pure` | `_parse_contract_functions` |
| Guard semantics | A caller-authorization check is `msg.sender`/`_msgSender()` compared with a principal, role/owner helper calls, or `authorized[msg.sender]`. **`tx.origin` checks are not accepted** (phishable, SWC-115); they are reported as *weak guards* | `is_access_control_condition`, `is_tx_origin_check` |
| Reference matching | Tier 1 identical signature (paper), tier 2 same name and arity, tier 3 same operation family. No match → **INSUFFICIENT_REFERENCE** (never "safe") | `match_candidate_functions` |
| ACFG | Per-function `networkx.DiGraph` ENTRY → statements → RETURN; node attributes `type`, `is_guard`, `reads_sender`, `modifies_state`, `caller_scoped`, code | `graph_builder.py` `build_acfg` |
| Normalization | Modifier pre-`_` code inlined; one level of helper inlining (`_checkOwner()`); `require`/`assert`/`if … revert` → the same IFNG (IF → REVERT, IF → ENDIF) | `_inline_modifiers`, `_add_statement_to_graph` |
| Pruning | `emit` nodes removed, predecessor reconnected to successor | `_apply_pruning_rules` |
| Similarity | Hungarian assignment (`scipy.optimize.linear_sum_assignment`) on a node-similarity cost matrix = 80 %, plus a control-flow order-consistency term = 20 % | `similarity_engine.py` |
| Two-step comparison | Sim_orig; the reference guard IFNG left unmatched by the mapping is inserted after ENTRY → Sim_patch; no unmatched guard → Sim_patch = 0 | `evaluate_against_audited_safe`, `find_guard_insert_ifng` |
| Voting | Paper Eq. 1, α = 0.80 (not tuned), paper aggregation; zero non-zero votes → **INCONCLUSIVE** | `aggregate_votes` |
| Known-vulnerable patterns | Direct similarity with 4 patterns, **supplementary evidence only** | `evaluate_against_vulnerable_pattern` |
| Risk / severity | For VULNERABLE only: 50 % Sim_patch + 30 % gain (Δ/0.30) + 20 % vote agreement → 0–100; ≥ 85 Critical, ≥ 70 High, ≥ 50 Medium, else Low | `calculate_risk_score` |
| Localization / remediation | Contract, function, exact line range, state writes, external calls, `tx.origin` weak guards; template fix using the matched reference's guard (plus a `tx.origin` step when relevant) | `localize_vulnerability`, `generate_remediation`, `main.py` |
| API | `/api/analyze`, `/api/analyze/upload`, `/api/samples`, `/api/audit-db` (POST is admin-token or local-only), `/api/history`, `/api/health`, SPA. Each comparison returns the **reference's own ACFG**, its provenance class, both node mappings and the inserted guard | `main.py` |
| Frontend | React + Vite + Tailwind: Scanner, Samples, Reference DB (with provenance), History; Graph Inspector (target vs reference, patched vs reference, Hungarian mapping for Sim_orig or Sim_patch) | `Codes/frontend/src/` |

## 5. System architecture and workflow

Diagrams (SVG + PNG): [`UML Diagrams and Architecture/`](UML%20Diagrams%20and%20Architecture/), covering system architecture, use case, activity, sequence and data flow.

```
 Browser (React SPA)                     FastAPI backend (Codes/backend)
 Paste / upload .sol ──POST /api/analyze──► validate_solidity: structural checks + solidity-parser grammar
                                             │ (error) ─► HTTP 400/422 with line/column
                                             ▼
                                         SolidityExtractor → candidates (public/external, state-modifying)
                                             ▼
                                         match_candidate_functions ──(none)──► INSUFFICIENT_REFERENCE
                                             ▼
                                         ACFGBuilder: inlining → IFNG → emit pruning
                                             ▼
                                         per reference: Sim_orig (Hungarian) → insert guard IFNG → Sim_patch → Eq. 1 vote
                                             ▼  aggregate → VULNERABLE / SAFE / INCONCLUSIVE
                                         risk + severity, localization, remediation, weak guards
 Results, scores, graphs ◄──JSON─────────────┘  (scan saved to data/history.json, last 50)
```

## 6. Technology stack

Python 3.10 · FastAPI · Uvicorn · Pydantic · NetworkX · SciPy · NumPy · **solidity-parser 0.1.1 (ANTLR4)** · React 18 · Vite 6 · Tailwind CSS 3 · Axios · pytest · Playwright (screenshots and diagram export only).
Exact versions: [`Softwares Used/Software_Requirements.md`](Softwares%20Used/Software_Requirements.md). Deployment: `render.yaml` (Render) and `vercel.json` (Vercel).

## 7. Reference database and evaluation datasets

**Reference database** ([`Codes/data/audited_db/reference_contracts.json`](Codes/data/audited_db/reference_contracts.json)): 31 entries, each with an explicit `reference_class`. The UI shows it in the Reference DB tab and on every comparison.

| Class | Count | What it is | Provenance check done in this round |
|---|---|---|---|
| `audited_library` | 10 | Verbatim OpenZeppelin Contracts **v4.9.3** functions: Ownable (`transferOwnership`, `renounceOwnership`), AccessControl (`grantRole`, `revokeRole`), ERC20PresetMinterPauser (`mint`, `pause`, `unpause`) and **3 added this round**: Escrow `withdraw`, UpgradeableBeacon `upgradeTo`, Ownable2Step `transferOwnership` | All downloaded from the v4.9.3 tag and compared after removing comments and whitespace: **10/10 identical**. The tag contains published audits (`audits/2023-05-v4.9.pdf`, `2022-10-*.pdf`, `2018-10.pdf`, `2017-03.md`). We do **not** claim each function was in a full-scope audit |
| `upstream_verbatim` | 2 | WETH9 `deposit`, `withdraw` (canonical WETH9, GPL-3.0) | **2/2 identical** to upstream. No audit report verified, so they are not classed as audited |
| `manual_template` | 15 | 9 paraphrased + 6 synthetic secure templates | Hand-written, not audited (stated in `audit_status`) |
| `known_vulnerable` | 4 | Hand-written exploit patterns (supplementary evidence only, never used for the verdict) | No genuine known-vulnerable code was added. The canonical public examples (SWC Registry) are the contracts in the SmartBugs test set, so adding them would leak test data into the references |

Escrow `deposit` (also onlyOwner in OpenZeppelin) was deliberately **not** added. A "deposit" is normally a user operation, so an owner-only deposit template would bias user deposits towards VULNERABLE.
After the extractor changes, all 28 earlier reference graphs rebuild byte-identically. The metadata fix gives verbatim entries a "Verbatim upstream source" provenance note instead of "Hand-written".

**Evaluation datasets** (function-level labels):

| Set | Functions | Independence |
|---|---|---|
| Development (`labels.json`) | 31 | **Not independent** (used during design; one test function is identical to a reference) |
| Held-out #1 (`labels_heldout.json`) | 11 | Independent **only for its first saved run** (P 75 %); later runs are not independent |
| Held-out #2 (`labels_heldout2.json`) | 8 | Independent by declaration (first run); it has since been inspected, so **it is no longer treated as untouched** |
| **SmartBugs-curated `access_control`** (`labels_smartbugs.json`, new) | 117 labelled (21 vulnerable, 96 assumed safe) in 18 contracts | **Untouched independent set.** Third-party (Apache-2.0, commit `230e6491`). Labels come only from the dataset's `<yes> <report> ACCESS_CONTROL` annotations, with function boundaries from the ANTLR grammar. They were built **before** any ASTRO run on these files. Configuration was frozen (SHA-256 of all backend code, thresholds, reference DB, labels, contracts in `Codes/docs/final_round/FREEZE_MANIFEST.json`) and the evaluation ran **once**. Nothing was tuned afterwards |

Overlap check (`build_smartbugs_labels.py`: exact token sequence or token-set Jaccard ≥ 0.8): **no SmartBugs function overlaps any reference**. Three SmartBugs `withdraw` bodies are near-duplicates (Jaccard 0.80) of a *test* function in held-out #2. That is not leakage, because test contracts never feed the detector.
**Annotation limitation:** SmartBugs marks only vulnerable lines, so all 96 negatives are **assumed** (not confirmed) safe; there are 0 confirmed negatives. Precision and FPR on this set are therefore measured against assumed negatives.

## 8. Abstract compliance matrix

Status scale (same as the first audit): FULLY = 1, PARTIALLY = 0.5, NOT IMPLEMENTED / NOT VERIFIED = 0, NOT APPLICABLE = excluded.

| ID | Abstract requirement | Implementation evidence | Before | Final status | Remaining gap |
|---|---|---|---|---|---|
| R1 | Solidity source input | paste + `.sol` upload (UTF-8 check); screenshots 02, 11 | 1 | **FULLY** | none |
| R2 | Solidity parsing and analysis | grammar parse (solidity-parser) + own extractor; 62 tests | 1 | **FULLY** | Function model is the own extractor (§15) |
| R3 | Extract functions, modifiers, variables | `contract_structures` in the API; screenshot 03 | 1 | **FULLY** | none |
| R4 | Structural/functional relationships | 4 relationship types; screenshot 03 | 1 | **FULLY** | none |
| R5 | Graph representation | per-function ACFG (NetworkX) | 1 | **FULLY** (linear chain) | No branch/loop modelling |
| R6 | Graph pruning | emit removal + reconnection | 1 | **FULLY** | `removed_noise` field unused |
| R7 | Normalization of coding styles | IFNG; `require`/`if-revert`/`assert` give identical Sim_orig 0.9767 | 1 | **FULLY** | none |
| R8 | Normalization of conditionals/modifiers | modifier + helper inlining, custom modifier names | 1 | **FULLY** | Imported modifiers assumed correct by name |
| R9 | References from audited contracts | 10 audited-library + 2 verbatim upstream references, **text verified against upstream**; 15 still hand-written | 0.5 | **PARTIALLY** | DB still small, half hand-written |
| R10 | References from known-vulnerable contracts | 4 patterns, shown as evidence | 0.5 | **PARTIALLY** | Patterns hand-written; genuine examples withheld to avoid test leakage |
| R11 | Graph similarity algorithms | Hungarian + edge order term | 1 | **FULLY** | none |
| R12 | Access-control vulnerability detection | two-step comparison + Eq. 1 | 1 | **FULLY** | Effectiveness limits in §10 |
| R13 | Identify suspicious functions | per-function verdicts | 1 | **FULLY** | none |
| R14 | Similarity scores | Sim_orig, Sim_patch, Δ, mappings; screenshot 04 | 1 | **FULLY** | none |
| R15 | Vulnerability/risk score | 0–100, not computed for unassessed | 1 | **FULLY** | none |
| R16 | Web interface | React SPA, **verified in a real browser** (14 screenshots) | 1 | **FULLY** | none |
| R17 | Display indicators and results | Graph Inspector **fixed**: shows the real reference graph, real inserted guard and matching mapping; screenshots 05–09 | 0.5 | **FULLY** | none |
| R18 | End-to-end integration | live e2e 6/6, browser walkthrough | 1 | **FULLY** | none |
| R19 | Software requirements (incl. "Solidity Parser") | **solidity-parser library integrated** in the request path (rejects invalid syntax); Python, FastAPI, React, NetworkX/SciPy, VS Code, Windows | 0.5 | **FULLY** | The library validates syntax; the function model is not built from the library's AST (documented deviation) |
| A1 | Aim: effectiveness, fewer false positives | Independent results are modest (§10): SmartBugs P 44.4 %, R 19.0 %; historical self-written set P 62.5 %, R 100 % | 0.5 | **PARTIALLY** | Low recall/coverage on third-party contracts; no baseline tool run |
| A2 | Aim: efficient auditing | ≈ 50–130 ms per contract in-process | 1 | **FULLY** | none |
| A3 | Hardware | runs on a standard desktop | N/A | N/A | none |

**Future enhancements (not scored):** localization **FULLY** (exact line ranges; bug fixed). Severity classification **FULLY**. Recommendations **PARTIALLY** (template text, matched guard, `tx.origin` advice).

## 9. Base paper methodology comparison

| # | Paper component | Our implementation | Classification | Score |
|---|---|---|---|---|
| 1 | Candidates incl. inherited/imported code | Single file; same-file inheritance only | Simplified | 0.5 |
| 2 | Externally callable, state-modifying | Yes | Exact | 1 |
| 3 | References by identical name + params | Tier 1 exact + 2 fallback tiers | Exact + extension | 1 |
| 4 | ICFG (Sailfish/Slither) | One-level inlining, no full call graph | Simplified | 0.5 |
| 5 | ACFG with AST embedding | Linear graph, hand-designed attributes | Simplified | 0.5 |
| 6 | Event pruning + reconnection | Yes | Exact | 1 |
| 7 | Callee/return inlining | Check helpers only, one level | Simplified | 0.5 |
| 8 | Modifier / nested function handling | Modifier pre-`_` code, one helper level | Simplified | 0.5 |
| 9 | Access-control statement normalization | `require`/`assert`/`if-revert` → IFNG | Exact | 1 |
| 10 | IFNG | IF → REVERT / ENDIF with guard flag | Exact | 1 |
| 11 | Hungarian matching | `linear_sum_assignment`, own cost function | Exact algorithm | 1 |
| 12 | Patch at mapping-derived points | Guard chosen from the mapping, inserted after ENTRY | Simplified | 0.5 |
| 13 | Eq. 1 + aggregation | Same; M = 0 → INCONCLUSIVE | Exact + safer deviation | 1 |
| 14 | 13,294-contract audited DB | 27 secure references (12 verbatim upstream) | Simplified (heavily) | 0.5 |
| 15 | α = 0.8 | 0.80, not tuned | Exact | 1 |

**Paper alignment = 11.5 / 15 = 76.7 %** (unchanged). The final round preserved the Hungarian algorithm, the similarity function, pruning, normalization and Eq. 1 voting, as instructed. The `tx.origin` change only reclassifies which conditions count as authorization, and that is not one of the 15 components.

## 10. Experimental results and comparison

Counting rules: INCONCLUSIVE / INSUFFICIENT_REFERENCE are never counted as SAFE. On a vulnerable function they are FN; on a safe function they are *unassessed*. Historical result files in `Codes/docs/experiment_results*.json` are **unchanged**; final-round results are in [`Codes/docs/final_round/`](Codes/docs/final_round/).

**A. Independent, untouched evaluation: SmartBugs-curated `access_control`** (`smartbugs_independent_results.json`, configuration frozen, single run)

| Measure | Value |
|---|---|
| Contracts / labelled functions | 18 / 117 (21 confirmed vulnerable, 96 assumed safe, 0 confirmed safe) |
| Candidate functions analysed by ASTRO | 84 (the rest are view/internal/unnamed and outside the candidate set) |
| TP / FP / TN / FN | **4 / 5 / 7 / 17** (2 of the FNs are unnamed fallback functions the extractor does not analyse) |
| Unassessed assumed-safe functions | 53 |
| Assessment coverage | **20.2 %** (17 of 84 analysed functions got a SAFE/VULNERABLE verdict) |
| Precision (vs assumed negatives) | **44.4 %** |
| Recall | **19.0 %** (4/21) |
| F1 | **26.7 %** |
| FPR (vs assumed negatives) | 41.7 % |
| Accuracy on assessed functions | 64.7 % (11/17) |
| Execution time | 2.29 s total, **127 ms per contract** on average (in-process, includes grammar parse) |

Denominator breakdown, reconciled from the saved raw predictions (`smartbugs_independent_results.json`, per-function `outcome`) during the final freeze audit; every figure matches the saved metrics:

| Ground truth | Total | Assessed (SAFE/VULNERABLE verdict) | Analysed but unassessed | Never analysed (outside candidate set) |
|---|---|---|---|---|
| Vulnerable | 21 | 5: **TP 4**, **FN 1** (predicted SAFE) | 14 (FN): 13 INSUFFICIENT_REFERENCE + 1 INCONCLUSIVE | 2 (FN): unnamed fallback functions |
| Assumed safe | 96 | 12: **TN 7**, **FP 5** | 53 | 31 (view/internal/constructor/unnamed) |
| **Total** | **117** | **17** | **67** | **33** |

So: analysed = 84 (17 + 67); FN 17 = 1 assessed + 14 unassessed + 2 never analysed. Recall among all vulnerable = 4/21 = 19.0 %; among analysed vulnerable = 4/19 = 21.1 %; among assessed vulnerable = 4/5 = 80.0 %. The headline figure is the strict 19.0 %.

Why the results are low. These are observations made after the run; **no labels, code or thresholds were changed** because of them:
* 13 of the 17 FNs are **INSUFFICIENT_REFERENCE**. Their functions (`IamMissing`, `initWallet`, `set`, `sendTo`, `forward`, `sudicideAnyone`, `newOwner`, …) have no counterpart in the small reference DB. Wrong-constructor-name bugs cannot be matched by name at all.
* 1 FN is INCONCLUSIVE (`refund`). 1 FN is SAFE (`wallet_04::withdraw`: a wrong comparison sign, which is a logic bug rather than a missing guard). 2 FNs are unnamed fallbacks.
* All 5 FPs are legacy Solidity 0.4 guard idioms the extractor does not recognise: Parity `onlymanyowners(...)` (`changeOwner` in both `parity_wallet_bug_1` and `parity_wallet_bug_2`, `kill` in `parity_wallet_bug_1`), Rubixi `if (msg.sender == creator) _;` (`changeOwner`), and `require(owners[msg.sender] != 0)` (`withdrawAll`).
* Legacy `constant` functions are treated as state-modifying candidates, which inflates the unassessed count.

**B. Historical independent benchmark (preserved, from the first audit)**: held-out #1 first run + held-out #2 = 19 functions: **P 62.5 %, R 100 %, F1 76.9 %**, TP 5, FP 3, TN 8, FN 0, 3 unassessed, coverage 84.2 %. It is kept as historical; both sets have since been inspected, so they are no longer untouched.

**C. Re-runs of the existing benchmarks with the final code** (new files `rerun_labels*.json`; old files not overwritten)

| Set | TP | FP | TN | FN | Unassessed | Function-level P / R / F1 | Avg time |
|---|---|---|---|---|---|---|---|
| Development (not independent) | 9 | 0 | 15 | 0 | 7 | 100 / 100 / 100 % | 51 ms |
| Held-out #1 (not independent now) | 3 | 0 | 7 | 0 | 1 | 100 / 100 / 100 % | 76 ms |
| Held-out #2 (not independent now) | 2 | 2 | 3 | 0 | 1 | 50 / 100 / 66.7 % | 84 ms |

These are **identical** to the first-audit figures: the bug fixes and the 3 new references did not change any of these verdicts.

**Comparison with the base paper**

| Metric | Base paper | Our project | Comparable? |
|---|---|---|---|
| Precision | 78.33 % (300 flagged mainnet contracts, contract level) | 44.4 % (SmartBugs, function level, vs assumed negatives) | **No**: different data, unit and DB size |
| Recall | 63.63 % (22 real CVE contracts, contract level) | 19.0 % (21 vulnerable functions in 18 known-vulnerable contracts) | **Not directly**. Both use real known-vulnerable contracts, but the sets and units differ. Our recall is clearly lower |
| vs other tools | ≥ 2.8× SpCon (2.33× AChecker) | No tools run | **No** |
| Runtime | 16.79 s per contract (13k-contract DB) | 0.05–0.13 s per contract (27 references) | **No** (workload thousands of times smaller) |

**Conclusion:** the project **does not outperform the base paper** and cannot claim to. On the untouched third-party set its recall and coverage are low, mainly because the reference database is small. On functions that do have a counterpart, it reproduces the method's behaviour: the patched graph moves closer to the audited reference.

## 11. Verified novelty and enhancements

**Algorithmic novelty** (small, genuine changes to the method):

| # | Feature | Base paper | Evidence |
|---|---|---|---|
| 1 | Safe handling of unmatched functions: INSUFFICIENT_REFERENCE / INCONCLUSIVE, never "safe"; contract becomes INCONCLUSIVE | Unmatched or zero-vote function treated as protected | `aggregate_votes`; test `test_unmatched_function_has_no_reference_graph`; screenshot 06 |
| 2 | User-owned balance vs contract-wide asset access (`caller_scoped` attribute and penalty) | No | `graph_builder.py` `_mark_caller_scoped`; test `test_user_withdraw_of_own_balance_vs_drains` |
| 3 | Equivalent function-name matching (operation families) | Identical name only | `match_candidate_functions`; e.g. `withdrawFunds` ↔ `withdraw` |
| 4 | `tx.origin` weak-guard detection (not counted as authorization, reported with SWC-115 advice) | No | `is_tx_origin_check`; tests F1; screenshot 11 |

**Functional and usability enhancements:**

| # | Feature | Evidence |
|---|---|---|
| 5 | Interactive web dashboard (Scanner, Samples, Reference DB, History) | screenshots 01, 12–14 |
| 6 | Explainable detection: Sim_orig, Sim_patch, Δ, vote sum, reason text, reference class per function | screenshot 04 |
| 7 | Graph visualization: target vs real reference ACFG, patched graph, Hungarian mapping (Sim_orig or Sim_patch) | screenshots 07–09 |
| 8 | Evidence-based risk score (0–100) and severity classification | screenshots 03, 05 |
| 9 | Vulnerability localization: function and exact line range | screenshot 05; tests F2 |
| 10 | Security recommendations: matched guard, patch snippet, `tx.origin` advice | screenshot 05 |
| 11 | Known-vulnerable pattern comparison (supplementary evidence) | screenshot 04 |
| 12 | Scan history (last 50) | screenshot 14 |
| 13 | Reference provenance classes, admin-token-protected DB writes, CORS allow-list, SPA path-traversal guard | `main.py`; test `test_t11_*` |

**Verified enhancements: 13** (11 before, plus the Graph Inspector, now correct and counted, plus `tx.origin` weak-guard detection).
Not an enhancement over the paper: the parser library, which is a requirement fix, and runtime, which is not comparable.

**Viva explanation (simple words):**
> "ASTRO is a research tool that needs a huge audited database and heavy analysis tools. We built a lightweight version of the same idea: Hungarian graph matching, a before/after-patch comparison and the paper's voting rule. It runs in a web dashboard that explains every result with scores and graphs. We added four small algorithm changes: we never call a function 'safe' without a reference to compare it with; we tell apart a user withdrawing their own money and anyone withdrawing the contract's money; we match equivalent function names; and we do not accept `tx.origin` as an owner check. On an independent third-party dataset our recall is low, because our reference database is small. We report that honestly and do not claim to beat the paper."

## 12. Testing results

| Test group | Command / method | Passed | Failed | Skipped |
|---|---|---|---|---|
| Unit and regression tests | `python -m pytest Codes/tests -q` (`test_p0.py` 47 incl. 3 new `tx.origin` cases, `test_final_fixes.py` 15 new) | 62 | 0 | 0 |
| Live API end-to-end | `ASTRO_BASE_URL=http://127.0.0.1:8765 python Codes/test_e2e.py` (health, samples, audit-db, analyze, history, SPA) | 6 | 0 | 0 |
| Edge-case scenarios | In-process `TestClient` script: invalid/empty input, secure/vulnerable, equivalent syntax, nested/custom/fake modifiers, `tx.origin`, localization, upload, 404, audit-db | 24 | 0 | 0 |
| Frontend production build | `npm run build` | 1 | 0 | 0 |
| **Total** | | **93** | **0** | **0** |

Additionally verified, outside the counted totals:
* **Real browser walkthrough** (Playwright + installed Edge) on a live server: 14 screens covering scanner, input, secure and vulnerable results, scores, localization, severity, recommendations, not-assessed function, Graph Inspector (3 views), `tx.origin`, samples, reference DB and history.
* **Invalid input in the browser**: the alert text shown was `Analysis failed: Invalid Solidity input: Syntax error on line 7, column 5: no viable alternative at input 'x}'`.
* **Benchmarks** (§10). The two scenarios that failed in the first audit (`tx_origin_guard`, `line_localization_prefix`) now pass.
* `history.json` and the reference DB were restored after testing.

## 13. Bugs corrected in the final round

| # | Issue (first audit) | Fix | Regression test |
|---|---|---|---|
| 1 | `tx.origin` accepted as valid authorization | Removed from accepted caller expressions; reported as weak guard with SWC-115 advice (API `weak_guards`, UI warning) | `test_tx_origin_is_weak_guard_not_authorization`, `test_tx_origin_in_modifier_is_reported`, 3 parametrized cases |
| 2 | Wrong line numbers for overlapping names (`withdraw` got `withdrawAll`'s lines) | Comments blanked instead of removed, so offsets map 1:1; start/end lines from each match's own position | `test_overlapping_function_names_get_their_own_lines`, `test_same_name_in_two_contracts_gets_distinct_lines` |
| 3 | Balanced-bracket syntax errors accepted | Grammar parse with the solidity-parser library; HTTP 422 with line/column; newer unsupported syntax reported, not silently accepted | `test_balanced_but_invalid_solidity_is_rejected` (4), `test_modern_valid_syntax_is_accepted` (2), `test_unsupported_newer_syntax_is_reported_not_rejected`, `test_all_bundled_contracts_pass_grammar_check` |
| 4 | Graph Inspector showed the target graph as the "audited reference" | API returns the reference's stored ACFG, provenance class, both mappings and the inserted guard; UI never falls back to the target and shows "not assessed" panels | `test_api_returns_reference_graph_not_target_graph`, `test_unmatched_function_has_no_reference_graph` |
| 5 | Patched-view text hard-coded `IF (msg.sender == owner)` | Shows the guard actually inserted, or "no patch applied" | covered by test 4 (field) + screenshot 08 |
| 6 | Verbatim references labelled "Hand-written" | Provenance note and `reference_class` per entry | `test_reference_classes_are_explicit_and_consistent` |
| 7 | UI always called the API on `:8000`, so a backend on another port showed another app's data (found while taking screenshots) | Same-origin `/api` except on the Vite dev ports | live browser run on :8765 |
| 8 | Navbar label hard-coded "Online (8000)" | Shows "Online" | screenshots |
| 9 | `test_e2e.py` hard-coded :8000 and crashed on cp1252 consoles | `ASTRO_BASE_URL` env var; UTF-8 stdout | live run |

## 14. Completion percentages

Same method as the first audit: FULLY = 1, PARTIALLY = 0.5, NOT IMPLEMENTED = 0, NOT APPLICABLE excluded. **Denominators are unchanged.**

**How the earlier 57/66 was calculated.** Overall = all scored items pooled across four measures. Abstract: 21 items (R1–R19, A1, A2; A3 N/A), 18.5 points. Paper: 15 components, 11.5 points. Functional: 16 features, 13.5 points. E2E test areas: 14 areas, 13.5 points. So 18.5 + 11.5 + 13.5 + 13.5 = 57, and 21 + 15 + 16 + 14 = **66**.

| Measure | Denominator | Before | After | Changed items |
|---|---|---|---|---|
| **Abstract alignment** | 21 | 18.5 (88.1 %) | **19.5 (92.9 %)** | R17 0.5→1 (Graph Inspector), R19 0.5→1 (parser library). R9, R10, A1 remain 0.5 |
| **Base paper alignment** | 15 | 11.5 (76.7 %) | **11.5 (76.7 %)** | none (method preserved) |
| **Functional implementation** (paste, upload, validation, extraction, ACFG, similarity, voting, risk/severity, localization, remediation, samples, audit DB, history, graph inspector, not-assessed handling, SPA/deploy) | 16 | 13.5 (84.4 %) | **15 (93.8 %)** | validation 0.5→1, localization 0.5→1, graph inspector 0.5→1. Remediation stays 0.5 (template) |
| **End-to-end testing completion** (startup, FE/BE integration, API, secure, vulnerable, missing ownership, equivalent syntax, nested modifiers, no reference, invalid, empty, similarity, detection, severity/recommendations) | 14 | 13.5 (96.4 %) | **14 (100 %)** | FE/BE integration 0.5→1 (real browser verified). This measures test-area *coverage*, not detection quality |
| **Overall (pooled)** | **66** | 57 (86.4 %) | **60 (90.9 %)** | |

Why the project is **not** 100 %: the paper method is simplified (76.7 %); the reference DB is small and half hand-written (R9); the known-vulnerable patterns are hand-written (R10); independent effectiveness is low (A1: SmartBugs recall 19 %, coverage 20 %); remediation is template-based.

## 15. Remaining limitations

1. **Small reference DB** (27 secure references). It is the main cause of low coverage and recall on third-party contracts (§10 A).
2. **Function model from the own extractor.** The parser library validates syntax, but functions/statements come from regex/brace parsing. There is no import resolution, no cross-file inheritance, no unnamed fallback functions, and legacy `constant` is treated as state-modifying.
3. **Grammar coverage.** solidity-parser 0.1.1 predates Solidity 0.8.19+ (user-defined operators, `transient`, `layout at`). Those sources get structural checks only, and the response reports `syntax_validation.status = "unsupported_syntax"`.
4. **Linear graph**: no branches/loops; one level of inlining; imported `onlyX` modifiers assumed correct by name. Legacy guards such as `onlymanyowners`, `if (cond) _;` and `!= 0` lookups are not recognised (SmartBugs FPs).
5. **Patch insertion point** is always after ENTRY.
6. **Known-vulnerable patterns** are hand-written and supplementary only.
7. **Evaluation**: the SmartBugs negatives are assumed, not confirmed. No baseline tool was run. Results are not comparable with the paper.
8. **Storage**: JSON files. Render's free-tier disk is temporary; `/api/history` is public.
9. **UI error display** uses a native `alert()` dialog.
10. `removed_noise` pruning field is unused (only event pruning is implemented, as in the paper's Alg. 2 for events).

## 16. Remaining tasks

| Task | Mandatory? | Who | Time |
|---|---|---|---|
| Review and **commit/push** the changes (restructure + final round), with your approval | **Mandatory** | you (or ask me) | 15 min |
| Check the Render/Vercel dashboard root directory before redeploying (see below) | **Mandatory** before redeploy | you | 10 min |
| Write the final report using §7–§15 (describe the project as a "simplified and functionally enhanced ASTRO implementation"; include the SmartBugs results honestly) | **Mandatory** for submission (report writing itself was out of scope) | you | report time |
| Add more verbatim audited references (e.g. more OpenZeppelin functions) and re-evaluate on a *new* untouched set | Optional | | 1–2 h |
| Inline error banner instead of `alert()` | Optional | | 20 min |
| "Download report (JSON)" button | Optional | | 30 min |
| Contract-level metric in `run_audit_experiments.py` counts wrong-function hits | Optional | | 20 min |
| `requirements-dev.txt` for pytest/httpx/playwright | Optional | | 5 min |

**Mandatory pending tasks: 2 implementation-side items** (commit/push and dashboard check, both waiting for your approval) **plus the report writing.** All 6 mandatory tasks from the first audit that needed implementation work (Graph Inspector, line numbers, screenshots, diagrams, honest documentation, parser/syntax) are done.

**Deployment configuration.** Render (Blueprint from `render.yaml`): nothing to change; `pip install -r Codes/backend/requirements.txt` now also installs `solidity-parser` and `antlr4-python3-runtime==4.9.3` (pure Python). If the Render "Root Directory" was set by hand to `backend`, change it to empty or `Codes/backend`. Vercel: if "Root Directory" is `frontend`, change it to **`Codes/frontend`**; if it is the repo root, the root `vercel.json` already builds `Codes/frontend`. No environment variables change.

## 17. Folder structure, screenshots and diagrams

```
atro-scac/                              ← project root = Git repository (history and remote preserved)
├── Codes/
│   ├── backend/                        main.py, extractor.py, graph_builder.py, similarity_engine.py, storage.py, requirements.txt
│   ├── frontend/                       React + Vite app (src/, package.json, vercel.json; node_modules/ and dist/ untracked)
│   ├── data/                           audited_db/reference_contracts.json (31), samples/*.sol (5), history.json
│   ├── test_contracts/                 development, heldout/, heldout2/, smartbugs_access_control/ (18 + SOURCE.md), labels*.json
│   ├── tests/                          test_p0.py, test_final_fixes.py (62 tests)
│   ├── docs/                           benchmark runners, SmartBugs label builder/evaluator, historical results, final_round/ (new results + freeze manifest)
│   └── test_e2e.py                     live-server end-to-end script
├── Final Document/                     approved abstract, IEEE base paper (unmodified), Previous Audit Reports/ (14, unmodified)
├── Screenshots/                        14 real screenshots + README.md
├── Softwares Used/                     Software_Requirements.md
├── UML Diagrams and Architecture/      5 diagrams (.svg + .png), make_diagrams.py, README.md
├── README.md                           this audit
├── render.yaml · vercel.json · .gitignore
```

**Screenshot inventory (14)**, in [`Screenshots/`](Screenshots/) (details in its README):
- 01 home / code scanner
- 02 contract input
- 03 vulnerable results
- 04 similarity and vulnerability scores
- 05 localization, severity and recommendations
- 06 unmatched function, not assessed
- 07 Graph Inspector: target vs reference
- 08 Graph Inspector: patch test
- 09 Graph Inspector: Hungarian mapping
- 10 secure results
- 11 `tx.origin` weak guard
- 12 sample contracts
- 13 reference database
- 14 scan history

**Diagram inventory (5, SVG + PNG)**, in [`UML Diagrams and Architecture/`](UML%20Diagrams%20and%20Architecture/):
- 01 system architecture
- 02 use case
- 03 activity
- 04 sequence
- 05 data flow (Level 1)

## 18. Installation and execution

```bash
# from the project root (atro-scac/)
pip install -r Codes/backend/requirements.txt
pip install pytest httpx                         # tests only
npm --prefix Codes/frontend install
npm --prefix Codes/frontend run build            # UI served by the backend

python Codes/backend/main.py                     # http://localhost:8000
#   other port (any works): PowerShell  $env:PORT=8765; python Codes/backend/main.py   → http://localhost:8765

npm --prefix Codes/frontend run dev              # optional hot-reload UI on :5173 (API on :8000)

python -m pytest Codes/tests -q                  # 62 tests
ASTRO_BASE_URL=http://127.0.0.1:8000 python Codes/test_e2e.py
python Codes/docs/run_audit_experiments.py --labels test_contracts/labels_heldout2.json
python Codes/docs/run_smartbugs_eval.py          # independent SmartBugs evaluation (refuses to run if the frozen config changed)
python Codes/backend/storage.py --rebuild-refs   # rebuild reference ACFGs
```

## 19. Final submission readiness

**Verdict: READY WITH DOCUMENTED DEVIATIONS**

* All abstract functions are implemented and connected end to end. They were verified with 93 automated checks (0 failures) and a real-browser walkthrough with 14 screenshots. Abstract alignment is 92.9 %; overall completion is 90.9 %.
* All user-visible bugs from the first audit are fixed, each with a regression test.
* Screenshots, the 5 diagrams, software requirements and this audit are complete.
* Deviations to state in the report:
  * a simplified ASTRO (76.7 % paper alignment);
  * the parser library validates syntax while the function model is the project's own;
  * a small, half hand-written reference DB;
  * hand-written known-vulnerable patterns;
  * **modest independent results** (SmartBugs P 44.4 %, R 19.0 %, coverage 20.2 %), not comparable with the paper.
* Outstanding before final hand-in: commit/push (needs your approval), the dashboard check, and writing the report.

## 20. Audit date and execution time

* **Date:** 2026-12-07.
* **Final round started:** 15:29:43, **finished:** 15:57:00 (local clock), about **27 minutes** of execution, well inside the approved 123–135 minutes.
* **Final submission audit / freeze verification:** started 16:30:43, verification finished 16:34 (local clock), about 4 minutes, inside the approved 15–25 minutes. Re-verified: 62 pytest passed, frontend build OK, SmartBugs metrics reconciled from raw predictions (no metric changed; one FP-list wording corrected and the denominator table added), 14 screenshots + 5 diagrams (SVG+PNG) present, abstract/paper/historical results unchanged (git R100 renames), no secrets, `git fetch`: 0 incoming / 0 outgoing.
* **First round (earlier the same day):** about 10 minutes.
* **Environment:** Windows 11, Python 3.10.0, Node 24.17.0, Microsoft Edge (headless, via Playwright). Port 8000 belongs to an unrelated local application, which was left running; live tests used port 8765.
* **Data safety:** `history.json` and the reference DB were backed up and restored after test runs. Historical results and the 14 earlier reports are unchanged. Nothing was committed, pushed or deployed during that round; the final commit `3bff0e1` was pushed afterwards with approval (live deployments not yet updated).

## 21. Project explanation document (Tinglish)

* **File:** [`Final Document/Complete_Project_Explanation_Tinglish.docx`](Final%20Document/Complete_Project_Explanation_Tinglish.docx). **10 pages** (A4, verified in Microsoft Word), with page numbers.
* **Purpose:** a simple Tinglish (Telugu in English letters, technical terms in English) explanation of the whole project, so the student can understand it and explain it confidently in project reviews and the viva.
* **Topics (one per page):** 1 introduction, problem and applications; 2 abstract, objectives, existing and proposed system; 3 architecture and input-to-output workflow; 4 parsing, extraction, ACFG construction, pruning and normalization; 5 Hungarian algorithm, Sim_orig/Sim_patch, Eq. 1 voting, risk, severity and verdicts; 6 application features; 7 base paper vs our project; 8 the 13 verified enhancements (4 algorithmic, 9 functional/usability); 9 verified results, SmartBugs metrics with denominators, why the paper comparison is not valid, advantages, limitations and future scope; 10 fifteen viva questions with answers.
* **Figures:** the system architecture diagram and 4 genuine screenshots (02, 03, 05, 07). All numbers come from this README; no new results.
