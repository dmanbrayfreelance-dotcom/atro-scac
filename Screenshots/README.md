# Screenshots

These are real screenshots of the running application. The backend served the built React UI on `http://127.0.0.1:8765`, and Playwright drove the Microsoft Edge already installed on the machine (headless, 1440×900) on 2026-12-07.
Every screen shows real API output. Nothing was edited or mocked.

| # | File | What it shows |
|---|---|---|
| 1 | `01_home_code_scanner.png` | Home page / Code Scanner tab with the 5-step pipeline (AST, inlining, ACFG/IFNG, Hungarian matching, voting) |
| 2 | `02_solidity_contract_input.png` | Solidity input: the vulnerable sample `vuln_roi_transfer_ownership.sol` loaded in the editor (paste, upload `.sol` or Quick Sample) |
| 3 | `03_vulnerable_contract_results.png` | Contract structure model (state variables, relationships) and the executive verdict: VULNERABLE, risk 85/100, Critical |
| 4 | `04_similarity_and_vulnerability_scores.png` | Per-function Sim_orig / Sim_patch / ΔSim against the matched reference, the reference class and the known-vulnerable pattern similarity (supplementary only) |
| 5 | `05_localization_severity_recommendations.png` | Vulnerability localization (function and lines), severity badge, actionable recommendations and the suggested patch |
| 6 | `06_unmatched_function_not_assessed.png` | A function without a matching reference: shown as "No audited reference (not assessed)", not as safe |
| 7 | `07_graph_inspector_target_vs_reference.png` | Graph Inspector: the target ACFG next to the matched reference's own ACFG (6 vs 9 nodes), with its reference class |
| 8 | `08_graph_inspector_patch_test.png` | Graph Inspector: patched target G_T^patched (reference guard IFNG inserted) next to the reference, Sim_patch 96.2 % |
| 9 | `09_graph_inspector_hungarian_mapping.png` | Graph Inspector: Hungarian node assignment, switchable between Target↔Reference (Sim_orig) and Patched↔Reference (Sim_patch) |
| 10 | `10_secure_contract_results.png` | Secure contract `safe_ownable_vault.sol`: 4/4 functions protected, risk 0/100 |
| 11 | `11_tx_origin_weak_guard_detected.png` | A `require(tx.origin == owner)` check is reported as a weak guard (SWC-115) and the function as VULNERABLE |
| 12 | `12_sample_contracts.png` | Sample Contracts tab (5 bundled samples, instant audit) |
| 13 | `13_audited_reference_database.png` | Reference database tab with provenance class per entry |
| 14 | `14_scan_history.png` | Audit History tab (scans recorded during this screenshot session) |

**Invalid input:** the UI reports rejected input in a native browser `alert()` dialog, and a headless screenshot cannot capture native dialogs. So there is no screenshot of it.
The dialog text was recorded from the same live session instead, for a contract with balanced brackets and a missing semicolon:

```
Analysis failed: Invalid Solidity input: Syntax error on line 7, column 5: no viable alternative at input 'x}'
```

The Scan History shown in screenshot 14 was reset afterwards, so `Codes/data/history.json` is unchanged in the repository.
