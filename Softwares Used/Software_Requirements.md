# Software Requirements: ASTRO Smart Contract Access Control Auditor

These are the versions actually installed and used to run and test the project (final audit: 2026-12-07).
No installers are stored in this folder.

## 1. Languages

| Language | Version used | Where |
|---|---|---|
| Python | 3.10.0 (Render deployment pins 3.11.9) | Backend: parser, graph builder, similarity engine, API |
| JavaScript (JSX) | ES2020+ | Frontend (React) |
| Solidity | 0.4.x–0.8.x source files (analysed only, never compiled or deployed) | Input contracts, samples, test contracts |

## 2. Backend (Python)

From `Codes/backend/requirements.txt` (versions installed during the audit in brackets):

| Package | Required | Installed | Purpose |
|---|---|---|---|
| fastapi | >=0.100.0 | 0.162.5 | REST API |
| uvicorn | >=0.23.0 | 0.54.0 | ASGI server |
| pydantic | >=2.0.0 | 2.14.4 | Request validation |
| python-multipart | >=0.0.6 | 0.0.32 | `.sol` file upload |
| networkx | >=3.0 | 3.4.2 | Graph (ACFG) construction and reachability |
| scipy | >=1.10.0 | 1.15.3 | Hungarian algorithm (`linear_sum_assignment`) |
| numpy | >=1.24.0 | 1.26.4 | Cost and similarity matrices |
| **solidity-parser** | ==0.1.1 | 0.1.1 | **Solidity parser library**: its ANTLR4 Solidity grammar checks the syntax of every submitted contract (`extractor.grammar_check`) |
| antlr4-python3-runtime | ==4.9.3 | 4.9.3 | Runtime for the grammar. It must stay at 4.9.x, because solidity-parser 0.1.1 was generated with ANTLR 4.9 |

How the parser library is used: every input is fully parsed by the solidity-parser grammar. A syntax error gives HTTP 422 with line and column.
The function model (functions, modifiers, statements) is still built by the project's own extractor (`Codes/backend/extractor.py`). The library's own AST builder fails on valid code such as `addr.call{value: x}("")`, so it is not used for that.
Known limitation: the grammar predates Solidity 0.8.19+ features such as user-defined operators (`using {f as +} for T global`), transient storage and custom storage layout. Such sources get the structural checks only, and the response reports `syntax_validation.status = "unsupported_syntax"`.
No `solc`, Slither or other compiler is needed.

Test and tooling packages, which are **not** in `requirements.txt` (install by hand):

| Package | Installed | Purpose |
|---|---|---|
| pytest | 8.4.2 | `Codes/tests/` (62 tests) |
| httpx | 0.29.0 | Needed by FastAPI's `TestClient` |
| playwright | 1.65.3 | Only to regenerate screenshots and diagram PNGs. It uses the installed Microsoft Edge (`channel="msedge"`), so no browser download is needed |

## 3. Frontend (Node.js)

| Tool / package | Version |
|---|---|
| Node.js | 24.17.0 (any Node 18+ should work) |
| npm | 11.13.0 |
| react / react-dom | 18.3.1 |
| axios | 1.21.1 |
| lucide-react | 0.460.0 |
| vite | 6.4.6 |
| @vitejs/plugin-react | ^4.3.4 |
| tailwindcss | 3.4.19 |
| postcss / autoprefixer | 8.5.34 / 10.7.1 |

## 4. Tools

| Tool | Purpose |
|---|---|
| Visual Studio Code | IDE (as listed in the approved abstract) |
| Git 2.54 | Version control |
| Any modern browser (Chrome, Edge, Firefox) | Web interface |
| Windows 10/11 or Linux, 64-bit | Operating system |

## 5. Installation

Run from the project root (`atro-scac/`):

```bash
# Backend
pip install -r Codes/backend/requirements.txt
pip install pytest httpx          # only for running tests

# Frontend
npm --prefix Codes/frontend install
npm --prefix Codes/frontend run build   # creates Codes/frontend/dist (served by the backend)
```

## 6. Running the project

**Option A: single server (recommended for demo and viva)**

```bash
python Codes/backend/main.py      # http://localhost:8000  (API + built web UI)
```

If port 8000 is busy, use any other port: `PORT=8765 python Codes/backend/main.py` (PowerShell: `$env:PORT=8765; python Codes/backend/main.py`), then open `http://localhost:8765`.
The UI calls the API on the same origin, so any port works. This was fixed in the final round: before, the UI always called `:8000`.

**Option B: development mode (hot reload)**

```bash
python Codes/backend/main.py                 # terminal 1: API on :8000
npm --prefix Codes/frontend run dev          # terminal 2: UI on :5173 (calls the API on :8000)
```

## 7. Tests and benchmarks

```bash
python -m pytest Codes/tests -q                                                             # 62 unit/regression tests
python Codes/test_e2e.py                                                                    # live server on :8000
ASTRO_BASE_URL=http://127.0.0.1:8765 python Codes/test_e2e.py                              # live server on another port
python Codes/docs/run_audit_experiments.py                                                  # development benchmark
python Codes/docs/run_audit_experiments.py --labels test_contracts/labels_heldout2.json    # held-out set #2
python Codes/docs/build_smartbugs_labels.py                                                 # rebuild SmartBugs labels + overlap check
python Codes/docs/run_smartbugs_eval.py --out results.json                                  # independent SmartBugs evaluation (checks the freeze)
python "UML Diagrams and Architecture/make_diagrams.py"                                     # regenerate the 5 diagrams
```
