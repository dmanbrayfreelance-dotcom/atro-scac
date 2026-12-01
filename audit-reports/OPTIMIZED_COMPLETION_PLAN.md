# Optimized Completion Plan

Goal: the shortest path to a **technically honest, fully working** B.Tech project that meets every mandatory abstract requirement. All estimates are **provisional** and assume one developer familiar with the codebase. Every fix reuses existing modules; no rewrites, no new heavy dependencies, no GPU, no training, no chain scanning.

## P0 — Critical (blocks abstract alignment or the methodological claim)

| ID | Task | Current problem | Minimal fix | Est. | Depends on |
|---|---|---|---|---|---|
| T1 | Make votes follow paper Eq. 1 | `similarity_engine.py:143-162` decides by lexical `is_guard` first; +1 allowed below α | Replace the branch logic with Eq. 1 (`+1` if sim_patch ≥ α ∧ sim_patch ≥ sim_orig; `−1` if sim_orig ≥ α ∧ sim_orig > sim_patch; else 0). Keep `is_guard` only as a node feature. Re-tune α (e.g. sweep 0.6–0.9 on the benchmark) and document the chosen value | 2 h | T3, T4 (calibration needs consistent refs and the guard fix) |
| T2 | Stop judging functions that have no counterpart | `main.py:169-170` falls back to every reference → `deposit`/`invest`/`vote` flagged | If `matched_refs` is empty → verdict `NOT_ASSESSED` (risk 0, explained in the UI). Optionally tighten `match_candidate_functions` keyword rules | 0.5 h | — |
| T3 | Make the reference DB consistent and honest | 6/13 stored ACFGs ≠ builder; loose provenance; `burn` marks a balance check as a guard | Script: wrap each `source_code` in `contract W { … }`, rebuild the ACFG with `ACFGBuilder`, overwrite `acfg`. Relabel contract names as "OZ-style template" where not verbatim. Add the source URL field where real. Drop or relabel `burn` | 1–1.5 h | T4 |
| T4 | Fix the lexical guard heuristic | `extractor.py:549` treats any `msg.sender` as a guard | Guard only when `msg.sender`/`tx.origin` is **compared** (`==`/`!=`) to a non-mapping identifier, or `hasRole`/`isOwner`/`_checkOwner`/`only*` patterns. `bal[msg.sender] >= x` stops being a guard. Apply the same rule in `graph_builder.py:201` and the modifier parser | 0.75 h | — |
| T5 | Reject invalid Solidity | `main.py:123-140` returns 200 SAFE for garbage | If no `contract`/`library` found, or braces unbalanced → HTTP 422 "Unable to parse Solidity source". Keep "no candidates" SAFE only when a contract parsed | 0.5 h | — |

**P0 total ≈ 5–5.5 h.** After P0, the decision really is graph-similarity-driven, and the flagship demo stops flagging `invest()`/`claimRewards()`.

## P1 — Important (correctness, demo reliability, honest documentation)

| ID | Task | Current problem | Minimal fix | Est. | Depends on |
|---|---|---|---|---|---|
| T6 | Complete normalization | Modifier bodies with `if…revert` ignored (`graph_builder.py:181`); internal helper guards not inlined; unknown imported `only*` modifiers ignored | Reuse `SolidityExtractor._parse_statements` on modifier bodies (it already handles if/revert). Inline one level of `internal_calls` statements. Treat undefined `only*` modifiers like the `onlyOwner` fallback. Make `inlined_calls` truthful | 1.5 h | T4 |
| T7 | Add structure to graph similarity | `compute_graph_similarity` ignores edges | Add a cheap edge-consistency term after assignment (fraction of target edges whose mapped endpoints are also an edge in the reference) and blend it (e.g. 0.8 node + 0.2 edge). Document it as approximating Riesen–Bunke | 1 h | before T1 calibration ideally |
| T8 | Function-level labelled benchmark + metrics | Metrics are contract-level on 11 self-authored files; script overwrites tracked JSON | Add ≈ 20 contracts / 40 functions per [PERFORMANCE_AND_RESULTS.md §7](PERFORMANCE_AND_RESULTS.md) with `labels.json`. Extend `run_audit_experiments.py` to report both levels and to write to `--out` (default not tracked) | 2 h | T1–T6 |
| T9 | Regression tests | No unit tests; `test_e2e.py` needs a live server and writes history | `tests/test_pipeline.py` with `fastapi.testclient` (httpx is already installed) covering the 12 edge cases; monkeypatch `storage.save_history_entry` | 1 h | T8 |
| T10 | Frontend verification + verdict display | Not built/tested; LOW_CONFIDENCE/NOT_ASSESSED look like SAFE (`ScannerTab.jsx:373`) | `npm install && npm run build` (needs approval), open in browser, run the 5 samples + invalid input; add amber styling for non-binary verdicts | 1 h | T2, T5 |
| T11 | Hardening for the public demo | Unauthenticated `POST /api/audit-db`; no size cap; CORS `*` + credentials; SPA path join | Gate audit-db writes behind an env flag (off in prod). Cap source at ~200 KB and ~100 candidate functions. Remove `"*"` or set `allow_credentials=False`. Normalize the SPA path and verify it stays under `dist/` | 0.75 h | — |
| T12 | Correct documentation claims | README + reports 01–09 claim 100 % compliance, 1,830× speedup, faithful Eq. 1 | Banner already added to the superseded reports; rewrite the README "Results" to cite measured function-level numbers and remove the speedup claim | 0.5 h | T8 (final numbers) |
| T13 | Risk score tied to evidence | Score driven by function name | `score = f(vote margin, sim_patch − sim_orig, sim_patch)`; keep the name-based severity as a secondary label | 0.5 h | T1 |

**P1 total ≈ 8–8.5 h.**

## P2 — Optional

| ID | Task | Est. |
|---|---|---|
| T14 | Fix line numbers (regex `\bfunction\s+name\s*\(` searched within the contract span) | 0.3 h |
| T15 | Replace regex parser with `solidity-parser` (ANTLR) or `py-solc-x` AST (needs approval: new dependency + solc download) | 4–6 h |
| T16 | Move `data/history.json` out of git (`.gitignore`, create on start) and add file locking | 0.3 h |
| T17 | Mid-function IFNG insertion using node mapping (paper's FindInsertPoints) | 2 h |
| T18 | Ablation: with vs without the known-vulnerable pattern rule, and with vs without pruning/normalization, on the T8 benchmark | 1 h |
| T19 | Exportable PDF/JSON report, batch upload | 2 h |
| T20 | Delete scratch helpers in `docs/*.py` (needs your approval; not done in this audit) | 0.1 h |

## Minimum viable completion path

```
T4 (guard heuristic) ─┐
T5 (invalid input)    ├─► T3 (rebuild refs) ─► T7 (edge term) ─► T1 (Eq. 1 + α sweep) ─► T6 (normalization)
T2 (no-counterpart)  ─┘                                                     │
                                                                            ▼
                            T8 (benchmark) ─► T9 (tests) ─► T10 (UI check) ─► T11 ─► T12/T13 (docs, score)
```

## Time estimates (provisional)

| Scope | Tasks | Estimate |
|---|---|---|
| 1. Critical fixes only | T1–T5 | **≈ 5–6 h** |
| 2. Full abstract alignment + functional validation | T1–T13 | **≈ 13–15 h** (≈ 2 working days) |
| 3. Optional enhancements + polish | + T14, T16–T19 (excluding T15) | **≈ 19–21 h**; +4–6 h if T15 is chosen |

## Recommended next phase

**Phase "Similarity-driven detection" = T4 → T2 → T5 → T3 → T1 (≈ 5–6 h).** It removes the only deviations that could invalidate the "based on ASTRO" claim, fixes the visible false positives in the flagship demo, and gives T8/T9 a stable target. Re-run `docs/run_audit_experiments.py` and the 12 edge cases after it.

---

## Status update (2026-12-01): P0 complete

| ID | Status | Note |
|---|---|---|
| T1 Eq. 1 voting | ✅ Done | α = 0.80, not tuned |
| T2 No-counterpart → INSUFFICIENT_REFERENCE | ✅ Done | |
| T3 Reference graphs rebuilt + consistency test | ✅ Done | Provenance relabelling done via `provenance_note`. Adding new templates is still open (now P1 T3b) |
| T4 Guard heuristic | ✅ Done | Plus modifier `if…revert` parsing (part of T6) |
| T5 Reject invalid Solidity | ✅ Done | Structural validation |
| T9 Regression tests | ✅ Partly done | `tests/test_p0.py` (30 tests) |
| T8 Function-level benchmark | ✅ Partly done | `test_contracts/labels.json` (15 contracts / 31 functions); runner reports both levels and uses `--out` |

### Revised P1 (optimized), about 4–5 h
| ID | Task | Est. |
|---|---|---|
| T7 | **Edge- and size-aware similarity** (e.g. GED-style insertion/deletion cost, or normalizing by the reference size with an edge-consistency term), then re-check α on a *dev* split | 1–1.5 h (highest value: fixes the TreasuryDrain FN and the short-function INCONCLUSIVEs) |
| T3b | Add 4–6 audited templates (escrow refund/release, generic owner-only setter, withdraw-to-recipient, setQuorum-style config) | 0.75 h |
| T6 | Inline one level of internal helper calls; treat undefined imported `only*` modifiers as guards | 0.75 h |
| T10 | `npm install && npm run build` + browser smoke test of the 5 samples and invalid input (needs approval) | 0.5 h |
| T11 | Disable public `POST /api/audit-db` in production; tighten CORS; check the SPA path | 0.5 h |
| T13 | Risk score from vote margin and similarity, not function name | 0.5 h |
| T12 | Final README/report numbers after T7 | 0.25 h |

Full abstract alignment (P1) is now estimated at **about 4–5 developer-hours**. P2 is unchanged.


---

## Status update (2026-12-01): P1 complete

| ID | Status | Note |
|---|---|---|
| T7 Edge- and size-aware similarity | ✅ Done | Dice normalization + order-consistency edge term (w = 0.20); α unchanged |
| T3b Reference templates | ✅ Done | 6 synthetic templates, provenance recorded |
| T6 Helper/modifier normalization | ✅ Done | One-level inlining; imported `onlyX` |
| T10 Frontend build + browser smoke test | ✅ Done | Build OK; real-browser run of the ROI sample |
| T11 Hardening | ✅ Done | Admin token / local-only writes, CORS allow-list, SPA path containment |
| T13 Evidence-based risk | ✅ Done | Function name no longer used |
| T12 Documentation | ✅ Done | Reports + README |

### Remaining (all optional / P2), about 4–6 h in total
| Task | Est. |
|---|---|
| Safe "pull-payment / own-balance withdraw" template + fresh held-out set (addresses the held-out FP) | 1 h |
| `api.js`: use same-origin `/api` when the SPA is served by the backend (removes the `.env.production` local-demo pitfall) | 0.25 h |
| Show `template_origin` / `audit_status` in the Reference DB tab; replace `alert()` with an inline error banner | 0.75 h |
| Replace verbatim-unverified references with a few real OpenZeppelin functions (with commit URLs) | 1 h |
| Solidity parser library (py-solc-x / solidity-parser) instead of regex, fixing locals reported as state variables | 3–4 h (optional) |


---

## Final status (2026-12-01): FUNCTIONALLY COMPLETE — REMAINING LIMITATIONS

Done in the final phase: held-out FP diagnosis (benign verbatim references + caller-scope data flow + low-level-call classification fix), fresh held-out #2, local/production API URL resolution, parser state-variable/write/internal-call accuracy, 9 verbatim references with provenance. 44 tests pass.

| Outstanding | Type | Est. |
|---|---|---|
| R12: grammar-based Solidity parser library instead of the regex extractor | Abstract requirement (partial) | 4–6 h, needs dependency approval |
| Held-out #2 FPs on user-funds withdrawals (`withdrawTo`, CEI `withdrawRewards`) | Detection quality | 1–2 h (more benign references of these shapes, validated on a *new* held-out set) |
| Replace `alert()` with an inline error banner; show `template_origin` in the Reference DB tab | UI polish | 0.75 h |
