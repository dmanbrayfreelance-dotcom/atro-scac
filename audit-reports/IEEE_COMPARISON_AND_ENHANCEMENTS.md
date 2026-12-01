# IEEE Base-Paper Comparison and Verified Enhancements

Base paper: Li et al., "ASTRO: Detecting Access Control Vulnerabilities in Smart Contracts", *IEEE TSE* 51(12), Dec 2025 (`docs/ieee_base_paper.pdf`). Method references are to §IV-B/C, Eq. 1, Algorithm 1, Algorithm 2, and §VI-E of `docs/ieee_base_paper.txt` (lines ≈520–850, 1228–1245).

## 1. Component-by-component comparison

| # | Paper component | Our implementation | Classification | Technical consequence |
|---|---|---|---|---|
| 1 | Candidate function extraction (public/external, state-changing) | `extractor.py:336` same rule | **Faithful** | — |
| 2 | Audited reference DB (13,294 compiled audited contracts) | 9 hand-written "safe" snippets + 4 "vulnerable" snippets; 6/13 ACFGs hand-edited | **Simplified (heavily)** | Coverage limited to ~9 function kinds; anything else has no real counterpart |
| 3 | Function matching (target ↔ DB counterpart; unmatched functions are not assessed) | Signature/name/keyword match, **then fallback to all refs** (`main.py:169`) | **Deviates** | Unrelated functions (`deposit`, `vote`) are judged against `transferOwnership` → false positives |
| 4 | ICFG construction (Sailfish + Slither, interprocedural) | Linear per-function CFG; no branches, loops, or callee inlining | **Simplified** | Cannot see guards inside internal helpers (case 4d fails); branch structure lost |
| 5 | ICFG pruning (event statements, node merging, Alg. 2) | Emit removal + pred→succ reconnection | **Equivalent (for the simplified graph)** | Verified: event noise does not change scores |
| 6 | Function-level normalization (inline callees/modifiers into caller) | Modifiers inlined (require-only parsing) + name-based fallbacks; **internal calls not inlined** although `inlined_calls` is reported | **Partial** | Guards in `if…revert` modifiers or helper functions are missed → false positives |
| 7 | Statement-level normalization (require/assert/if-revert → IFNG) | `graph_builder.py:200-311` | **Faithful** | Verified: inline if-revert and require give equivalent graphs |
| 8 | ACFG (AST features from Slither attached to nodes; dedicated revert node type) | Node attrs: type, is_guard, reads_sender, modifies_state, code; REVERT node type | **Simplified** | Fewer features; `is_guard` is a lexical heuristic that misfires on `bal[msg.sender]` |
| 9 | Bipartite graph matching (Hungarian, Riesen–Bunke style) | `scipy.linear_sum_assignment` on node-similarity matrix | **Partial** | **Edge structure ignored**: two graphs with the same node multiset but different order score identically |
| 10 | Two-step comparison: sim_orig, then patch with IFNG at **mapping-derived insert points** | sim_orig, then IFNG **always inserted after ENTRY** | **Simplified** | Acceptable for entry guards; cannot model mid-function checks |
| 11 | Vulnerability assessment Eq. 1: +1 if sim_patch ≥ α ∧ sim_patch ≥ sim_orig; −1 if sim_orig ≥ α ∧ sim_orig > sim_patch; else 0 | Guard-flag-first rules; +1 allowed at sim_patch 0.70 (Δ > 0.15) or **any** sim_patch with Δ ≥ 0.20; guarded → −1 at any similarity | **Deviates (fundamental)** | Detection is driven by a lexical rule; similarity is secondary. This is the deviation most likely to undermine the claim that the project "is based on ASTRO" |
| 12 | Statistical aggregation (drop lowest when M even; Σ > 0 → vulnerable) | `aggregate_votes` implements the same drop/sum | **Faithful** | Inputs (votes) are non-paper, so the faithful aggregation inherits the deviation |
| — | Contract-level rule (any vulnerable function → vulnerable contract) | `main.py:280` | **Faithful** | Hides function-level errors in metrics (see Performance report) |
| — | α = 0.8 | `ALPHA_THRESHOLD = 0.80` | **Faithful constant, not faithfully applied** | See #11 |

### Fundamental deviations that must be fixed before claiming "ASTRO-based"
1. **#11 Eq. 1 replaced by guard-flag rules.** Fix: compute votes strictly per Eq. 1. Keep `is_guard` only as a node feature inside the similarity function.
2. **#3 fallback to all references.** Fix: no counterpart means `NOT_ASSESSED` (the paper's behaviour), shown as such in the UI.

Everything else can be defended in a B.Tech viva as a documented simplification.

## 2. Verified enhancements beyond the paper / minimum abstract

Only features confirmed in code are listed. "Verified" = [RUN] or clear [STATIC] evidence.

| Enhancement | Base paper | Our project | Evidence | Practical benefit | Type |
|---|---|---|---|---|---|
| Interactive web dashboard (scanner, samples, reference DB, history) | CLI/research prototype | React 18 + Vite + Tailwind SPA, FastAPI backend | `frontend/src/components/*`; API [RUN] | Usable by non-experts; demo | User-facing (also an abstract requirement, not novelty) |
| ACFG / node-mapping inspector | Figures only | `GraphInspector.jsx` renders original, patched, and mapping | [STATIC] | Explains *why* a function was flagged | User-facing / explainability |
| Function-level localization with line range | Function-level report | `localize_vulnerability` | [RUN] | Points auditor at code | User-facing (abstract future scope) |
| Severity classes + 0–100 risk score | Binary verdict | Name-keyword severity × confidence | [RUN] | Triage | User-facing (heuristic; not a methodological contribution) |
| Remediation suggestions (patch snippet) | None | Templated patch + steps | [RUN] | Actionable output | User-facing (abstract future scope) |
| Known-vulnerable pattern comparison | Not used | 4 exploit-pattern ACFGs, direct-match rule | [RUN] | Extra evidence in explanations | Methodological *addition*, **unvalidated**: no ablation shows it helps |
| Pruning/normalization transparency (`pruning_summary`, `ifng_node_groups`) | Not exposed | Returned per function | [RUN] | Teaching/demo value | Explainability (note: `inlined_calls` is inaccurate) |
| Scan history + sample loader + reference registrar | — | `storage.py`, tabs | [RUN] API | Demo convenience | Engineering |
| Pre-computed reference ACFGs | Paper also pre-builds the DB offline (5,415 s one-off) | JSON cache | [STATIC] | Fast startup | **Already in paper**, not an improvement |
| Cloud deployment config (Render/Vercel) | — | `render.yaml`, `vercel.json` | [STATIC] | Remote demo | Engineering (not verified live) |

### Claims from reports 01–09 that are **not** supported
| Claim | Why unsupported |
|---|---|
| "~1,830× speedup (9.16 ms vs 16.79 s)" | Paper: 1,159 comparisons/contract against a 13,294-contract DB, including ACFG compilation via Slither. Ours: ≤ 26 comparisons against 13 snippets. Different workload, dataset, and hardware, so the ratio is meaningless. |
| "Faithfully implements Eq. 1 / Algorithm 1" | Contradicted by `similarity_engine.py:143-162` (see #11). |
| "100 % precision vs paper's 80.65 %" | 11 self-authored contracts at contract level vs paper's wild dataset; function-level precision on the same run is 66.7 % (see Performance report). |
| "Dual reference evaluation is a research contribution" | No ablation; the vulnerable-pattern rule only adds VULNERABLE verdicts and never changes a measured outcome on the benchmark. |
| "Line-level localization is a research contribution" | The paper also reports at function level; ours adds a line range found by text search. This is a UI feature. |

## 3. Defensible project contributions (suggested viva wording)
1. A **lightweight, dependency-free re-implementation** of the ASTRO two-step ACFG comparison (pruning, IFNG normalization, Hungarian matching, Eq. 1 voting, *after the P0 fix*) that runs in milliseconds on a laptop without Slither/Sailfish.
2. An **explainable web front end** that shows the original graph, the patched graph, the node mapping, and the score delta behind each verdict.
3. **Abstract future-scope features delivered**: localization, severity classification, remediation templates.
4. An **honest, small, labelled function-level benchmark** with reproducible metrics (after P1 task T8).

Do not claim research novelty, superiority over the paper, or speedups.

---

## 4. P0 update (2026-12-01)

| # | Component | Before | After P0 |
|---|---|---|---|
| 3 | Function matching | Deviates (fallback to all refs) | **Equivalent**: tiered signature/name/family matching; unmatched functions are not assessed (`INSUFFICIENT_REFERENCE`) |
| 6 | Function-level normalization | Partial | Partial (modifier `if…revert` now inlined; helper calls still not inlined) |
| 8 | ACFG `is_guard` feature | Lexical, misfires on `bal[msg.sender]` | Caller-authorization semantics only; used as a node feature, never as a verdict |
| 10 | Insert points | IFNG always inserted | **Equivalent (lite)**: inserted only where a reference guard IFNG is unmatched in the node mapping, else Sim_patch = 0 (paper behaviour) |
| 11 | Eq. 1 vulnerability assessment | Deviates (fundamental) | **Faithful** |
| — | Known-vulnerable patterns | Could override verdicts | Supplementary evidence only (displayed separately) |

Both fundamental deviations from §1 are resolved, so the project can now be described as an ASTRO-based (simplified) implementation. Component #9 (node-only bipartite similarity) remains the main simplification, and it now accounts for the remaining false negative.


---

## 5. P1 update (2026-12-01)

| # | Component | After P1 |
|---|---|---|
| 2 | Audited reference DB | Simplified: 15 safe templates (9 paraphrased, 6 synthetic, provenance recorded) + 4 vulnerable patterns. None is audited code |
| 6 | Function-level normalization | **Equivalent (one level)**: modifiers, internal helper checks, inherited auth calls, imported `onlyX` |
| 9 | Bipartite graph matching | **Equivalent (simplified)**: Hungarian node assignment, symmetric (Dice) normalization, plus a control-flow order-consistency edge term. This approximates the paper's bipartite GED-style similarity; the exact cost model is not reproduced |

New verified enhancement: **evidence-based risk scoring** (Sim_patch, similarity gain, vote agreement), replacing name-based severity. The project still makes no claim of outperforming the paper: the held-out set is only 11 functions.


---

## 6. Final phase (2026-12-01)

| # | Component | Final status |
|---|---|---|
| 2 | Audited reference DB | Simplified: 28 entries. 9 verbatim (OpenZeppelin v4.9.3 + WETH9, with source URLs and licenses), 6 synthetic, 9 paraphrased audited-safe entries, and 4 synthetic known-vulnerable patterns. The paper used 13,294 compiled audited contracts |
| 8 | ACFG node features | Simplified, with two security attributes beyond the paper's description: `is_guard` (caller authorization) and `caller_scoped` (operation on the caller's own state, including a lightweight amount data flow) |
| 9 | Bipartite matching | Hungarian + Dice normalization + control-flow order term + semantic class penalties (guard / scope mismatch) |
| 11–12 | Eq. 1 voting + aggregation | **Faithful** (including the even-M tie-break; held-out #2 shows a case where that tie-break decides on a 0.004 margin) |

**Defensible enhancements beyond the paper (all verified, none claimed to beat the paper):**
- web dashboard with graph inspector;
- `INSUFFICIENT_REFERENCE` / `INCONCLUSIVE` reporting instead of silent SAFE;
- evidence-based risk score;
- caller-scope data-flow attribute that separates pull-payment withdrawals from drains;
- reference-DB provenance tracking (`verbatim` / `synthetic` / `paraphrased`, URL, license, audit status);
- hardened reference-DB writes.
