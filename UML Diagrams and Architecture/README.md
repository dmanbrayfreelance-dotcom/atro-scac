# UML Diagrams and Architecture

There are five diagrams, each as SVG (vector, scalable) and PNG (2× resolution).
`make_diagrams.py` generates them from the code's actual structure. To regenerate: `python "UML Diagrams and Architecture/make_diagrams.py"` (needs Playwright and an installed Microsoft Edge).

| # | Diagram | Files | Matches the code in |
|---|---|---|---|
| 1 | System architecture | `01_system_architecture.svg/.png` | `Codes/frontend/src/components/*`, `Codes/backend/main.py` endpoints, `extractor.py`, `graph_builder.py`, `similarity_engine.py`, `storage.py`, `render.yaml`, `vercel.json` |
| 2 | Use case | `02_use_case_diagram.svg/.png` | UI tabs; `POST /api/audit-db` is limited to the local machine or an admin token (`_authorize_reference_write`) |
| 3 | Activity | `03_activity_diagram.svg/.png` | `analyze_contract` in `main.py`: validation → extraction → matching → ACFG → Eq. 1 votes → aggregation → report → history |
| 4 | Sequence | `04_sequence_diagram.svg/.png` | Call order inside `POST /api/analyze` |
| 5 | Data flow (Level 1) | `05_data_flow_diagram.svg/.png` | Processes 1.0–6.0, plus three data stores: `reference_contracts.json`, `history.json`, `samples/*.sol` |

The diagrams show only what is implemented. There is no database server, no blockchain connection, no compiler (solc/Slither) and no machine-learning model, because the project does not use any of these.
