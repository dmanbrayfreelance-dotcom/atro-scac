# Audit Report 01: Comprehensive Project Inventory & Architectural Mapping

**Project Title:** ASTRO: Detecting Access Control Vulnerabilities in Smart Contracts via Graph Similarity Comparison  
**Audit Date:** November 29, 2026  
**Auditor Role:** Senior Software Architect, IEEE Research Reviewer, ML/DL Research Auditor & QA Specialist  
**Target Repository:** `astro-smart-contract-auditor/`  
**Reference Documents:**
1. Approved Project Abstract: `docs/approved_abstract.pdf` (Extracted: `docs/approved_abstract.txt`, 4 pages, 5,772 characters)
2. IEEE Base Research Paper: `docs/ieee_base_paper.pdf` (Extracted: `docs/ieee_base_paper.txt`, 17 pages, 84,085 characters, *IEEE Transactions on Software Engineering*, Vol. 51, No. 12, December 2025, pp. 3267–3283)

---

## 1. Executive Summary of Discovery

A recursive inspection of the project workspace (`c:\Users\Welcome\Desktop\Final Projects\Govardhan\Code Files`) was conducted to catalog all research documents, source code directories, datasets, configurations, test suites, and operational scripts.

The project constitutes a full-stack, research-grade static analysis framework implementing graph similarity comparison to identify access control vulnerabilities in EVM-compatible Solidity smart contracts. The codebase is organized into a modular FastAPI backend, a React/Vite web frontend dashboard, an audited reference database of safe templates and known vulnerable exploit patterns, a corpus of benchmark Solidity contracts, and automated end-to-end integration test suites.

---

## 2. Discovered Artifacts & File Inventory

### 2.1 Research & Specification Documents
| Document Identifier | File Path | Format / Size | Status / Notes |
|---|---|---|---|
| **Approved Project Abstract** | `docs/approved_abstract.pdf` | PDF (125.5 KB) | Fully parsed. Specifies goals, proposed architecture, algorithms, tech stack, and future enhancements. |
| **IEEE Base Paper** | `docs/ieee_base_paper.pdf` | PDF (1.62 MB) | Fully parsed. Published in *IEEE Transactions on Software Engineering (TSE)*, Dec 2025 by Wei Li et al. |
| **Abstract Plaintext Extraction** | `docs/approved_abstract.txt` | UTF-8 Text (5.8 KB) | Generated for line-by-line semantic requirement auditing. |
| **Base Paper Plaintext Extraction**| `docs/ieee_base_paper.txt` | UTF-8 Text (84.1 KB) | Generated for mathematical, algorithmic, and empirical comparative analysis. |

### 2.2 Backend Source Code (`backend/`)
| File Name | Lines | Size | Purpose & Core Logic |
|---|---|---|---|
| [backend/main.py](file:///c:/Users/Welcome/Desktop/Final%20Projects/Govardhan/Code%20Files/astro-smart-contract-auditor/backend/main.py) | 357 | 14.6 KB | FastAPI REST API orchestrator, CORS handler, static asset provider, SPA fallback (`/{full_path:path}`), and analysis coordinator. |
| [backend/extractor.py](file:///c:/Users/Welcome/Desktop/Final%20Projects/Govardhan/Code%20Files/astro-smart-contract-auditor/backend/extractor.py) | 604 | 23.4 KB | Resilient Solidity AST parser, extracting state variables, modifiers, functions, and relational edges (`APPLIES_MODIFIER`, `MODIFIES_STATE`, `EXTERNAL_CALL`, `CALLS_INTERNAL`). |
| [backend/graph_builder.py](file:///c:/Users/Welcome/Desktop/Final%20Projects/Govardhan/Code%20Files/astro-smart-contract-auditor/backend/graph_builder.py) | 510 | 18.7 KB | ICFG/ACFG construction, modifier inlining, If-Form Node Group (IFNG) normalization (`IF -> REVERT / ENDIF`), pruning engine, and BFS block ID reordering. |
| [backend/similarity_engine.py](file:///c:/Users/Welcome/Desktop/Final%20Projects/Govardhan/Code%20Files/astro-smart-contract-auditor/backend/similarity_engine.py) | 342 | 13.8 KB | Bipartite graph cost matrix generation, Hungarian algorithm matching (`scipy.optimize.linear_sum_assignment`), two-step comparison (`sim_orig` vs `sim_patch`), voting aggregation, risk scoring, vulnerability localization, and remediation generation. |
| [backend/storage.py](file:///c:/Users/Welcome/Desktop/Final%20Projects/Govardhan/Code%20Files/astro-smart-contract-auditor/backend/storage.py) | 158 | 6.2 KB | JSON persistence layer managing reference database entries and audit scan histories. |
| [backend/requirements.txt](file:///c:/Users/Welcome/Desktop/Final%20Projects/Govardhan/Code%20Files/astro-smart-contract-auditor/backend/requirements.txt) | 7 | 115 B | Backend dependencies: `fastapi`, `uvicorn`, `networkx`, `scipy`, `numpy`, `slither-analyzer`, `pydantic`. |

### 2.3 Frontend Source Code (`frontend/`)
| File Name | Purpose & Components |
|---|---|
| [frontend/src/App.jsx](file:///c:/Users/Welcome/Desktop/Final%20Projects/Govardhan/Code%20Files/astro-smart-contract-auditor/frontend/src/App.jsx) | Top-level application shell managing tab navigation, global state, scanning events, and sample loading. |
| [frontend/src/api.js](file:///c:/Users/Welcome/Desktop/Final%20Projects/Govardhan/Code%20Files/astro-smart-contract-auditor/frontend/src/api.js) | Axios API client with dynamic host resolution (Vercel, Render, local development). |
| [frontend/src/components/ScannerTab.jsx](file:///c:/Users/Welcome/Desktop/Final%20Projects/Govardhan/Code%20Files/astro-smart-contract-auditor/frontend/src/components/ScannerTab.jsx) | Code scanner workspace, contract relationship inspector, dual reference comparison badges, transformation accordion, localization pill, and actionable remediation patch preview. |
| [frontend/src/components/SamplesTab.jsx](file:///c:/Users/Welcome/Desktop/Final%20Projects/Govardhan/Code%20Files/astro-smart-contract-auditor/frontend/src/components/SamplesTab.jsx) | One-click benchmark launcher for vulnerable and secure reference contracts. |
| [frontend/src/components/AuditDbTab.jsx](file:///c:/Users/Welcome/Desktop/Final%20Projects/Govardhan/Code%20Files/astro-smart-contract-auditor/frontend/src/components/AuditDbTab.jsx) | Filterable database browser (`All`, `Audited Safe Templates`, `Known Vulnerable Patterns`) with registration modal for new entries. |
| [frontend/src/components/HistoryTab.jsx](file:///c:/Users/Welcome/Desktop/Final%20Projects/Govardhan/Code%20Files/astro-smart-contract-auditor/frontend/src/components/HistoryTab.jsx) | Historic audit inspection displaying risk levels, timestamps, vulnerability counts, and detailed modal views. |
| [frontend/src/components/GraphInspector.jsx](file:///c:/Users/Welcome/Desktop/Final%20Projects/Govardhan/Code%20Files/astro-smart-contract-auditor/frontend/src/components/GraphInspector.jsx) | Comparative ACFG graph visualizer supporting 4 viewing modes: Audited Safe Reference, Candidate with Guard Patch, Known Exploit Pattern, and Hungarian Bipartite Cost Matrix. |
| [frontend/src/components/Navbar.jsx](file:///c:/Users/Welcome/Desktop/Final%20Projects/Govardhan/Code%20Files/astro-smart-contract-auditor/frontend/src/components/Navbar.jsx) | Navigation bar displaying active connection health, branding, and tab controls. |
| [frontend/package.json](file:///c:/Users/Welcome/Desktop/Final%20Projects/Govardhan/Code%20Files/astro-smart-contract-auditor/frontend/package.json) | React 18, Vite 6, Tailwind CSS 3, Lucide React, Axios. |

### 2.4 Datasets & Benchmark Contracts (`data/` & Workspace Root)
| File Name | Category | Security Posture | Description |
|---|---|---|---|
| `data/audited_db/reference_contracts.json` | Reference Database | 9 Safe / 4 Vuln | Corpus of 13 precomputed ACFG entries across critical EVM operations (`transferOwnership`, `withdraw`, `mint`, `burn`, `pause`, `setFee`, `transferAnyERC20Token`, `setRole`, `KnownVuln_HighYieldROI`, `KnownVuln_TreasuryDrain`, `KnownVuln_TokenRescueDrain`, `KnownVuln_InfiniteMinter`). |
| `data/samples/vuln_roi_transfer_ownership.sol` | Benchmark Sample | Vulnerable (Critical) | Motivating example from base paper (Ragnarok Online Invasion attack incident) where `transferOwnership` omits `onlyOwner`. |
| `data/samples/vuln_transfer_any_erc20.sol` | Benchmark Sample | Vulnerable (Critical) | Arbitrary token rescuer allowing attackers to drain third-party ERC20 balances. |
| `data/samples/vuln_unprotected_withdraw.sol` | Benchmark Sample | Vulnerable (Critical) | Treasury contract exposing public native fund withdrawal without caller validation. |
| `data/samples/safe_ownable_vault.sol` | Benchmark Sample | Safe (Audited) | Protected vault using OpenZeppelin `onlyOwner` pattern and zero-address checks. |
| `data/samples/safe_access_control_token.sol` | Benchmark Sample | Safe (Audited) | Role-Based Access Control (RBAC) token using `onlyRole(DEFAULT_ADMIN_ROLE)`. |
| `missing_msg_sender_check.sol` | Additional Test | Vulnerable | Owner update function validating non-zero target address but omitting `msg.sender == owner`. |
| `mixed_escrow_contract.sol` | Additional Test | Vulnerable | Dual-function escrow with guarded `releaseToSeller` but unprotected `refundToBuyer`. |
| `protected_inline_if_revert.sol` | Additional Test | Safe | Non-modifier pattern implementing `if (msg.sender != owner) revert Unauthorized()`. |
| `protected_modifier_vault.sol` | Additional Test | Safe | Multi-modifier vault enforcing `onlyAdmin` and `whenNotPaused`. |
| `unprotected_mint_and_fee.sol` | Additional Test | Vulnerable | Multi-function token exposing both arbitrary `mint()` and `setFeeRate()`. |
| `unprotected_treasury_drain.sol` | Additional Test | Vulnerable | Flash-drainable pool contract missing withdrawal authorization. |
| `data/history.json` | Audit Records | Historical Logs | Persisted execution records of past analyses. |

### 2.5 Test & Deployment Configurations
| File Name | Purpose |
|---|---|
| [test_e2e.py](file:///c:/Users/Welcome/Desktop/Final%20Projects/Govardhan/Code%20Files/astro-smart-contract-auditor/test_e2e.py) | End-to-end integration script testing health, samples, audit-db, contract analysis, history, and SPA routing. |
| `render.yaml` | Infrastructure-as-code for Render web service deployment. |
| `vercel.json` | Routing and build configuration for Vercel edge deployment. |

---

## 3. Technology Stack & Architectural Overview

```
                                  +------------------------------------+
                                  |         REACT / VITE SPA           |
                                  |  (Scanner, Samples, DB, Inspector) |
                                  +-----------------+------------------+
                                                    | HTTP REST / JSON
                                                    v
                                  +------------------------------------+
                                  |         FASTAPI BACKEND            |
                                  |      (main.py / storage.py)        |
                                  +--------+------------------+--------+
                                           |                  |
                       +-------------------+                  +-------------------+
                       v                                                          v
        +------------------------------+                          +------------------------------+
        |   SolidityExtractor (AST)    |                          |    Audited Reference DB      |
        |  - State Variables           |                          |  - 9 Safe Templates          |
        |  - Functions & Modifiers     |                          |  - 4 Known Exploit Patterns  |
        |  - Relationship Graph Edges  |                          |  - Precomputed ACFGs         |
        +--------------+---------------+                          +--------------+---------------+
                       |                                                         |
                       v                                                         |
        +------------------------------+                                         |
        |      ACFGBuilder Pipeline    |                                         |
        |  - Modifier/Call Inlining    |                                         |
        |  - IFNG Normalization        |                                         |
        |  - Pruning (emit/noise)      |                                         |
        |  - BFS Block ID Ordering     |                                         |
        +--------------+---------------+                                         |
                       |                                                         |
                       v                                                         |
        +------------------------------------------------------------------------+
        |                  ASTROSimilarityEngine                                 |
        |  - Bipartite Cost Matrix Construction                                  |
        |  - Step 1: sim_orig (Hungarian linear_sum_assignment)                 |
        |  - Step 2: candidate_guards insertion (Anchor Point Inference)        |
        |  - Step 3/4: sim_patch on TFunc'                                       |
        |  - Step 5: Voting (+1 / -1 / 0) with threshold alpha = 0.80           |
        |  - Step 6: Vote Aggregation (Drop lowest on even count)                |
        |  - Risk Score (0-100), Severity (Critical/High/Med/Low), Localization  |
        |  - Actionable Remediation Code Generation                              |
        +------------------------------------------------------------------------+
```

---

## 4. Initial Audit Verification & Inventory Status

- **Discovered Source Files:** 16 (Python, JSX, JS, CSS, JSON, Sol)
- **Discovered Documentation Files:** 4 (Abstract PDF/TXT, Base Paper PDF/TXT)
- **Discovered Benchmark Solidity Files:** 11 contracts (5 core samples + 6 supplementary test files)
- **Total Lines of Source Code:** ~2,100 lines (Backend) + ~2,400 lines (Frontend)
- **Execution Capability:** Python 3.14 on Windows 10/11 x64, Node.js v20+ / Vite 6.
- **Inventory Status:** VERIFIED COMPLETE. No undocumented external dependencies detected.
