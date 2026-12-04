"""Generate a self-contained HTML summary of a demo workflow."""

from __future__ import annotations

import html
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any


OUTPUT_DIR = Path(__file__).with_name("output")
RECOMMENDATION_PRIORITIES = [
    {
        "number": "01",
        "title": "Product availability and order-risk assistant",
        "recommendation": (
            "Make this the lead business use case. Connect demand, dealer orders, "
            "inventory, supplier constraints, and production capacity to identify "
            "products at risk of being unavailable and show the affected orders."
        ),
        "actions": [
            "Explain the demand, supply, and capacity signals behind each risk.",
            "Show affected dealer orders and the likely service or revenue exposure.",
            "Compare options such as allocation changes, supplier follow-up, or a production-plan adjustment.",
        ],
        "decision": (
            "The assistant recommends and explains options. An authorized planner "
            "decides whether to change allocations or production plans."
        ),
        "measures": [
            "Order fill rate",
            "On-time delivery",
            "Backlog",
            "Lost sales due to availability",
            "Forecast accuracy",
        ],
    },
    {
        "number": "02",
        "title": "Shared Toyota–Raymond data and integration foundation",
        "recommendation": (
            "Harmonize the core identifiers and interfaces needed to connect "
            "availability, orders, telematics, service, and ERP workflows."
        ),
        "actions": [
            "Agree on shared definitions for products, dealers, orders, and locations.",
            "Standardize shared data and interfaces where that improves coordination.",
            "Preserve brand-specific processes where they serve customers better.",
        ],
        "decision": (
            "Treat the foundation as an enabling capability for the business use "
            "cases, not as a reason to force every brand process into one model."
        ),
        "measures": [
            "Identifier and mapping coverage",
            "Data completeness and freshness",
            "Integration reliability",
            "Time to reconcile cross-brand records",
        ],
    },
    {
        "number": "03",
        "title": "Technician service copilot, integrated with existing tools",
        "recommendation": (
            "Keep technician support as a separate customer-service benefit stream, "
            "not as the primary market-share initiative."
        ),
        "actions": [
            "If technicians already use Squid AI, investigate an integration or extension first.",
            "Validate the workflow with technicians and service leaders before expanding.",
            "Do not recommend a new assistant until existing-tool fit is understood.",
        ],
        "decision": (
            "Evaluate its customer-service outcomes separately from the product "
            "availability and market-share objective."
        ),
        "measures": [
            "Time to diagnose or route a service case",
            "First-time fix rate",
            "Technician adoption and satisfaction",
            "Service response time",
        ],
    },
]

STATUS_LABELS = {
    "ready_for_approval": "Ready for human approval",
    "manual_review": "Manual review required",
    "blocked": "Blocked",
    "rejected": "Rejected by human reviewer",
}


def _text(value: Any) -> str:
    if value is None or value == "":
        return "—"
    return html.escape(str(value))


def _json_block(value: Any) -> str:
    formatted = json.dumps(value, indent=2, ensure_ascii=False, default=str)
    return html.escape(formatted)


def _render_donut(
    title: str, categories: list[str], counts: dict[str, int], colors: dict[str, str]
) -> str:
    total = sum(counts.values())
    legend = "".join(
        f'<li><span class="legend-swatch" style="background:{colors[category]}"></span>'
        f"{html.escape(category)} <strong>{counts.get(category, 0)}</strong></li>"
        for category in categories
    )
    if total == 0:
        chart = '<p class="muted chart-empty">No open faults in this category.</p>'
    else:
        circumference = 2 * math.pi * 42
        offset = 0.0
        segments = []
        for category in categories:
            count = counts.get(category, 0)
            if count <= 0:
                continue
            length = circumference * count / total
            segments.append(
                f'<circle cx="60" cy="60" r="42" fill="none" '
                f'stroke="{colors[category]}" stroke-width="16" '
                f'stroke-dasharray="{length:.2f} {circumference - length:.2f}" '
                f'stroke-dashoffset="{-offset:.2f}" transform="rotate(-90 60 60)"></circle>'
            )
            offset += length
        chart = (
            f'<svg class="donut" viewBox="0 0 120 120" role="img" '
            f'aria-label="{html.escape(title)}: {total} open faults">'
            f'{"".join(segments)}'
            '<text x="60" y="59" text-anchor="middle" class="donut-total">'
            f"{total}</text>"
            '<text x="60" y="75" text-anchor="middle" class="donut-caption">open</text>'
            "</svg>"
        )
    return (
        '<div class="donut-card">'
        f"<h3>{html.escape(title)}</h3>"
        f'<div class="donut-layout">{chart}<ul class="donut-legend">{legend}</ul></div>'
        "</div>"
    )


def _render_fault_dashboard(
    faults: list[dict[str, Any]], site_name: str | None
) -> str:
    open_faults = [fault for fault in faults if fault.get("status") == "OPEN"]
    high_count = sum(fault.get("severity") == "High" for fault in open_faults)
    review_count = sum(
        fault.get("completeness_status") in ("Needs Review", "Missing Information")
        for fault in open_faults
    )
    severity_counts = {
        category: sum(fault.get("severity") == category for fault in open_faults)
        for category in ("High", "Medium", "Low")
    }
    completeness_counts = {
        category: sum(
            fault.get("completeness_status") == category for fault in open_faults
        )
        for category in ("Complete", "Needs Review", "Missing Information")
    }
    rows = []
    severity_classes = {"High": "high", "Medium": "medium", "Low": "low"}
    completeness_classes = {
        "Complete": "complete",
        "Needs Review": "review",
        "Missing Information": "missing",
    }
    for fault in faults:
        severity = fault.get("severity") or "Unknown"
        completeness = fault.get("completeness_status") or "Missing Information"
        status = {"OPEN": "Open", "CLOSED": "Closed"}.get(
            fault.get("status"), "Unknown"
        )
        event_time = (fault.get("event_time") or "—").replace("T", " ").replace(
            "Z", " UTC"
        )
        missing_fields = fault.get("missing_fields")
        report_label = _text(completeness)
        if missing_fields:
            report_label += f'<small>{_text(missing_fields)}</small>'
        rows.append(
            "<tr>"
            f"<td><strong>{_text(fault.get('fault_code'))}</strong>"
            f"<small>{_text(fault.get('event_id'))}</small></td>"
            f"<td>{_text(fault.get('description'))}</td>"
            "<td>"
            f"{_text(fault.get('brand'))} {_text(fault.get('model'))}"
            f"<small>Asset {_text(fault.get('equipment_id'))}</small></td>"
            f"<td>{_text(fault.get('site_name'))}</td>"
            f"<td>{_text(event_time)}</td>"
            f'<td><span class="badge severity-{severity_classes.get(severity, "unknown")}">'
            f"{_text(severity)}</span></td>"
            f'<td><span class="badge completeness-{completeness_classes.get(completeness, "missing")}">'
            f"{report_label}</span></td>"
            f'<td><span class="badge status-{status.casefold()}">{_text(status)}</span></td>'
            "</tr>"
        )
    if not rows:
        rows.append(
            '<tr><td colspan="8" class="muted">No mock faults found for this location.</td></tr>'
        )

    scope = site_name or "All locations"
    return f"""<section class="panel dashboard-panel">
    <div class="section-heading">
      <div><p class="eyebrow">DASHBOARD SNAPSHOT</p><h2>Current mock telematics faults</h2></div>
      <p class="scope-label">Site filter: <strong>{_text(scope)}</strong></p>
    </div>
    <div class="grid dashboard-metrics">
      <div class="metric"><div class="label">Open faults</div><div class="value">{len(open_faults)}</div></div>
      <div class="metric"><div class="label">High-severity open faults</div><div class="value">{high_count}</div></div>
      <div class="metric"><div class="label">Open reports needing review</div><div class="value">{review_count}</div></div>
    </div>
    <div class="donut-grid">
      {_render_donut("Open faults by severity", ["High", "Medium", "Low"], severity_counts, {"High": "#c8102e", "Medium": "#ef6c00", "Low": "#73777a"})}
      {_render_donut("Open report completeness", ["Complete", "Needs Review", "Missing Information"], completeness_counts, {"Complete": "#73777a", "Needs Review": "#ef6c00", "Missing Information": "#c8102e"})}
    </div>
    <p class="muted completeness-note">Completeness: Complete = required mock fields present; Needs Review = technician validation requested; Missing Information = report fields are absent. Closed records are included in the list for context, but not in open-fault metrics or charts.</p>
    <div class="report-table-wrap"><table class="fault-table">
      <thead><tr><th>Fault / event</th><th>Description</th><th>Equipment</th><th>Site</th><th>Detected</th><th>Severity</th><th>Report</th><th>Status</th></tr></thead>
      <tbody>{"".join(rows)}</tbody>
    </table></div>
    <p class="muted demo-note">All fault codes and guidance shown are synthetic demo content, not verified OEM information. Unknown codes require review rather than guessed repair steps.</p>
  </section>"""


def render_recommendation_brief() -> str:
    """Render the prioritized business recommendation as a standalone HTML brief."""
    priority_cards = []
    for priority in RECOMMENDATION_PRIORITIES:
        actions = "".join(
            f"<li>{html.escape(action)}</li>" for action in priority["actions"]
        )
        measures = "".join(
            f"<li>{html.escape(measure)}</li>" for measure in priority["measures"]
        )
        priority_cards.append(
            f"""<article class="priority priority-{priority['number']}">
  <div class="priority-number">{html.escape(priority['number'])}</div>
  <div class="priority-content">
    <p class="eyebrow">PRIORITY {html.escape(priority['number'])}</p>
    <h2>{html.escape(priority['title'])}</h2>
    <p class="recommendation">{html.escape(priority['recommendation'])}</p>
    <div class="columns">
      <section><h3>What to do</h3><ul>{actions}</ul></section>
      <section><h3>How to measure</h3><ul>{measures}</ul></section>
    </div>
    <p class="decision"><strong>Decision boundary:</strong> {html.escape(priority['decision'])}</p>
  </div>
</article>"""
        )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>TMHNA AI Recommendation Priorities</title>
  <style>
    :root {{ color-scheme: light; --ink: #17212b; --muted: #647383; --line: #dce4e8; --paper: #f3f6f7; --teal: #087e83; }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; background: var(--paper); color: var(--ink); font: 15px/1.6 "Segoe UI", Arial, sans-serif; }}
    main {{ max-width: 1040px; margin: auto; padding: 38px 24px 54px; }}
    header {{ padding: 32px; border-radius: 18px; color: white; background: linear-gradient(120deg, #123744, #087e83); }}
    header .eyebrow {{ color: #b6e4df; }}
    h1 {{ max-width: 760px; margin: 5px 0 10px; font-size: clamp(30px, 5vw, 44px); line-height: 1.1; }}
    h2 {{ margin: 0 0 10px; font-size: 22px; line-height: 1.25; }}
    h3 {{ margin: 0 0 7px; font-size: 14px; }}
    p {{ margin: 8px 0; }}
    .eyebrow {{ margin: 0 0 5px; font-size: 11px; font-weight: 750; letter-spacing: .13em; }}
    .lede {{ max-width: 760px; color: #e0eeee; font-size: 17px; }}
    .priority {{ display: grid; grid-template-columns: 58px minmax(0, 1fr); gap: 20px; margin-top: 18px; padding: 24px; border: 1px solid var(--line); border-radius: 15px; background: white; box-shadow: 0 5px 18px #17212b08; }}
    .priority-01 {{ border-top: 5px solid var(--teal); }}
    .priority-number {{ display: grid; width: 48px; height: 48px; place-items: center; border-radius: 14px; background: #e7f4f3; color: var(--teal); font-size: 18px; font-weight: 800; }}
    .priority-content .eyebrow {{ color: var(--teal); }}
    .recommendation {{ color: #354653; font-size: 16px; }}
    .columns {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 22px; margin-top: 18px; }}
    ul {{ margin: 0; padding-left: 19px; color: #435361; }}
    li {{ margin: 4px 0; }}
    .decision {{ margin: 18px 0 0; padding: 12px 14px; border-left: 3px solid #a8c9c8; background: #f2f7f7; color: #354653; }}
    .roadmap {{ margin-top: 22px; padding: 22px 24px; border: 1px solid var(--line); border-radius: 15px; background: #fff; }}
    .roadmap ol {{ margin-bottom: 0; }}
    footer {{ margin-top: 18px; color: var(--muted); font-size: 12px; }}
    @media (max-width: 680px) {{ main {{ padding: 18px 12px 32px; }} header {{ padding: 23px; }} .priority {{ grid-template-columns: 1fr; gap: 12px; padding: 19px; }} .columns {{ grid-template-columns: 1fr; gap: 14px; }} }}
    @media print {{ body {{ background: white; }} main {{ max-width: none; padding: 0; }} header, .priority, .roadmap {{ box-shadow: none; break-inside: avoid; }} }}
  </style>
</head>
<body>
<main>
  <header>
    <p class="eyebrow">TMHNA · RECOMMENDATION</p>
    <h1>Lead with product availability and order risk</h1>
    <p class="lede">Prioritize measurable commercial impact first, build the shared data foundation that enables it, and treat technician service support as a distinct customer-service opportunity.</p>
  </header>
  {''.join(priority_cards)}
  <section class="roadmap">
    <p class="eyebrow" style="color:#087e83">SUGGESTED SEQUENCE</p>
    <h2>Start focused, then scale on evidence</h2>
    <ol>
      <li>Baseline the availability KPIs and map the identifiers required to connect orders, inventory, suppliers, and capacity.</li>
      <li>Pilot risk visibility and planner-reviewed options for a defined product and dealer-order group.</li>
      <li>Expand integrations and coverage only after planners validate data quality, recommendation usefulness, and measurable outcomes.</li>
      <li>Evaluate technician-tool integration, including Squid AI fit if it is already in use, as a separate workstream.</li>
    </ol>
  </section>
  <footer>Recommendations are decision support. They do not authorize order allocation, production-plan changes, or service actions. Validate data access, governance, and KPI baselines before implementation.</footer>
</main>
</body>
</html>
"""


def render_html_report(
    workflow: dict[str, Any],
    decision: dict[str, Any] | None = None,
    dashboard_faults: list[dict[str, Any]] | None = None,
    dashboard_site: str | None = None,
) -> str:
    fault = workflow.get("fault") or {}
    equipment = workflow.get("equipment") or {}
    guidance = workflow.get("guidance") or {}
    inventory = workflow.get("inventory") or {}
    history = workflow.get("service_history") or []
    trace = workflow.get("trace") or []
    status = workflow.get("status", "blocked")
    status_class = status if status in STATUS_LABELS else "blocked"
    dashboard_section = (
        _render_fault_dashboard(dashboard_faults, dashboard_site)
        if dashboard_faults is not None
        else ""
    )
    history_rows = "".join(
        "<tr>"
        f"<td>{_text(item.get('completed_at'))}</td>"
        f"<td>{_text(item.get('summary'))}</td>"
        f"<td>{_text(item.get('technician'))}</td>"
        f"<td>{_text(item.get('outcome'))}</td>"
        "</tr>"
        for item in history
    )
    if not history_rows:
        history_rows = '<tr><td colspan="4" class="muted">No service history available.</td></tr>'

    trace_items = "".join(
        "<details class=\"trace-item\">"
        f"<summary>{index}. {_text(call.get('tool', 'Tool call'))}</summary>"
        "<div class=\"trace-grid\">"
        f"<section><h4>Arguments</h4><pre>{_json_block(call.get('arguments', {}))}</pre></section>"
        f"<section><h4>Result</h4><pre>{_json_block(call.get('result', {}))}</pre></section>"
        "</div></details>"
        for index, call in enumerate(trace, start=1)
    )
    if not trace_items:
        trace_items = '<p class="muted">No MCP calls were recorded.</p>'

    decision_section = ""
    if decision:
        decision_section = (
            '<section class="panel"><div class="section-heading">'
            "<div><p class=\"eyebrow\">HUMAN DECISION</p>"
            f"<h2>{_text(decision.get('type', 'Workflow update'))}</h2></div></div>"
            f"<pre>{_json_block(decision.get('result', decision))}</pre></section>"
        )

    draft = workflow.get("draft_payload")
    draft_section = ""
    if draft:
        draft_section = (
            '<section class="panel"><div class="section-heading">'
            "<div><p class=\"eyebrow\">PROPOSED SERVICE REQUEST</p>"
            "<h2>Draft payload</h2></div></div>"
            f"<pre>{_json_block(draft)}</pre>"
            "<p class=\"muted\">A mock draft is created only after explicit human approval.</p>"
            "</section>"
        )

    generated_at = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Fault-to-Service Report — {_text(fault.get('event_id', 'Workflow'))}</title>
  <style>
    :root {{ color-scheme: light; --ink: #202326; --muted: #626a70; --line: #d9dde0; --paper: #f3f4f5; --red: #c8102e; --orange: #ef6c00; }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; background: var(--paper); color: var(--ink); font: 15px/1.55 "Segoe UI", Arial, sans-serif; }}
    main {{ max-width: 1120px; margin: 0 auto; padding: 38px 24px 56px; }}
    header {{ padding: 30px; border-radius: 18px; color: white; background: linear-gradient(120deg, #202326, #4a4e52); border-bottom: 5px solid var(--red); box-shadow: 0 12px 32px #20232622; }}
    header .eyebrow {{ color: #ffc4ce; }}
    h1 {{ margin: 4px 0 8px; font-size: clamp(28px, 4vw, 40px); line-height: 1.15; }}
    h2 {{ margin: 0; font-size: 20px; }}
    h3 {{ margin: 0 0 12px; font-size: 16px; }}
    h4 {{ margin: 0 0 8px; font-size: 13px; }}
    p {{ margin: 8px 0; }}
    .eyebrow {{ margin: 0 0 5px; color: var(--red); font-size: 11px; font-weight: 750; letter-spacing: .13em; }}
    .meta {{ color: #e2e4e6; font-size: 13px; }}
    .status {{ display: inline-flex; margin-top: 16px; padding: 6px 12px; border-radius: 999px; background: #ffffff20; font-size: 13px; font-weight: 700; }}
    .grid {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; margin: 20px 0; }}
    .panel, .metric {{ border: 1px solid var(--line); border-radius: 14px; background: white; box-shadow: 0 4px 14px #17212b08; }}
    .metric {{ padding: 18px; }}
    .metric .label {{ color: var(--muted); font-size: 12px; }}
    .metric .value {{ margin-top: 4px; font-size: 19px; font-weight: 700; overflow-wrap: anywhere; }}
    .panel {{ margin: 16px 0; padding: 22px; }}
    .section-heading {{ display: flex; justify-content: space-between; align-items: end; gap: 16px; margin-bottom: 16px; }}
    .details-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 20px; }}
    .detail {{ padding: 12px 14px; border-radius: 10px; background: #f5f6f7; }}
    .detail .label {{ color: var(--muted); font-size: 12px; }}
    .detail .value {{ font-weight: 650; overflow-wrap: anywhere; }}
    .message {{ margin: 0; padding: 14px 16px; border-left: 4px solid var(--red); border-radius: 6px; background: #fff0f2; }}
    .muted {{ color: var(--muted); }}
    table {{ width: 100%; border-collapse: collapse; text-align: left; }}
    th, td {{ padding: 11px 9px; border-bottom: 1px solid var(--line); vertical-align: top; }}
    th {{ color: var(--muted); font-size: 12px; }}
    .dashboard-metrics {{ margin: 0 0 18px; }}
    .scope-label {{ margin: 0; color: var(--muted); font-size: 13px; }}
    .donut-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }}
    .donut-card {{ min-width: 0; padding: 16px; border: 1px solid var(--line); border-radius: 12px; background: #fafbfb; }}
    .donut-layout {{ display: flex; align-items: center; gap: 16px; }}
    .donut {{ flex: 0 0 128px; width: 128px; height: 128px; }}
    .donut-total {{ fill: var(--ink); font-size: 23px; font-weight: 750; }}
    .donut-caption {{ fill: var(--muted); font-size: 10px; }}
    .donut-legend {{ display: grid; gap: 7px; margin: 0; padding: 0; list-style: none; font-size: 12px; }}
    .donut-legend li {{ display: flex; align-items: center; gap: 7px; }}
    .legend-swatch {{ width: 10px; height: 10px; flex: 0 0 10px; border-radius: 50%; }}
    .chart-empty {{ margin: 0; padding: 18px 0; }}
    .completeness-note, .demo-note {{ font-size: 12px; }}
    .report-table-wrap {{ overflow-x: auto; }}
    .fault-table {{ min-width: 920px; font-size: 12px; }}
    .fault-table th {{ white-space: nowrap; }}
    .fault-table small {{ display: block; margin-top: 3px; color: var(--muted); font-size: 11px; }}
    .badge {{ display: inline-block; padding: 3px 8px; border: 1px solid transparent; border-radius: 999px; font-size: 11px; font-weight: 700; white-space: nowrap; }}
    .severity-high, .completeness-missing {{ color: #8f0b20; background: #fff0f2; border-color: #efc3cb; }}
    .severity-medium, .completeness-review {{ color: #914400; background: #fff4e8; border-color: #f1d0ab; }}
    .severity-low, .completeness-complete, .status-closed {{ color: #41474c; background: #eff1f2; border-color: #d8dcdf; }}
    .severity-unknown, .status-unknown {{ color: #41474c; background: #f3f4f5; border-color: #d8dcdf; }}
    .status-open {{ color: #8f0b20; background: #fff0f2; border-color: #efc3cb; }}
    pre {{ max-width: 100%; overflow: auto; margin: 0; padding: 14px; border-radius: 9px; background: #101c27; color: #d7e5eb; font: 12px/1.55 Consolas, monospace; white-space: pre-wrap; overflow-wrap: anywhere; }}
    .trace-item {{ margin-top: 10px; border: 1px solid var(--line); border-radius: 10px; }}
    .trace-item summary {{ padding: 12px 14px; cursor: pointer; font-weight: 650; }}
    .trace-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; padding: 0 12px 12px; }}
    footer {{ padding: 14px 2px; color: var(--muted); font-size: 12px; }}
    @media (max-width: 700px) {{ main {{ padding: 18px 12px 32px; }} .grid, .donut-grid {{ grid-template-columns: 1fr; }} .details-grid, .trace-grid {{ grid-template-columns: 1fr; }} .section-heading {{ align-items: start; flex-direction: column; }} .donut-layout {{ flex-wrap: wrap; }} header, .panel {{ padding: 19px; }} }}
    @media print {{ body {{ background: white; }} main {{ max-width: none; padding: 0; }} header, .panel, .metric {{ box-shadow: none; }} .trace-item {{ break-inside: avoid; }} }}
  </style>
</head>
<body>
<main>
  <header>
    <p class="eyebrow">TMHNA · FICTIONAL DATA DEMONSTRATION</p>
    <h1>Telematics Faults &amp; Service</h1>
    <p class="meta">Event {_text(fault.get('event_id'))} · Generated {html.escape(generated_at)}</p>
    <span class="status">{_text(STATUS_LABELS.get(status, STATUS_LABELS['blocked']))}</span>
  </header>
  {dashboard_section}
  <div class="grid">
    <div class="metric"><div class="label">Fault severity</div><div class="value">{_text(fault.get('severity'))}</div></div>
    <div class="metric"><div class="label">Equipment</div><div class="value">{_text(equipment.get('brand'))} · {_text(equipment.get('equipment_id'))}</div></div>
    <div class="metric"><div class="label">Recommended part availability</div><div class="value">{_text(inventory.get('available_quantity') if inventory else 'Not checked')}</div></div>
  </div>
  <section class="panel">
    <div class="section-heading"><div><p class="eyebrow">CASE OVERVIEW</p><h2>Event and asset</h2></div></div>
    <p class="message">{_text(workflow.get('message'))}</p>
    <div class="details-grid" style="margin-top:16px">
      <div class="detail"><div class="label">Fault code</div><div class="value">{_text(fault.get('fault_code'))}</div></div>
      <div class="detail"><div class="label">Source and time</div><div class="value">{_text(fault.get('source_system'))} · {_text(fault.get('event_time'))}</div></div>
      <div class="detail"><div class="label">Description</div><div class="value">{_text(fault.get('description'))}</div></div>
      <div class="detail"><div class="label">Model and site</div><div class="value">{_text(equipment.get('model'))} · {_text(equipment.get('site'))}</div></div>
      <div class="detail"><div class="label">Report completeness</div><div class="value">{_text(fault.get('completeness_status', 'Not recorded'))} · Missing fields: {_text(fault.get('missing_fields', 'None recorded'))}</div></div>
      <div class="detail"><div class="label">Mock/demo guidance</div><div class="value">{_text(guidance.get('guidance'))}</div></div>
      <div class="detail"><div class="label">Recommended part</div><div class="value">{_text(guidance.get('recommended_part_id'))} · {_text(inventory.get('description'))}</div></div>
    </div>
  </section>
  <section class="panel">
    <div class="section-heading"><div><p class="eyebrow">SERVICE CONTEXT</p><h2>Recent service history</h2></div></div>
    <div style="overflow-x:auto"><table><thead><tr><th>Date</th><th>Summary</th><th>Technician</th><th>Outcome</th></tr></thead><tbody>{history_rows}</tbody></table></div>
  </section>
  {draft_section}
  {decision_section}
  <section class="panel">
    <div class="section-heading"><div><p class="eyebrow">AUDITABLE TOOL ACTIVITY</p><h2>MCP call trace</h2></div></div>
    {trace_items}
  </section>
  <footer>This report uses fictional local demo data only. It is not an equipment-control or safety system and does not connect to SAP or physical equipment.</footer>
</main>
</body>
</html>
"""


def write_html_report(
    workflow: dict[str, Any],
    decision: dict[str, Any] | None = None,
    output_dir: Path = OUTPUT_DIR,
    *,
    dashboard_faults: list[dict[str, Any]] | None = None,
    dashboard_site: str | None = None,
) -> Path:
    """Write the current workflow report and return its path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "workflow_report.html"
    report_path.write_text(
        render_html_report(
            workflow,
            decision,
            dashboard_faults=dashboard_faults,
            dashboard_site=dashboard_site,
        ),
        encoding="utf-8",
    )
    return report_path


def write_recommendation_brief(output_dir: Path = OUTPUT_DIR) -> Path:
    """Write the executive recommendation brief and return its path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    brief_path = output_dir / "recommendation_priorities.html"
    brief_path.write_text(render_recommendation_brief(), encoding="utf-8")
    return brief_path
