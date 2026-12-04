# TMHNA AI Recommendation Priorities

This project recommends a commercial-first AI roadmap for Toyota Material Handling North America (TMHNA), and includes a local technician-facing telematics dashboard prototype. Product availability and order risk is the lead business use case; a shared Toyota–Raymond data foundation enables it; technician service support remains a separate customer-service opportunity.

The dashboard and its fault-to-service workflow use synthetic local records only. The product-availability/order-risk assistant remains a recommendation, not an implemented feature: this project does not calculate live order risk or connect to business systems. The app and standalone HTML brief make that distinction explicit.

## Recommendation priorities

1. **Product availability and order-risk assistant — lead use case.** Connect demand, dealer orders, inventory, supplier constraints, and production capacity to flag products at risk of being unavailable and show affected orders. Explain the signals and compare options such as allocation changes, supplier follow-up, or a production-plan adjustment. The assistant recommends; an authorized planner decides whether to change allocations or production plans. Measure order fill rate, on-time delivery, backlog, lost sales due to availability, and forecast accuracy.
2. **Shared Toyota–Raymond data and integration foundation — enabling capability.** Harmonize the core identifiers and interfaces needed across availability, orders, telematics, service, and ERP workflows. Standardize shared data where it helps coordination while preserving brand-specific practices that serve customers. Track identifier mapping, data completeness and freshness, integration reliability, and cross-brand reconciliation effort.
3. **Technician service copilot — separate customer-service benefit stream.** Keep technician support separate from the market-share objective. If Squid AI is already used by technicians, investigate an integration or extension before recommending a new assistant. Evaluate service outcomes independently, such as first-time fix rate, response time, and technician adoption.

Suggested sequence: baseline availability KPIs and map required data; pilot risk visibility and planner-reviewed options for a defined product/order group; expand after validating data quality and outcomes; assess technician-tool integration separately.

## Safety and scope

- Uses only local SQLite mock data. It does not connect to SAP S/4HANA, MyInsights, iWAREHOUSE, dealer systems, Squid AI, or physical equipment.
- Fault codes and service guidance are synthetic demo content, not verified Toyota or Raymond OEM data. Unknown codes are escalated instead of receiving guessed repair advice.
- The prioritized product-availability/order-risk assistant is a recommendation, not a feature delivered by the current runnable prototype. No live availability scoring, order allocation, or production planning is performed.
- The tool server uses parameterized SQL and is the only module that performs application writes. The Streamlit UI reads tables through an allowlisted read-only helper.
- The agent has no direct database access and never creates the mock SAP ID itself. The MCP write tool validates an explicit human-approval flag, approver name, rationale, event-to-equipment relationship, approved fault guidance, and part availability before creating a mock draft ID.
- Unknown fault codes are blocked. An out-of-stock part routes the case to human review without staging a service draft.
- The prototype is not an equipment-control or safety system. Any equipment operating status or physical intervention must follow approved site procedures and be determined by qualified personnel.
- Approver identity is typed for demonstration. Production use would require authenticated identity, role checks, authorization from the system of record, and enterprise audit retention.

## Project files

```text
tmhna_fault_to_service_copilot/
├── agent.py         # Producer-checker technician workflow and MCP client
├── app.py           # Multi-site fault dashboard, service workflow, and approvals
├── html_report.py   # Self-contained recommendation brief and workflow report
├── database.py      # SQLite schema, fictional seed data, persistence/read helpers
├── mcp_server.py    # Governed MCP read tools and human-gated mock write
├── output/          # Generated recommendation and workflow HTML reports
├── tests/           # Workflow safety and integration tests
├── .gitignore       # Keeps the local database and Python environment out of Git
├── requirements.txt
└── README.md
```

The local database `tmhna_mock.db` is generated automatically on first launch and is not required in the ZIP.

## VS Code setup

1. Install Python 3.10 or newer and VS Code.
2. Extract the ZIP file and open the `tmhna_fault_to_service_copilot` folder in VS Code.
3. Open a terminal in VS Code and create a virtual environment.

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
streamlit run app.py
```

### Windows PowerShell

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
streamlit run app.py
```

Streamlit binds to `127.0.0.1` by default and prints a local URL, usually `http://localhost:8501`. The app starts a short-lived MCP stdio server subprocess at startup for database initialization and for each workflow action.

## Technician telematics dashboard

The homepage filters faults across TMHNA / TMH Columbus, Raymond Greene, Raymond Muscatine, Toyota Material Handling Heavy Duty East Chicago, and Konstant Brantford. Summary metrics and severity/report-completeness donut charts respond to the selected site. The fault cards include equipment, detection time, severity, completeness, and status; closed records are visible for context but cannot be opened as active service cases.

Report completeness has three explicit categories: **Complete**, **Needs Review**, and **Missing Information**. Incomplete reports stop before service-request preparation, and the MCP write tool independently enforces this check. A complete report can still be blocked if the fault code is unknown or parts are unavailable.

Select an open fault to continue into the existing producer-checker service workflow. The known Toyota and Raymond demo cases can prepare a proposed service report, but creating a mock SAP-style draft ID still requires named human approval. A stock-out or missing report information routes to review; an unknown synthetic code is escalated without invented repair guidance. Use the sidebar shortcuts for the original happy-path, stock-out, and unknown-code scenarios. The live MCP trace and allowlisted mock table viewer remain available below.

Seeding is additive and idempotent: normal app startup inserts missing synthetic records without replacing existing rows. To intentionally reset the local demo database, stop the app and delete `tmhna_mock.db`; it will be re-created on next launch.

The app creates `output/recommendation_priorities.html`, a standalone, printable executive brief, and offers it for download. After you run a technician-service scenario, it creates or refreshes `output/workflow_report.html` with the current location-filtered telematics dashboard (open-fault metrics, severity and completeness charts, and fault list) alongside the selected service case, proposed payload (when applicable), human decision, and MCP call trace. The report uses synthetic demo data and requires no external services.

The workflow is a local, deterministic producer-checker demonstration; it does not call an LLM or external AI service. This keeps all demo data on the machine while illustrating how a future AI assistant can use governed tools. Inventory is checked at the equipment's site, and the MCP write tool independently enforces the same location-specific availability rule.

## Run the tests

From the project folder, run:

```powershell
python -m unittest discover -s tests -t .
```

Tests use a temporary SQLite database via `TMHNA_DB_PATH`; they do not modify the demo database.

## Architecture boundary

```text
Streamlit UI → Producer-checker agent → MCP tool server → SQLite mock data
                                      ↘ explicit human approval → mock draft only
```

For a production design, replace mock read/write handlers with approved business APIs and events. Do not connect an AI agent directly to SAP database tables. Keep safety-critical, low-latency equipment controls in validated onboard / OT systems; ERP service notifications are business workflows and do not command equipment.

## Demo limitations

This is a classroom proof of concept, not a production application. Demo approver names are self-entered, data is fabricated, and the MCP server has no SAP credentials or network integration. Do not enter real customer, employee, equipment, or company-confidential data.
