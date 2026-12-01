# ASTRO — End-to-End Technical Audit

**Audit date:** 2026-12-01  **Commit audited:** `bd1064d` (clean tree)
**Scope:** approved abstract, IEEE TSE base paper, `backend/`, `frontend/`, `data/`, `test_contracts/`, `docs/`, prior `audit-reports/01–09`.
**Method:** full static read of every backend module; targeted reads of frontend; lightweight runtime probes (no installs, no downloads, no training).

> **Evidence legend** — **[RUN]** = executed during this audit; **[STATIC]** = source inspection only; **[PRIOR]** = taken from an earlier report and *not* independently re-verified.

Companion reports:
[ABSTRACT_REQUIREMENTS_MATRIX.md](ABSTRACT_REQUIREMENTS_MATRIX.md) ·
[IEEE_COMPARISON_AND_ENHANCEMENTS.md](IEEE_COMPARISON_AND_ENHANCEMENTS.md) ·
[PERFORMANCE_AND_RESULTS.md](PERFORMANCE_AND_RESULTS.md) ·
[OPTIMIZED_COMPLETION_PLAN.md](OPTIMIZED_COMPLETION_PLAN.md)

---

## 0. Time estimate and what was actually done

| Section | Estimate | Done how |
|---|---|---|
| Repo survey (62 tracked files, 2.7 MB) | 1 min | [RUN] `git ls-files` |
| Abstract + paper method section (Eq. 1, Alg. 1, §IV-B/C, §VI-E) | 3 min | [STATIC] `docs/*.txt` |
| Backend pipeline (≈2,000 LOC) | 4 min | [STATIC] full read |
| Benchmark + edge-case probes | 3 min | [RUN] < 15 s total compute |
| Frontend / API contract | 2 min | [STATIC] |
| Reports | 5 min | — |

Total ≈ 15–20 min. The 10–15 min target was met for evidence gathering; writing pushed it slightly over.

**Not done (requires approval or installs):** browser test of the React UI (no `node_modules`, no `dist/`); `test_e2e.py` as written (it needs a live server and **writes to the tracked `data/history.json`**). Instead the real FastAPI handlers were driven in-process with `fastapi.testclient` and history writes stubbed out.

**Side effect disclosed:** `docs/run_audit_experiments.py` overwrites the tracked `docs/experiment_results.json` every time it runs. The file was restored with `git checkout` straight after the run, so no application or data file is left modified.

---

## 1. Headline verdict

The project is a **working, demo-able prototype** with a real two-step graph-comparison pipeline: regex extraction → per-function ACFG → event pruning → IFNG normalization → Hungarian bipartite matching → sim_orig / sim_patch → voting → web UI. It is **not** the "100 % compliant, 98/100, 1,830× faster" system that reports 01–09 describe. The measured findings that matter most:

1. **The verdict comes mainly from a keyword rule, not from graph similarity.** Any function whose ACFG holds a node flagged `is_guard` is voted SAFE whatever its similarity (`backend/similarity_engine.py:155-158`). Unguarded functions are voted VULNERABLE under looser thresholds than the paper allows (`:147`, `:151`). Graph similarity only decides *VULNERABLE vs INCONCLUSIVE* for functions that are already unguarded. Paper Eq. 1 is purely similarity-driven.
2. **Functions with no matching reference are compared against every reference anyway** (`backend/main.py:169-170`). As a result, ordinary user functions get flagged: `deposit()`, `invest()`, `claimRewards()`, `vote()` [RUN]. That includes **the flagship demo sample** `vuln_roi_transfer_ownership.sol`.
3. **Invalid Solidity returns verdict "SAFE"** with HTTP 200 (`backend/main.py:123-140`) [RUN].
4. **The guard heuristic treats any `msg.sender` mention as access control** (`backend/extractor.py:549`). So `require(bal[msg.sender] >= x)` counts as protection, and an unguarded drain function was reported SAFE [RUN].
5. **The reference DB is small and partly hand-edited.** It has 13 entries (9 "safe", 4 "vulnerable"), all short snippets with loose attributions. **6 of 13 stored ACFGs do not match** what the current builder produces from the stored source [RUN].
6. **The published metrics (P = 100 %, R = 85.7 %, F1 = 92.3 %) are contract-level on 11 self-authored contracts.** At function level, the same run has **3 false positives and 2 false negatives** out of 24 functions (P 66.7 %, R 75 %) [RUN]. The "1,830× faster than the paper" claim compares incomparable workloads.

---

## 2. Pipeline trace (Phase 7)

| Stage | Implementation | Status | Evidence |
|---|---|---|---|
| Solidity input | `POST /api/analyze`, `POST /api/analyze/upload` | ✅ Works | [RUN] paste + upload 200; empty → 400; non-UTF-8 → 400 |
| Parsing | Regex + brace matching (`extractor.py:111-163`). No Solidity grammar, no solc | ⚠️ Partial | [RUN] garbage input parses to 0 functions, so there is no syntax error |
| Function/modifier/state-var extraction | `extractor.py:208-337` | ⚠️ Works on samples | [STATIC] state-var regex limited to a few elementary types (`:226`); line numbers use first textual match (`:283`) |
| Graph construction | Per-function linear `nx.DiGraph`: ENTRY → stmts → RETURN; IFNG is the only branch (`graph_builder.py:42-112`) | ⚠️ Simplified | [STATIC] no if/else branches, loops, or interprocedural edges. The relationship list (`extractor.py:339`) is never used in comparison |
| Pruning | Removes `EMIT` nodes and reconnects pred→succ (`graph_builder.py:390-408`) | ✅ Works | [RUN] case 5: three `emit`s produce scores identical to case 2 (0.3067/0.6063) |
| Normalization | require/assert/if-revert → IFNG; modifier inlining; hard-coded fallbacks for `onlyOwner`, `onlyRole`, `*auth*` | ⚠️ Partial | [RUN] if-revert inline ✅; modifier whose body uses `if…revert` ❌; imported `onlyAdmin` ❌; `_checkOwner()` helper ❌ |
| Reference selection | Signature, name, or keyword match; **falls back to all refs** (`extractor.py:580-604`, `main.py:169`) | ❌ Methodologically wrong fallback | [RUN] case 7 `vote()` matched against `transferOwnership` → VULNERABLE |
| Graph similarity | Hungarian (`scipy.linear_sum_assignment`) on a node-attribute cost matrix (`similarity_engine.py:58-116`) | ⚠️ Node-only | [STATIC] **edges are never used**. 15 % of node score is token Jaccard (text) |
| Patch step | Always inserts an owner IFNG right after ENTRY (`graph_builder.py:453-510`) | ⚠️ Simplified | Paper places the IFNG using the node mapping (FindInsertPoints) |
| Vote + aggregation | Guard-flag-first rules (`similarity_engine.py:143-162`); even-M drop and sum (`:230-254`) | ❌ Deviates from Eq. 1 | see §3 |
| Known-vuln pattern override | sim ≥ 0.70 and no guard → VULNERABLE (`main.py:197`) | ⚠️ Extra rule | — |
| Risk score | Function-name keyword table × confidence (`similarity_engine.py:257-286`) | ⚠️ Heuristic | `transferOwnership` = Critical because of its *name*, not its graph |
| Web dashboard | React/Vite/Tailwind; 5 tabs; graph inspector | ❓ Unverified at runtime | [STATIC] field names line up with the API. Not built or opened in a browser |

### 2.1 Required test cases (Phase 7) — run in-process against the real handler

| # | Case | Expected | Actual | Result |
|---|---|---|---|---|
| 1 | Safe `onlyOwner` setFee | SAFE | SAFE (sim_orig 0.61 < α; SAFE only via guard rule) | ✅ PASS (right answer, rule-driven) |
| 2 | Missing onlyOwner setFee | VULN | VULN (sim_patch 0.61 < α; Δ-rule) | ✅ PASS (Eq. 1 would give 0) |
| 3 | Protected transferOwnership | SAFE | SAFE (sim_orig 0.92) | ✅ PASS |
| 4a | `if (msg.sender != owner) revert NotOwner();` | SAFE | SAFE (0.94) | ✅ PASS |
| 4b | Same check inside a modifier | SAFE | **VULNERABLE** | ❌ FAIL — false positive (`graph_builder.py:181` only reads `require`) |
| 4c | Imported `onlyAdmin` modifier | SAFE | **VULNERABLE** | ❌ FAIL — false positive |
| 4d | Guard in `_checkOwner()` helper | SAFE | **VULNERABLE** | ❌ FAIL — internal calls never inlined despite `normalization_summary.inlined_calls` |
| 5 | Unprotected + irrelevant events | VULN | VULN, scores identical to case 2 | ✅ PASS (pruning verified) |
| 6 | Garbage / broken syntax | Error | **HTTP 200, verdict SAFE** | ❌ FAIL |
| 7 | No matching reference (`vote`) | Not assessed | **VULNERABLE (Medium)** | ❌ FAIL |
| 8 | Benign user `deposit()` | SAFE | **VULNERABLE** | ❌ FAIL — false positive |
| 9 | Drain guarded only by `require(bal[msg.sender]…)` | VULN | **SAFE** | ❌ FAIL — false negative |

**5 of 12 pass** (1, 2, 3, 4a, 5; corrected on re-count, originally misreported as 6). Every failure traces to one of four root causes: the guard heuristic, the reference fallback, missing input validation, or incomplete normalization.

---

## 3. Does graph similarity genuinely drive detection? (Objective 6)

Partly. Here is the real decision logic (`similarity_engine.py:143-162`), compared with paper Eq. 1:

| Condition | Our vote | Paper Eq. 1 vote |
|---|---|---|
| guard flag ∧ sim_orig ≥ 0.80 | −1 | −1 if sim_orig ≥ α ∧ sim_orig > sim_patch |
| ¬guard ∧ (sim_patch ≥ 0.80 ∨ (sim_patch ≥ 0.70 ∧ Δ > 0.15)) | +1 | +1 only if sim_patch ≥ α ∧ sim_patch ≥ sim_orig |
| ¬guard ∧ Δ ≥ 0.20 (**no absolute threshold**) | +1 | 0 if sim_patch < α |
| guard flag (any similarity) | **−1** | 0 if neither score ≥ α |
| otherwise | 0 | 0 |

Consequences:
- `is_guard` is a **lexical** flag (`extractor.py:547-557`, `graph_builder.py:201-203`). Once it is set, the function is SAFE whatever the graph says. Example: `Safe_Access_Control_Token.mint` has sim_orig 0.66 and is still SAFE [RUN].
- Unguarded functions can be flagged with sim_patch as low as 0.61 (case 2), well below α = 0.80.
- So graph similarity is **not decorative**: it is computed for real, it separates VULNERABLE from INCONCLUSIVE, and it picks the best reference. But it is **not the primary signal** the abstract and paper describe. A viva examiner who reads `evaluate_against_audited_safe` will see this.

---

## 4. Dataset validity (Phase 5) — summary

- **Reference DB** (`data/audited_db/reference_contracts.json`): 13 snippets. Provenance labels are loose. For example, `OpenZeppelin_PaymentSplitter.withdraw(uint256) onlyOwner` is not an OpenZeppelin function, and `Uniswap_FeeController.setFee onlyFeeToSetter` paraphrases Uniswap V2 `setFeeTo`. The `burn` "safe" template marks a **balance check as a guard**, which directly causes the case-9 false negative. **6/13 stored ACFGs ≠ builder output** (STATE_ASSIGN vs EXPR, CALL_EXTERNAL vs RETURN), so these reference graphs were hand-edited.
- **Benchmark:** 5 `data/samples` + 6 `test_contracts`, all self-authored, labelled at contract level only. Samples were written alongside the references (same idioms and names), so there is **template leakage**: names and shapes deliberately mirror the reference entries.
- Details and the recommended minimal benchmark are in [PERFORMANCE_AND_RESULTS.md](PERFORMANCE_AND_RESULTS.md).

---

## 5. Security and code quality (Phase 8)

| # | Issue | Location | Impact | Priority |
|---|---|---|---|---|
| S1 | **Unauthenticated write to the reference DB** (`POST /api/audit-db`) on the public deployment | `main.py:89-104` | Anyone can poison detection results | P1 |
| S2 | No input size or function-count limit. Cost ≈ F × R × n³; 200 functions = 4.9 s [RUN] | `main.py:112` | Easy CPU DoS on the free Render tier | P1 |
| S3 | CORS `allow_origins=["*"]` with `allow_credentials=True` | `main.py:25-36` | Misconfiguration (no cookies used, so low risk) | P2 |
| S4 | SPA fallback joins a user path to `dist/` without normalizing it | `main.py:341-351` | Possible path traversal. **Unverified**: `dist/` absent, so the route was not mounted | P1 (verify) |
| S5 | Every scan writes the **git-tracked** `data/history.json`. On Render the disk is ephemeral and writes are not concurrency-safe | `storage.py:136-158` | Repo churn; lost history; race conditions | P2 |
| S6 | Invalid input → SAFE | `main.py:123-140` | Correctness, credibility | **P0** |
| S7 | Benchmark script silently overwrites tracked results | `docs/run_audit_experiments.py` | Reproducibility hygiene | P2 |
| S8 | `LOW_CONFIDENCE` / `INCONCLUSIVE` render with the same style as SAFE | `ScannerTab.jsx:373` | Misleading UI | P1 |
| S9 | Misleading metadata: `inlined_calls` lists calls that are not inlined | `graph_builder.py:57` | Report honesty | P1 |
| S10 | Wrong line numbers when one function name prefixes another (`withdraw` / `withdrawAll`) | `extractor.py:282-288` | Localization accuracy | P2 |
| S11 | No unit tests. `test_e2e.py` needs a live server and mutates tracked data | `test_e2e.py` | Regression risk | P1 |
| S12 | Untrusted Solidity is never executed or compiled | — | ✅ Good. No code-execution risk | — |
| S13 | No hard-coded secrets found; `.env.production` holds only a public URL | — | ✅ | — |

Dead or duplicate code: `docs/analyze_paper.py`, `check_codebase.py`, `extract_*.py`, `find_*.py` are one-off scratch helpers. `best_reference` and `matched_audited_ref` are duplicate response fields (`main.py:249-275`).

---

## 6. Readiness

| Dimension | Rating | Basis |
|---|---|---|
| Abstract alignment | **Partial**: 3/13 mandatory requirements fully complete, 8 partial, 1 broken, 1 unverified (see matrix) | Strict COMPLETE definition |
| Functional demo readiness | **Demo-able with caveats**: all 5 curated samples give the right contract verdict, but the flagship sample visibly flags `invest()` and `claimRewards()` | [RUN] |
| Documentation / submission readiness | **Not ready**: reports 01–09 and the README contain unsupported claims (100 % compliance, 1,830× speedup, "faithful" Eq. 1) that an examiner could disprove in minutes | [STATIC] |

**Previous reports 01–09 should be treated as superseded** wherever they conflict with this audit.

---

## 7. P0 update (2026-12-01): implemented and re-verified

All five P0 corrections were implemented as targeted fixes; the architecture is unchanged. Evidence: `python -m pytest tests -q` → **29 passed, 1 xfailed** (the xfail is the documented limitation below). `python docs/run_audit_experiments.py` was run before and after on the same 15 labelled contracts.

| P0 | Fix | Where | Verified by |
|---|---|---|---|
| P0.1 Guard detection | Shared `is_access_control_condition()`: caller compared `==`/`!=` with a principal, role/owner helper calls, or a boolean permission mapping keyed by the caller. `bal[msg.sender] >= x` is no longer a guard. Modifier bodies are parsed with the extractor's statement parser, so `if (...) revert` inside a modifier is recognised | `extractor.py`, `graph_builder.py` | 10 parametrised cases; `edge_balance_check_drain` now VULNERABLE; `edge_modifier_if_revert` now SAFE |
| P0.2 Matching | Tiered: exact signature, then same name and same parameter count, then privileged-operation family table. **No fallback to the whole DB.** No counterpart gives `INSUFFICIENT_REFERENCE` (risk "Not Assessed") | `extractor.py`, `main.py` | `invest`, `claimRewards`, `deposit`, `vote`, `claimRefund` are no longer flagged |
| P0.3 Validation | `validate_solidity()`: empty input, 200 KB limit, bracket balance ignoring comments and strings, unterminated strings/comments, contract/library/interface required. Returns HTTP 422 with a readable message | `extractor.py`, `main.py` | Garbage and broken syntax now give 422 (paste and upload) |
| P0.4 Reference graphs | `storage.build_reference_acfg()` + `python backend/storage.py --rebuild-refs`; `POST /api/audit-db` uses the same function; `provenance_note` added | `storage.py`, `reference_contracts.json` | Consistency test: all 13 stored graphs equal their rebuild |
| P0.5 Eq. 1 voting | +1 if sim_patch ≥ α ∧ sim_patch ≥ sim_orig; −1 if sim_orig ≥ α ∧ sim_orig > sim_patch; else 0. A guard is inserted only where a reference guard IFNG is unmatched in the node mapping (otherwise Sim_patch = 0). Paper aggregation is kept; M = 0 gives `INCONCLUSIVE`. Guard-keyword overrides and the known-vulnerable override are removed; vulnerable patterns are supplementary only. α = 0.80, not tuned | `similarity_engine.py`, `main.py` | Aggregation unit tests; guard-keyword-override test |
| Extra | Statement splitter no longer splits `addr.call{value: x}("")` at the `}` | `extractor.py` | Removes a spurious node from every `call{value:}` graph |

**Re-run of the original 12 audit cases (§2.1):** before P0: 5 strict passes and **7 wrong SAFE/VULNERABLE verdicts** (4b, 4c, 4d, 6, 7, 8, 9). After P0: 5 strict passes (3, 4a, 4b, 6 → HTTP 422, 7 → INSUFFICIENT_REFERENCE), **0 wrong binary verdicts**, and 7 not assessed (1, 2, 4c, 4d, 5 → INCONCLUSIVE; 8, 9 → INSUFFICIENT_REFERENCE). Cases 1, 2 and 5 were "correct" before only because of the keyword rule and looser thresholds; they are now undecided because of the similarity limitation below.

**Remaining limitations (verified, not hidden):**
1. **Similarity is node-only and divided by the larger graph's size** (`compute_graph_similarity`). Short targets cannot reach α against longer references, so a one-line unguarded `setFee` gives INCONCLUSIVE, not VULNERABLE. In the other direction, `TreasuryDrain.withdraw` (unguarded) reaches sim_orig ≥ α against the guarded reference, and inserting the guard *lowers* the score because the graph grows. Result: **false negative (SAFE)**. Fixing this needs P1 T7 (edge- and size-aware similarity), about 1–1.5 h.
2. **Coverage:** 12 of 22 labelled safe functions are not assessed (no counterpart, or inconclusive). The 9-template DB is now the main recall limit.
3. `_checkOwner()`-style helper guards are not inlined (P1 T6). They now give INCONCLUSIVE instead of a false positive.
4. Validation is structural; statement-level syntax errors inside balanced braces (e.g. `x = ;`) are not detected (P2 T15).
5. The frontend changes (amber styling for INCONCLUSIVE / INSUFFICIENT_REFERENCE) were checked by reading only; the bundle was not built.


---

## 8. P1 update (2026-12-01): implemented and re-verified

`python -m pytest tests -q` → **38 passed** (the former expected-failure now passes and is a normal regression test). The frontend was built and smoke-tested in a real browser (details below).

| Task | Change | Where | Evidence |
|---|---|---|---|
| **T7 Similarity** | (a) Node term normalized by the *average* graph size (Dice / symmetric GED-style) instead of the larger size. (b) New edge term (weight 0.20, fixed a priori): bidirectional **control-flow order consistency** of the Hungarian node mapping, which tolerates inserted/missing IFNGs. α stays 0.80; Eq. 1 unchanged | `similarity_engine.py` | 7 variants were compared in a scratch harness. Max-normalization caused the `TreasuryDrain.withdraw` FN; strict edge matching made results worse; order consistency kept edges meaningful. Unit tests: symmetry, identity = 1.0, reversed flow < 1.0, patch raises similarity for a missing guard |
| **T6 Helpers/modifiers** | One-level inlining of internal/private helper checks (`_checkOwner();`). Unresolved inherited auth calls (`_checkOwner()`, `_checkRole(r)`) are normalized to guard checks. Unresolved imported `onlyX` modifiers are normalized to `require(msg.sender == x)`. `inlined_calls` is now truthful | `graph_builder.py`, `main.py`, `storage.py` | `edge_helper_guard.setFee` SAFE; imported `onlyAdmin` and inherited `_checkOwner()` not flagged |
| **T3b References** | 6 new **synthetic** templates (escrow refund, escrow release, withdraw-to-recipient, unpause, upgradeTo, kill/selfdestruct), each with `template_origin: synthetic`, `audit_status: Not independently audited`, `modelled_on`. New families plus a leading-verb rule (refund*, release*, withdraw*, upgrade*, kill*…) | `reference_contracts.json`, `extractor.py` | Rebuilt with the shared builder (19 refs, consistency test passes); provenance test |
| **T11 Security** | `POST /api/audit-db` needs an admin token (`ASTRO_ADMIN_TOKEN` + `X-ASTRO-Admin-Token` header), or is local-only when no token is configured. The server always rebuilds the graph from source (a client-supplied ACFG is ignored), caps source at 20 KB, and tags entries `user_submitted`. CORS: explicit allow-list (env-overridable), no wildcard, no credentials, GET/POST only. SPA fallback: realpath containment check | `main.py` | 403/200/422 tests with the DB write stubbed; CORS preflight test (evil origin rejected, localhost allowed) |
| **T13 Risk** | Risk = 50 % Sim_patch + 30 % normalized similarity gain + 20 % vote agreement; severity bands come from the score; the function name is no longer used. Unassessed → `risk_assessed: false`, "Not Assessed" | `similarity_engine.py`, `main.py` | Test: the same graph under different names scores within 1 point (the residual comes from ENTRY-node token overlap) |
| **T10 Frontend** | `npm install` of the declared deps (no lockfile exists; `node_modules`, `package-lock.json` and `dist` are gitignored); `vite build` OK (1,638 modules). Browser smoke test in the built-in browser against the FastAPI-served SPA: engine Online; ROI sample analyzed; `transferOwnership` Critical (Sim_orig 0.79 → Sim_patch 0.96, votes +1); `invest()`/`claimRewards()` shown in amber as "No Audited Reference (not assessed)"; the Reference DB tab lists the synthetic templates | — | Real browser; `data/history.json` restored afterwards |

**Finding from T10 (not fixed, P2):** `frontend/.env.production` bakes `https://atro-scac.onrender.com/api` into every production build, so a locally served build talks to Render rather than the local backend. This is harmless on the unified Render service (same host). For local demos, build with `VITE_API_BASE_URL=http://localhost:8000/api npm run build` or use `npm run dev`.

**Original 12 audit cases after P1:** **8 strict passes** (2, 3, 4a, 4b, 4d, 5, 6 → 422, 7 → INSUFFICIENT_REFERENCE), **0 wrong SAFE/VULNERABLE verdicts**, and 4 not assessed (1 and 4c INCONCLUSIVE at 0.799, just below α; 8 and 9 INSUFFICIENT_REFERENCE).

**Remaining limitations (verified):**
1. **Held-out false positive:** a user withdrawing their *own* balance (`SavingsVault.withdraw`) is flagged, because it is structurally close to the owner-only withdraw templates. The paper's method has the same ambiguity. A fix needs a safe "pull-payment" template, validated on fresh held-out data (P2).
2. 9 of 31 development functions and 2 of 11 held-out functions are not assessed (no counterpart, or inconclusive). They are reported as such and never counted as SAFE.
3. References are paraphrased or synthetic, not independently audited code.
4. The regex parser lists some local variables as state variables (visible in the UI structural model). There is no full Solidity grammar.
5. The `release*` verb rule can match permissionless vesting `release()` functions. Eq. 1 then judges them against the escrow template, which may produce a false positive.
6. The UI reports API errors with a blocking `alert()` (it works, but is basic). The Reference DB tab does not yet display `template_origin`.


---

## 9. Final completion phase (2026-12-01)

### 9.1 Held-out false positive (`SavingsVault.withdraw`): diagnosis and fix
- **Cause:** the function's only counterpart was the owner-only `withdraw(uint256)` template (vote +1: Sim_orig 0.70 → Sim_patch 0.91). The reference DB had **no benign counterpart**, while the paper's Eq. 1 relies on benign audited functions to vote −1.
- **Fix (graph evidence, no name exceptions):**
  1. Added verbatim real-world references, including WETH9 `withdraw`/`deposit` (permissionless pull pattern).
  2. Added a node attribute `caller_scoped`: an IF/STATE_ASSIGN node checks or writes caller-keyed state (`x[msg.sender]`). A CALL node is caller-scoped when its amount is debited from, or read from, caller-keyed state (lightweight data flow).
  3. A scope mismatch, like a guard mismatch, halves node similarity on IF/STATE_ASSIGN/CALL nodes. These are different security classes of operation.
  4. Fixed a classification bug: `(bool ok, ) = to.call{value: x}("")` is now a CALL node, not STATE_ASSIGN.
- The drains are still detected (`emergencyWithdraw`, the demo `withdraw`, `TreasuryDrain.withdraw`). Adding the benign reference alone had turned one drain into an FN; the scope attribute was needed and restored it.

### 9.2 Validation on independent data
- **Held-out #1 (official result, unchanged, recorded before this phase):** 3 TP, 1 FP, 5 TN, 0 FN, 2 unassessed (`docs/experiment_results_heldout.json`). The post-fix re-run (3 TP, 0 FP, 7 TN, 0 FN) is **not independent evidence**, because the fix was motivated by this set (`docs/experiment_results_heldout_postfix_NOT_INDEPENDENT.json`).
- **Held-out #2 (fresh, written after the design was frozen, run once):** **2 TP, 2 FP, 3 TN, 0 FN, 1 unassessed** (precision 50 %, recall 100 %, 7/8 assessed; `docs/experiment_results_heldout2.json`). Remaining FPs:
  - `withdrawTo` (user sends *own* balance to an arbitrary address). It is near-identical to the owner-only `withdraw(address,uint256)` template.
  - `withdrawRewards` (read, zero, send). Decided by the paper's even-M tie-break on a 0.004 similarity margin.

  Both are limits of similarity-based detection with a small reference DB. They were **not** tuned away.

### 9.3 Frontend connectivity
`frontend/src/api.js`: a page opened on localhost always uses the local backend (same origin `/api` when served by FastAPI, `http://<host>:8000/api` from the Vite dev server). Deployed builds use `VITE_API_BASE_URL` (`.env.production` → Render, unchanged), falling back to same-origin `/api`. Verified in a real browser:
- the production build (Render env) served by FastAPI on :8000 called `localhost:8000/api`, showed "Online", and analysed the treasury sample (`withdraw` Critical, votes +1, risk 86; `setOwner` Protected);
- the Vite dev server on :5173 called `:8000/api` (CORS allow-list OK, no console errors).

### 9.4 Partial requirements
| Requirement | Change | Status |
|---|---|---|
| Parser accuracy / state variables (R2) | State variables are read from top-level declarations only (nested bodies masked), so locals are no longer reported. Supports nested mappings, arrays, `address payable`, user-defined types, constants/immutables. State writes exclude comparisons (`owner == x`) and include mapping writes, `++/--`, `push/pop`, `delete` | **COMPLETE** (tested) |
| Structural relationships (R2/R4) | Internal-call edges resolved after all functions are parsed (forward references); relationships `APPLIES_MODIFIER`, `MODIFIES_STATE`, `EXTERNAL_CALL`, `CALLS_INTERNAL` verified through the API | **COMPLETE** (tested) |
| Audited references (R7) | 9 **verbatim** references with `source_url`, `license`, `audit_status`: OpenZeppelin Contracts v4.9.3 (`transferOwnership`, `renounceOwnership`, `grantRole`, `revokeRole`, `mint`, `pause`, `unpause`; MIT; library with published audits, but this project does not claim each exact function version was covered by a full-scope third-party audit) and WETH9 (`withdraw`, `deposit`; GPL-3.0; no audit report verified). Every entry is tagged `verbatim` / `synthetic` / `paraphrased` | **COMPLETE with disclosed caveat** |
| Solidity parser *library* (R12) | Not changed. The project uses its own structural validator + regex/brace extractor, not a grammar-based parser library | **PARTIAL**, see §9.6 |

### 9.5 Final verification (all measured in this session)
- `python -m pytest tests -q` → **44 passed**.
- Development benchmark (31 functions): 9 TP, 0 FP, 15 TN, 0 FN, 7 unassessed (24/31 assessed). Optimistic: partly used for design.
- Original 12 audit cases: **9 strict passes, 0 wrong verdicts**, 3 unassessed (1 and 4c at 0.799; 9 has no counterpart).
- Runtime: ≈ 7 ms per benchmark contract; 200-function contract ≈ 1.1 s; peak ≈ 8.5 MB.
- Real-browser end-to-end runs in both serving modes (§9.3).

### 9.6 Readiness verdict: **FUNCTIONALLY COMPLETE — REMAINING LIMITATIONS**
12 of 13 mandatory requirements are complete and verified. Outstanding:
- **R12, Solidity parser library:** a grammar-based parser (e.g. `solidity-parser` (ANTLR) or `py-solc-x` + solc AST) would replace the regex extractor. It needs new dependencies (and a solc binary download for py-solc-x) and an extractor rewrite: **≈ 4–6 h**, needs approval. If the examiners accept a custom parser as the abstract's "Solidity Parser", this item can be considered satisfied.

Detection-quality limits (not abstract requirements, but they must be disclosed in the viva):
- Held-out #2 precision is 50 % (2 FPs on user-funds withdrawals).
- 1 of 8 held-out-#2 functions and 7 of 31 development functions are not assessed.
- All benchmarks are small and self-authored.


---

## 10. R12 verification and final submission readiness (2026-12-01)

### 10.1 What the approved abstract says
| Location in `docs/approved_abstract.txt` | Exact wording | Kind |
|---|---|---|
| Abstract, line 18 | "analyzes Solidity smart contract source code, extracts structural and functional relationships" | Functional |
| Proposed System, line 61 | "extracts important components, including functions, modifiers, variables" | Functional |
| Software Requirements, line 110 | "Libraries & Frameworks : Solidity Parser, Graph Analysis Libraries" | Software / library |

### 10.2 Assessment
- **Functional compliance: satisfied.** The custom parser (`backend/extractor.py`) extracts contracts, inheritance, functions (parameters, visibility, mutability, modifiers, line ranges), modifiers, state variables (types, visibility, nested mappings, arrays, user-defined types; locals excluded), state writes, external calls and internal-call/modifier relationships. It validates input structurally (HTTP 422 on malformed source). This is verified by tests (`test_parser_state_variables_exclude_locals_and_handle_types`, `test_structural_relationships_exposed_in_api`, validation and pipeline tests) and by the real-browser runs.
- **Explicit library requirement: not satisfied by a third-party library.** "Solidity Parser" is listed under *Libraries & Frameworks*, so the natural reading is a parser library. **No third-party Solidity parser is installed or used.** `pip list` shows no `solidity-parser`, `py-solc-x` or `slither`, and `backend/requirements.txt` lists none. The "Graph Analysis Libraries" part is satisfied (NetworkX, SciPy).
- **Status: R12 = PARTIAL.** It is functionally met, but the stated library choice differs. It is not claimed as complete.

### 10.3 Known limitations of the custom parser (disclose in the report/viva)
1. Regex + brace matching, not a full Solidity grammar. It is not equivalent to `solc`, and valid-but-unusual syntax may be mis-parsed.
2. Validation is structural only: balanced brackets, terminated strings and comments, and a contract/library/interface declaration. Statement-level errors such as `x = ;` inside balanced braces are not rejected.
3. No inheritance resolution across files: imported modifiers and helpers are normalized by convention (`onlyX`, `_checkOwner()`, `_checkRole()`), not resolved.
4. Function-level graphs are linear sequences with IFNG groups; `if/else` branches and loops are not modelled as separate paths.
5. Internal helper inlining is one level deep; there is no recursion or full interprocedural analysis.
6. Line numbers use a textual search for `function <name>`, which can be off when one function name is a prefix of another.
7. Overloaded functions with the same name, `fallback`/`receive`, assembly blocks and `try/catch` are not specifically handled.

### 10.4 Final verification (this session)
- `python -m pytest tests -q` → **44 passed**.
- `npm run build` → OK (production build keeps the Render API URL for deployed hosts).
- Real-browser check: backend serving the built SPA on :8000 shows "Online". The ROI sample gives `transferOwnership` Critical (votes +3), with `invest()`/`claimRewards()` shown as "No Audited Reference (not assessed)". All current API calls return 200. `data/history.json` was restored afterwards.

### 10.5 Results that must stay visible
- Independent held-out data (19 functions): 5/5 vulnerable detected, **3 false positives (precision 62.5 %)**, 16/19 assessed. **Held-out #2 alone: precision 50 %** (FPs: `withdrawTo`, a user sending their own balance to any address; `withdrawRewards`, decided by the paper's tie-break on a 0.004 margin).
- Development set (31 functions): 9 TP, 0 FP, 0 FN, 24/31 assessed. Optimistic, because it was used during design.
- All benchmarks are small and self-authored; they are not comparable to the paper's 78.33 % precision on 300 real contracts.

### 10.6 Submission readiness
- **Mandatory abstract coverage: 12 / 13 COMPLETE (92 %). R12 PARTIAL** (custom parser instead of a parser library).
- **Status: FUNCTIONALLY COMPLETE — REMAINING LIMITATIONS.** The system works end to end and implements the abstract's functional pipeline with the ASTRO method.
- **Ready for college submission**, provided the R12 deviation and the detection limitations above are disclosed in the report (suggested wording: *"Solidity parsing is implemented by a custom lightweight parser developed for this project rather than a third-party parser library; it covers the constructs required by the system, with the limitations listed in §10.3."*). If the evaluation committee strictly requires a third-party parser library, closing R12 is estimated at 4–6 h plus dependency approval.
