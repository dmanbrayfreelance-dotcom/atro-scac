# Abstract Requirements Matrix

Source of truth: `docs/approved_abstract.pdf` / `.txt` (4 pages). Audit date 2026-12-01.
Status rule: **COMPLETE** only when the code exists **and** runtime evidence shows it behaving correctly on representative inputs, including the negative cases in [ASTRO_END_TO_END_AUDIT.md §2.1](ASTRO_END_TO_END_AUDIT.md).

## 1. Requirement classification

| Class | Items |
|---|---|
| **Mandatory (abstract)** | Accept Solidity source; extract functions, modifiers, variables and relationships; graph representation; pruning; normalization (coding style, conditionals, access modifiers); comparison with references from **audited and known-vulnerable** contracts using **graph similarity**; vulnerability scores; suspicious-function identification; web UI showing indicators, similarity scores and results; stated SW/HW stack |
| **Supporting technical components** | Candidate selection (public/external, state-modifying); reference matching; IFNG; threshold; vote aggregation; parse-error handling |
| **Abstract "future enhancements" (optional)** | Vulnerability localization; severity classification; secure-implementation recommendations |
| **Optional** | History, sample loader, reference-DB browser/registrar, graph inspector, deployment |
| **Research-level, not required** | Sailfish/Slither ICFG, 13k-contract audited DB, GPT-4o comparison, ablation study, 300/374-contract wild evaluation |

**Abstract vs paper contradictions and the simplest defensible choice**
- The abstract says references come from "audited **and known vulnerable**" contracts; the paper uses audited (benign) only. → Keep both, but known-vulnerable matches should only *support* a verdict, never replace Eq. 1.
- The abstract says "Solidity Parser" library; the paper uses Slither/Sailfish. → A regex parser is acceptable for a B.Tech scope **if** it rejects unparseable input and is documented as simplified. `solidity-parser`/`py-solc-x` stays optional (P2).
- The abstract claims the approach "reduces false positives". → This is a goal, not a feature. Report measured FP rate honestly; do not claim it beats the paper.

## 2. Mandatory requirements

| ID | Requirement | Status | Code evidence | Test evidence | Gap | Priority | Est. |
|---|---|---|---|---|---|---|---|
| R1 | Accept Solidity source (paste + `.sol` upload) | **COMPLETE** | `backend/main.py:112,320`; `ScannerTab.jsx:141-152` | [RUN] paste 200, upload 200, empty 400, binary 400 | — | — | 0 |
| R2 | Extract functions, params, modifiers, state vars, relationships | **PARTIAL** | `backend/extractor.py:111-378` (regex) | [RUN] correct on all 11 benchmark files | Limited state-var types (`:226`); line numbers from first textual match (`:283`); no grammar | P1/P2 | 0.5 h |
| R3 | Parsing with syntax validation / parse-error handling | **BROKEN** | `main.py:123-140` | [RUN] garbage input → 200 "SAFE" | Must reject input with no contract / unbalanced braces | **P0** | 0.5 h |
| R4 | Graph representation of contract logic (nodes + relationships) | **PARTIAL** | `graph_builder.py:42-112` | [RUN] ACFG built for every candidate | Linear per-function CFG; no branches, loops or interprocedural edges; relationship list unused in comparison | P1 (document) | 0.5 h docs |
| R5 | Graph pruning of irrelevant elements | **COMPLETE** | `graph_builder.py:390-408` | [RUN] case 5: emits removed, connectivity preserved, scores unchanged | Only events pruned (same scope as paper) | — | 0 |
| R6 | Normalization of coding styles, conditionals, access modifiers | **PARTIAL** | `graph_builder.py:114-311` | [RUN] require/assert/inline if-revert ✅; modifier with if-revert ❌; imported custom modifier ❌; `_checkOwner()` ❌ | Parse `if…revert` in modifier bodies; inline one level of internal calls; tag unknown `only*` modifiers as guards | P1 | 1.5 h |
| R7 | Reference patterns from audited **and** known-vulnerable contracts | **PARTIAL** | `data/audited_db/reference_contracts.json` (9 + 4) | [RUN] 6/13 stored ACFGs ≠ builder output | Regenerate ACFGs from source; correct provenance labels; fix `burn` "guard"; add 4–6 references | **P0** | 1.5 h |
| R8 | Graph-similarity comparison of target vs reference | **PARTIAL** | `similarity_engine.py:58-116` (Hungarian) | [RUN] scores produced and deterministic | **Edges ignored** (node-attribute assignment only); 15 % textual Jaccard | P1 | 1 h |
| R9 | Identify vulnerable/suspicious functions **based on similarity scores** | **PARTIAL** | `similarity_engine.py:143-162`, `main.py:169,197` | [RUN] function level: 3 FP + 2 FN of 24 on the benchmark; 7/12 edge cases fail | Lexical guard flag overrides similarity; fallback to all refs; looser-than-α thresholds | **P0** | 2.5 h |
| R10 | Generate vulnerability (risk) scores | **PARTIAL** | `similarity_engine.py:257-286` | [RUN] scores emitted | Score mostly comes from the function **name** (keyword table), only weakly from similarity | P1 | 0.5 h |
| R11 | Web UI shows indicators, similarity scores, results | **UNVERIFIED** | `frontend/src/components/*.jsx`; fields consumed match the API [STATIC] | Not built/run (no `node_modules`) | Browser smoke test; distinct style for LOW_CONFIDENCE (`ScannerTab.jsx:373`) | P1 | 1 h |
| R12 | Stack: Python 3.10+, FastAPI, React, Solidity parser, graph libs | **PARTIAL** | `backend/requirements.txt`, `frontend/package.json` | [RUN] Py 3.10.0, networkx 3.4.2, scipy 1.15.3, fastapi 0.104.1 | No Solidity parser library (regex). `render.yaml` uses Python 3.11.9 (fine) | P2 (document) | 0.25 h |
| R13 | Windows/Linux; runs on 8–16 GB RAM | **COMPLETE** | pure-Python deps | [RUN] Windows 11; 200-function contract peak ≈ 15 MB Python heap | — | — | 0 |

## 3. Coverage

- **Mandatory Requirement Coverage = 3 / 13 × 100 = 23 %** (strictly COMPLETE: R1, R5, R13).
- **Partial:** 8 (R2, R4, R6, R7, R8, R9, R10, R12). **Broken:** 1 (R3). **Unverified:** 1 (R11). **Missing:** 0.
- **Implementation presence** (code exists in some form): 13 / 13 = 100 %. This is the number reports 01–09 described as "compliance".
- **Verified functional coverage:** 3 / 13 complete; 5 of the 12 Phase-7 behavioural cases pass (corrected from 6).

No arbitrary weighting was used. The gap between "100 % present" and "23 % complete" comes mostly from correctness issues inside features that do exist, not from missing features. That is why the completion path is short (see [OPTIMIZED_COMPLETION_PLAN.md](OPTIMIZED_COMPLETION_PLAN.md)).

## 4. Abstract "future enhancements" (optional, already present)

| Enhancement | Status | Evidence | Caveat |
|---|---|---|---|
| Vulnerability localization | Implemented (function-level + line range) | `similarity_engine.py:329-342` | Line numbers can be wrong for prefix-sharing names |
| Severity classification | Implemented | `similarity_engine.py:257-286` | Based on function-name keywords, not graph evidence |
| Secure-implementation recommendations | Implemented (templated) | `similarity_engine.py:289-326` | Generic template; "Option 1" emits `public` regardless of the original visibility |

---

## 5. P0 update (2026-12-01)

| ID | Before | After P0 | Evidence | Still missing |
|---|---|---|---|---|
| R3 Parse-error handling | BROKEN | **COMPLETE** (structural) | `validate_solidity()`; 4 invalid-input tests → HTTP 422; upload path too | Statement-level syntax errors inside balanced braces (P2) |
| R6 Normalization | PARTIAL | PARTIAL (improved) | Modifiers with `if…revert` now inlined as guard IFNGs (`edge_modifier_if_revert` SAFE) | Internal helper guards (`_checkOwner()`) not inlined; unknown imported `only*` modifiers (P1 T6) |
| R7 Reference DB | PARTIAL | PARTIAL (consistency fixed) | All 13 graphs rebuilt from source and asserted in a test; `provenance_note` added | Only 9 audited templates; paraphrased, not verbatim |
| R8 Graph similarity | PARTIAL | PARTIAL | Unchanged algorithm; parser no longer splits `call{value:}` | Edge-aware, size-aware scoring (P1 T7). Root cause of the remaining FN and of INCONCLUSIVE short functions |
| R9 Similarity-driven detection | PARTIAL | PARTIAL (**now methodologically correct**) | Paper Eq. 1 + aggregation; no keyword overrides; unmatched → INSUFFICIENT_REFERENCE; function-level P 100 % / R 77.8 % with 0 FP on 31 functions | Recall/coverage limited by R7 and R8 |
| R10 Risk score | PARTIAL | PARTIAL | Unassessed functions marked `risk_assessed: false`, severity "Not Assessed" | Score still keyed to function name (P1 T13) |

**Mandatory coverage after P0: 4 / 13 = 31 %** strictly COMPLETE (R1, R3, R5, R13). Partial 8, broken 0, unverified 1 (R11 UI). The remaining partials are about scope and quality (reference coverage, similarity calibration, normalization depth), not wrong methodology.


---

## 6. P1 update (2026-12-01): final status

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| R1 | Solidity input | **COMPLETE** | API tests + browser |
| R2 | Component extraction | PARTIAL | Works on all benchmark files; the regex parser lists some local variables as state variables |
| R3 | Parse-error handling | **COMPLETE** (structural) | 422 tests |
| R4 | Graph representation | **COMPLETE** (simplified ACFG, documented) | Per-function ACFG with nodes and control-flow edges, now used by the similarity (T7) |
| R5 | Pruning | **COMPLETE** | Event-invariance test |
| R6 | Normalization | **COMPLETE** (one level) | require/assert/if-revert IFNG, modifier bodies, helper inlining, imported `onlyX` (tests) |
| R7 | Reference patterns (audited + known-vulnerable) | PARTIAL | 15 safe templates (9 paraphrased + 6 synthetic) + 4 vulnerable patterns; graphs consistent, provenance honest; **none independently audited** |
| R8 | Graph similarity | **COMPLETE** | Hungarian node matching + Dice normalization + control-flow order term; unit tests |
| R9 | Similarity-driven identification of vulnerable functions | **COMPLETE** (with limits) | Paper Eq. 1; held-out: 3/3 vulnerable functions found, 1 FP, 2/11 unassessed |
| R10 | Vulnerability / risk scores | **COMPLETE** | Evidence-based score; unassessed functions marked as such |
| R11 | Web UI with indicators, similarity scores, results | **COMPLETE** | Build + real-browser smoke test |
| R12 | Stack incl. Solidity parser library | PARTIAL | Python 3.10, FastAPI, React, NetworkX/SciPy; a regex parser instead of a parser library |
| R13 | Windows/Linux, 8–16 GB | **COMPLETE** | Windows 11; < 10 MB heap |

**Mandatory coverage: 10 / 13 = 77 % COMPLETE**; 3 PARTIAL (R2, R7, R12); 0 broken, 0 unverified. The three partials are limits of scope and provenance (regex parser, synthetic references), not missing features. They are acceptable for a B.Tech project if disclosed.


---

## 7. Final compliance check against the approved abstract (2026-12-01)

| ID | Abstract requirement | Status | Verification |
|---|---|---|---|
| R1 | Accept Solidity source (paste/upload) | **COMPLETE** | API tests; browser (both serving modes) |
| R2 | Extract functions, modifiers, variables and relationships | **COMPLETE** | Parser tests: locals excluded, nested mappings/arrays/user types, writes vs reads, forward internal calls |
| R3 | Handle invalid input | **COMPLETE** (structural) | 422 tests |
| R4 | Graph representation of structural/functional relationships | **COMPLETE** (simplified ACFG) | Per-function ACFG + contract relationship edges exposed by the API |
| R5 | Pruning | **COMPLETE** | Event-invariance test |
| R6 | Normalization (coding styles, conditionals, access modifiers) | **COMPLETE** (one level) | Modifier/helper/inherited/imported-modifier tests |
| R7 | Reference patterns from audited and known-vulnerable contracts | **COMPLETE** (disclosed caveat) | 9 verbatim references (OpenZeppelin v4.9.3, WETH9) with URL/license/audit status; synthetic and paraphrased entries labelled as such; 4 known-vulnerable patterns (synthetic) |
| R8 | Graph similarity comparison | **COMPLETE** | Hungarian matching, Dice normalization, control-flow order term, guard/scope semantics; unit tests |
| R9 | Identify potentially vulnerable functions from similarity scores | **COMPLETE** (with measured limits) | Paper Eq. 1; held-out recall 5/5, precision 62.5 % over 19 independent functions |
| R10 | Vulnerability scores | **COMPLETE** | Evidence-based score; unassessed functions marked |
| R11 | Web interface showing indicators, similarity scores and results | **COMPLETE** | Real-browser end-to-end |
| R12 | Software stack incl. "Solidity Parser" and graph libraries | **PARTIAL** | NetworkX/SciPy used; parsing is a custom validator + regex extractor, not a grammar-based parser library (≈ 4–6 h + dependency approval to replace) |
| R13 | Windows/Linux, 8–16 GB RAM | **COMPLETE** | Windows 11; < 10 MB heap |

**Mandatory coverage: 12 / 13 = 92 % COMPLETE; 1 PARTIAL (R12).** Verdict: **FUNCTIONALLY COMPLETE — REMAINING LIMITATIONS.**


---

## 8. R12 wording check (2026-12-01)

The abstract lists "Libraries & Frameworks : Solidity Parser, Graph Analysis Libraries" (line 110).

- **Functional parsing is satisfied** by the custom parser. Lines 18 and 61 require extracting functions, modifiers, variables and relationships, and all of these are tested.
- **No third-party Solidity parser library is installed or used**, so R12 remains **PARTIAL**.

Final coverage: **12 / 13 (92 %)**. See [ASTRO_END_TO_END_AUDIT.md §10](ASTRO_END_TO_END_AUDIT.md).
