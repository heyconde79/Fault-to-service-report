"""Technician telematics dashboard and service workflow for the TMHNA demo."""

from __future__ import annotations

import streamlit as st

import agent
import database
from database import FAULT_LOCATIONS
from html_report import (
    OUTPUT_DIR,
    write_html_report,
    write_recommendation_brief,
)


st.set_page_config(page_title="Telematics Faults & Service", page_icon="🛠️", layout="wide")


@st.cache_resource
def prepare_demo_database() -> bool:
    # Startup/seeding runs inside the MCP server process, never from UI SQL.
    agent.ensure_database_initialized()
    return True


prepare_demo_database()
recommendation_path = write_recommendation_brief()

SCENARIOS = {
    "Happy path — Toyota, part in stock": "EVT-TMH-1001",
    "Parts stock-out — Raymond": "EVT-RAY-2001",
    "Unknown fault — blocked": "EVT-TMH-1002",
}
TABLES = [
    "equipment",
    "telematics_fault_events",
    "fault_report_details",
    "service_history",
    "parts_inventory",
    "approved_fault_guidance",
    "draft_sap_notifications",
    "audit_log",
]


def reset_workflow() -> None:
    for key in ("workflow", "approval_result", "rejection_result", "event_id"):
        st.session_state.pop(key, None)


def run_demo(event_id: str) -> None:
    reset_workflow()
    st.session_state["event_id"] = event_id
    with st.spinner("Calling governed MCP read tools and checking the proposed workflow..."):
        st.session_state["workflow"] = agent.run_scenario(event_id)


def _render_donut(
    title: str,
    counts: dict[str, int],
    categories: list[str],
    colors: list[str],
) -> None:
    st.subheader(title)
    if not sum(counts.values()):
        st.info("No open faults in this category for the selected location.")
        return
    chart_data = [
        {"category": category, "count": counts.get(category, 0)}
        for category in categories
        if counts.get(category, 0) > 0
    ]
    st.vega_lite_chart(
        spec={
            "data": {"values": chart_data},
            "mark": {"type": "arc", "innerRadius": 58, "outerRadius": 96},
            "encoding": {
                "theta": {"field": "count", "type": "quantitative"},
                "color": {
                    "field": "category",
                    "type": "nominal",
                    "scale": {"domain": categories, "range": colors},
                    "legend": {"orient": "bottom", "title": None},
                },
                "tooltip": [
                    {"field": "category", "type": "nominal", "title": "Category"},
                    {"field": "count", "type": "quantitative", "title": "Faults"},
                ],
            },
            "view": {"stroke": None},
        },
        use_container_width=True,
    )


st.markdown(
    """
    <style>
    [data-testid="stAppViewContainer"] { background: #f3f4f5; }
    [data-testid="stSidebar"] { background: #e7e8e9; }
    [data-testid="stMetric"] {
        background: #ffffff; border: 1px solid #d3d5d7; border-radius: 10px;
        padding: 12px 14px;
    }
    .stButton > button[kind="primary"] {
        background: #c8102e; border-color: #c8102e; color: #ffffff;
    }
    .stButton > button[kind="primary"]:hover {
        background: #a50d25; border-color: #a50d25; color: #ffffff;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("Telematics Faults & Service")
st.caption("Technician launchpad · Synthetic demonstration records · Toyota and Raymond equipment")
st.warning(
    "All records and fault codes on this dashboard are synthetic demo data, not verified OEM codes or guidance. "
    "Unknown codes are escalated without guessed repair steps. This app does not connect to business systems, "
    "control equipment, or declare equipment safe; follow approved site procedures and use qualified personnel.",
    icon="⚠️",
)

location_options = ["All locations", *FAULT_LOCATIONS]
selected_location = st.selectbox("Filter by site", location_options)
site_filter = None if selected_location == "All locations" else selected_location
with st.spinner("Loading the latest synthetic fault records through the MCP server..."):
    dashboard = agent.get_fault_dashboard(site_filter)

if not dashboard.get("ok"):
    st.error(dashboard.get("error", "Could not load the fault dashboard."))
    faults: list[dict] = []
else:
    faults = dashboard.get("faults", [])

open_faults = [fault for fault in faults if fault.get("status") == "OPEN"]
high_faults = [
    fault for fault in open_faults if fault.get("severity", "").casefold() == "high"
]
review_faults = [
    fault
    for fault in open_faults
    if fault.get("completeness_status") in ("Needs Review", "Missing Information")
]

open_metric, high_metric, review_metric = st.columns(3)
open_metric.metric("Open faults", len(open_faults))
high_metric.metric("High-severity open faults", len(high_faults))
review_metric.metric("Reports needing review", len(review_faults))

faults_col, charts_col = st.columns([1.8, 1], gap="large")
with faults_col:
    st.subheader("Current mock telematics faults")
    if faults:
        severity_labels = {
            "High": "🔴 High",
            "Medium": "🟠 Medium",
            "Low": "⚪ Low",
        }
        completeness_labels = {
            "Complete": "✓ Complete",
            "Needs Review": "🟠 Needs Review",
            "Missing Information": "⚠ Missing Information",
        }
        status_labels = {"OPEN": "Open", "CLOSED": "Closed"}
        for fault in faults:
            with st.container(border=True):
                st.markdown(
                    f"**{fault.get('fault_code') or 'Unknown code'}** · "
                    f"{fault.get('description') or 'Description unavailable'}"
                )
                equipment_label = (
                    f"{fault.get('brand') or '—'} {fault.get('model') or '—'} · "
                    f"Asset {fault.get('equipment_id') or '—'}"
                )
                detected = (fault.get("event_time") or "Time unavailable").replace(
                    "T", " "
                ).replace("Z", " UTC")
                st.caption(
                    f"{equipment_label} · {fault.get('site_name') or 'Site unavailable'} · "
                    f"Detected {detected}"
                )
                st.markdown(
                    f"{severity_labels.get(fault.get('severity'), '⚪ Unknown severity')} "
                    f"  ·  {completeness_labels.get(fault.get('completeness_status'), '⚠ Missing Information')} "
                    f"  ·  **{status_labels.get(fault.get('status'), 'Unknown status')}**"
                )
                if fault.get("missing_fields"):
                    st.caption(f"Report fields to check: {fault['missing_fields']}")
        st.caption(
            "Completeness: Complete = required mock fields present; Needs Review = technician validation requested; "
            "Missing Information = listed report fields are absent. Closed records remain visible for context."
        )
    else:
        st.info("No mock faults found for this location.")

    selectable_faults = [fault for fault in open_faults]
    if selectable_faults:
        fault_by_id = {fault["event_id"]: fault for fault in selectable_faults}
        selected_event = st.selectbox(
            "Select an open fault to review",
            list(fault_by_id),
            format_func=lambda event_id: (
                f"{event_id} · {fault_by_id[event_id]['fault_code']} · "
                f"{fault_by_id[event_id]['equipment_id']} · {fault_by_id[event_id]['site_name']}"
            ),
        )
        if st.button("Open fault and continue to service review", type="primary"):
            run_demo(selected_event)
    else:
        st.info("There are no open faults to send to the service workflow at this location.")

with charts_col:
    _render_donut(
        "Open faults by severity",
        {
            severity: sum(
                fault.get("severity") == severity for fault in open_faults
            )
            for severity in ("High", "Medium", "Low")
        },
        ["High", "Medium", "Low"],
        ["#c8102e", "#ef6c00", "#73777a"],
    )
    _render_donut(
        "Open report completeness",
        {
            category: sum(
                fault.get("completeness_status") == category for fault in open_faults
            )
            for category in ("Complete", "Needs Review", "Missing Information")
        },
        ["Complete", "Needs Review", "Missing Information"],
        ["#73777a", "#ef6c00", "#c8102e"],
    )

with st.sidebar:
    st.header("Technician launchpad")
    st.caption("Quickly open a familiar demo workflow.")
    for label in SCENARIOS:
        if st.button(label, use_container_width=True, key=f"scenario_{label}"):
            run_demo(SCENARIOS[label])
    st.divider()
    st.download_button(
        "Download recommendation priorities",
        data=recommendation_path.read_text(encoding="utf-8"),
        file_name=recommendation_path.name,
        mime="text/html",
    )
    st.caption(f"Executive brief: `{recommendation_path.relative_to(OUTPUT_DIR.parent)}`")
    st.divider()
    st.caption("To reset data, stop the app and delete `tmhna_mock.db`; it is re-created on the next launch.")

workflow = st.session_state.get("workflow")
if not workflow:
    st.info("Select an open fault above to inspect its service context, tool calls, deterministic checks, and approval step.")
else:
    st.divider()
    st.header("Selected fault · Service review")
    status = workflow.get("status")
    if status == "ready_for_approval":
        st.success(workflow["message"])
    elif status == "manual_review":
        st.warning(workflow["message"])
    elif status == "rejected":
        st.info("A human reviewer rejected or closed this proposal. No mock SAP draft was created.")
    else:
        st.error(workflow.get("message", "Workflow blocked."))

    summary_col, equipment_col, inventory_col = st.columns(3)
    fault = workflow.get("fault") or {}
    equipment = workflow.get("equipment") or {}
    inventory = workflow.get("inventory") or {}
    summary_col.metric("Fault event", fault.get("event_id", "—"))
    equipment_col.metric("Brand / equipment", f"{equipment.get('brand', '—')} / {equipment.get('equipment_id', '—')}")
    inventory_value = "Not checked"
    if inventory:
        inventory_value = f"{inventory.get('available_quantity', 0)} available"
    inventory_col.metric("Recommended part", inventory_value)

    with st.expander("Workflow context", expanded=True):
        left, right = st.columns(2)
        with left:
            st.subheader("Fault and equipment")
            st.json({"fault": fault, "equipment": equipment})
        with right:
            st.subheader("Guidance, history, inventory")
            st.caption("Any guidance shown is synthetic demo guidance, not verified OEM material.")
            st.json({
                "guidance": workflow.get("guidance"),
                "service_history": workflow.get("service_history", []),
                "inventory": inventory,
            })

    draft_payload = workflow.get("draft_payload")
    if draft_payload:
        st.subheader("Proposed SAP service notification payload")
        st.json(draft_payload)
        st.caption("This is a draft payload only. The notification ID is generated only after the named approver confirms below.")
        approver = st.text_input("Human approver name", key="approver_name", placeholder="Example: Jordan Lee")
        reason = st.text_input("Approval rationale", key="approval_reason", placeholder="Reviewed evidence and authorized a mock service draft")
        confirmed = st.checkbox("I reviewed the evidence and approve creation of this mock draft", key="approval_confirmed")
        approve_col, reject_col = st.columns(2)
        with approve_col:
            if st.button("Approve & create mock draft", type="primary", disabled=not (approver.strip() and reason.strip() and confirmed)):
                with st.spinner("Submitting approved request through MCP write tool..."):
                    st.session_state["approval_result"] = agent.approve_draft(draft_payload, approver, reason)
        with reject_col:
            rejecter = st.text_input("Reviewer name", key="rejecter_name", placeholder="Name for audit record")
            reject_reason = st.text_input("Rejection reason", key="reject_reason", placeholder="Reason for rejecting the proposed action")
            if st.button("Reject proposal", disabled=not (rejecter.strip() and reject_reason.strip())):
                st.session_state["rejection_result"] = agent.reject_draft(
                    workflow["fault"]["event_id"], rejecter, reject_reason
                )
                if st.session_state["rejection_result"]["result"].get("ok"):
                    st.session_state["workflow"]["status"] = "rejected"
                    st.session_state["workflow"]["draft_payload"] = None
                    st.rerun()
    elif workflow.get("status") in ("manual_review", "blocked"):
        st.subheader("Human review required")
        st.write("The automated path stopped. No SAP-style draft can be created from this result.")
        reviewer = st.text_input("Reviewer name", key="blocked_reviewer")
        reason = st.text_input("Review / dismissal reason", key="blocked_reason")
        if st.button("Record review and close", disabled=not (reviewer.strip() and reason.strip())):
            st.session_state["rejection_result"] = agent.reject_draft(
                fault.get("event_id", st.session_state.get("event_id", "unknown")),
                reviewer,
                reason,
                close_event=True,
            )
            if st.session_state["rejection_result"]["result"].get("ok"):
                st.session_state["workflow"]["status"] = "rejected"
                st.rerun()

    if st.session_state.get("approval_result"):
        result = st.session_state["approval_result"]["result"]
        if result.get("ok"):
            st.success(f"Mock draft created: {result['mock_sap_draft']['notification_id']}")
        else:
            st.error(result.get("error", "The mock draft could not be created."))
    if st.session_state.get("rejection_result"):
        rejection = st.session_state["rejection_result"]["result"]
        if rejection.get("ok"):
            st.info(rejection.get("message", "Human decision recorded. No mock SAP draft was created."))
        else:
            st.error(rejection.get("error", "The human decision could not be recorded."))

st.divider()
trace_col, data_col = st.columns([1, 1])
with trace_col:
    st.header("Live MCP tool-call trace")
    trace = dashboard.get("trace", []) + (workflow or {}).get("trace", [])
    approval = st.session_state.get("approval_result") or st.session_state.get("rejection_result")
    if approval:
        trace = trace + approval.get("trace", [])
    if not trace:
        st.caption("No MCP calls yet.")
    for index, call in enumerate(trace, start=1):
        with st.expander(f"{index}. {call['tool']}", expanded=False):
            st.markdown("**Arguments**")
            st.json(call["arguments"])
            st.markdown("**Result**")
            st.json(call["result"])

with data_col:
    st.header("Mock SQLite table viewer")
    selected_table = st.selectbox("Choose a table", TABLES)
    rows = database.list_table(selected_table)
    if rows:
        st.dataframe(rows, use_container_width=True, hide_index=True)
    else:
        st.caption("No rows in this table yet.")

if workflow:
    decision = None
    approval_result = st.session_state.get("approval_result")
    rejection_result = st.session_state.get("rejection_result")
    if approval_result:
        decision = {"type": "Approval attempt", "result": approval_result["result"]}
    elif rejection_result:
        decision = {"type": "Human review", "result": rejection_result["result"]}

    report_path = write_html_report(
        workflow,
        decision,
        dashboard_faults=dashboard.get("faults", []),
        dashboard_site=selected_location,
    )
    st.subheader("Visual HTML report")
    st.caption(f"Report saved to `{report_path.relative_to(report_path.parent.parent)}` and refreshed with this workflow.")
    st.download_button(
        "Download HTML report",
        data=report_path.read_text(encoding="utf-8"),
        file_name=report_path.name,
        mime="text/html",
    )

st.divider()
st.caption("Architecture boundary: the UI calls the agent; the agent calls governed MCP tools; the MCP server owns mock writes and audit logging. No agent or UI path controls equipment or writes directly to SAP.")

