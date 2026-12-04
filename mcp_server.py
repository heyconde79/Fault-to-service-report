"""Governed MCP tools for the synthetic TMHNA dashboard and service demo."""

from __future__ import annotations

import json
from typing import Any

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field, ValidationError, field_validator

import database


server = FastMCP("TMHNA Telematics and Mock Service Workflow")


class DraftServiceRequestInput(BaseModel):
    """Validated request body for the human-approved mock SAP draft."""

    event_id: str = Field(min_length=5, max_length=40)
    equipment_id: str = Field(min_length=4, max_length=40)
    fault_code: str = Field(min_length=3, max_length=40)
    priority: str = Field(pattern="^(LOW|MEDIUM|HIGH)$")
    summary: str = Field(min_length=10, max_length=500)
    part_id: str | None = Field(default=None, max_length=40)
    part_quantity: int = Field(default=0, ge=0, le=10)
    approved_by: str = Field(min_length=2, max_length=100)
    approval_reason: str = Field(min_length=5, max_length=300)
    human_approved: bool

    @field_validator("event_id", "equipment_id", "fault_code", "approved_by")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field cannot be blank.")
        return cleaned

    @field_validator("human_approved")
    @classmethod
    def require_explicit_approval(cls, value: bool) -> bool:
        if value is not True:
            raise ValueError("A human must explicitly approve before draft creation.")
        return value


def _audit_read(tool: str, arguments: dict[str, Any], result: dict[str, Any]) -> str:
    database.write_audit("copilot", "READ", tool, arguments, result)
    return json.dumps(result, sort_keys=True)


@server.tool()
def get_fault_dashboard(site_name: str | None = None) -> str:
    """Read synthetic telematics faults with equipment and report-completeness details."""
    faults = database.get_fault_dashboard(site_name)
    return _audit_read(
        "get_fault_dashboard",
        {"site_name": site_name},
        {"ok": True, "faults": faults},
    )


@server.tool()
def get_equipment(equipment_id: str) -> str:
    """Read a Toyota or Raymond equipment master record by demo equipment ID."""
    args = {"equipment_id": equipment_id}
    row = database.fetch_one(
        "SELECT * FROM equipment WHERE equipment_id = ?", (equipment_id,)
    )
    result = {"ok": bool(row), "equipment": row}
    return _audit_read("get_equipment", args, result)


@server.tool()
def get_open_fault(equipment_id: str | None = None, event_id: str | None = None) -> str:
    """Read the newest open fault for an equipment ID or a specific event ID."""
    if not equipment_id and not event_id:
        result = {"ok": False, "error": "Provide equipment_id or event_id."}
        return _audit_read("get_open_fault", {}, result)
    if event_id:
        row = database.fetch_one(
            """SELECT f.*,
                      COALESCE(d.completeness_status, 'Complete') AS completeness_status,
                      COALESCE(d.missing_fields, '') AS missing_fields,
                      d.site_name, d.review_note
               FROM telematics_fault_events AS f
               LEFT JOIN fault_report_details AS d ON d.event_id = f.event_id
               WHERE f.event_id = ? AND f.status = 'OPEN'""",
            (event_id,),
        )
    else:
        row = database.fetch_one(
            """SELECT f.*,
                      COALESCE(d.completeness_status, 'Complete') AS completeness_status,
                      COALESCE(d.missing_fields, '') AS missing_fields,
                      d.site_name, d.review_note
               FROM telematics_fault_events AS f
               LEFT JOIN fault_report_details AS d ON d.event_id = f.event_id
               WHERE f.equipment_id = ? AND f.status = 'OPEN'
               ORDER BY f.event_time DESC LIMIT 1""",
            (equipment_id,),
        )
    args = {"equipment_id": equipment_id, "event_id": event_id}
    result = {"ok": bool(row), "fault": row}
    return _audit_read("get_open_fault", args, result)


@server.tool()
def get_service_history(equipment_id: str) -> str:
    """Read recent mock service history for an equipment ID."""
    rows = database.fetch_all(
        """SELECT * FROM service_history WHERE equipment_id = ?
           ORDER BY completed_at DESC LIMIT 10""",
        (equipment_id,),
    )
    return _audit_read(
        "get_service_history",
        {"equipment_id": equipment_id},
        {"ok": True, "service_history": rows},
    )


@server.tool()
def get_fault_guidance(fault_code: str, brand: str) -> str:
    """Read approved demo guidance only; unknown codes return no guidance."""
    row = database.fetch_one(
        """SELECT * FROM approved_fault_guidance
           WHERE fault_code = ? AND approved = 1 AND brand IN (?, 'Any')""",
        (fault_code, brand),
    )
    return _audit_read(
        "get_fault_guidance",
        {"fault_code": fault_code, "brand": brand},
        {"ok": bool(row), "guidance": row},
    )


@server.tool()
def check_parts(part_id: str, location: str | None = None) -> str:
    """Read mock inventory quantity for a part, optionally at a location."""
    if location:
        row = database.fetch_one(
            "SELECT * FROM parts_inventory WHERE part_id = ? AND location = ?",
            (part_id, location),
        )
    else:
        row = database.fetch_one(
            "SELECT * FROM parts_inventory WHERE part_id = ?", (part_id,)
        )
    result = {
        "ok": bool(row),
        "in_stock": bool(row and row["available_quantity"] > 0),
        "inventory": row,
    }
    return _audit_read(
        "check_parts", {"part_id": part_id, "location": location}, result
    )


@server.tool()
def create_draft_service_request(
    event_id: str,
    equipment_id: str,
    fault_code: str,
    priority: str,
    summary: str,
    approved_by: str,
    approval_reason: str,
    human_approved: bool,
    part_id: str | None = None,
    part_quantity: int = 0,
) -> str:
    """Create a mock SAP DRAFT only after explicit human approval.

    This tool never posts a real SAP transaction and has no equipment-control path.
    """
    raw = {
        "event_id": event_id,
        "equipment_id": equipment_id,
        "fault_code": fault_code,
        "priority": priority.upper(),
        "summary": summary,
        "approved_by": approved_by,
        "approval_reason": approval_reason,
        "human_approved": human_approved,
        "part_id": part_id,
        "part_quantity": part_quantity,
    }
    try:
        validated = DraftServiceRequestInput.model_validate(raw)
    except ValidationError as exc:
        result = {"ok": False, "error": "Input validation failed", "details": exc.errors()}
        database.write_audit(approved_by or "unknown", "WRITE_BLOCKED", "create_draft_service_request", raw, result)
        return json.dumps(result, sort_keys=True, default=str)

    payload = validated.model_dump()
    if payload["part_id"] is None:
        payload["part_quantity"] = 0
    else:
        part = database.fetch_one(
            """SELECT p.available_quantity
               FROM parts_inventory p
               JOIN equipment e ON e.site = p.location
               JOIN telematics_fault_events f ON f.equipment_id = e.equipment_id
               WHERE p.part_id = ? AND f.event_id = ?""",
            (payload["part_id"], payload["event_id"]),
        )
        if not part or part["available_quantity"] < payload["part_quantity"]:
            result = {
                "ok": False,
                "error": "Requested part quantity is unavailable; no draft was created.",
            }
            database.write_audit(approved_by, "WRITE_BLOCKED", "create_draft_service_request", raw, result)
            return json.dumps(result, sort_keys=True)

    event = database.fetch_one(
        """SELECT f.equipment_id, f.fault_code, f.status,
                  COALESCE(d.completeness_status, 'Complete') AS completeness_status
           FROM telematics_fault_events AS f
           LEFT JOIN fault_report_details AS d ON d.event_id = f.event_id
           WHERE f.event_id = ?""",
        (payload["event_id"],),
    )
    if (
        not event
        or event["equipment_id"] != payload["equipment_id"]
        or event["fault_code"] != payload["fault_code"]
        or event["status"] != "OPEN"
    ):
        result = {"ok": False, "error": "Event validation failed; no draft was created."}
        database.write_audit(approved_by, "WRITE_BLOCKED", "create_draft_service_request", raw, result)
        return json.dumps(result, sort_keys=True)
    if event["completeness_status"] != "Complete":
        result = {
            "ok": False,
            "error": "Fault report needs technician review; no draft was created.",
        }
        database.write_audit(
            approved_by, "WRITE_BLOCKED", "create_draft_service_request", raw, result
        )
        return json.dumps(result, sort_keys=True)

    guidance = database.fetch_one(
        """SELECT g.recommended_part_id, e.brand
           FROM approved_fault_guidance g
           JOIN telematics_fault_events f ON f.fault_code = g.fault_code
           JOIN equipment e ON e.equipment_id = f.equipment_id
           WHERE f.event_id = ? AND g.fault_code = ? AND g.approved = 1
             AND g.brand IN (e.brand, 'Any')""",
        (payload["event_id"], payload["fault_code"]),
    )
    if not guidance:
        result = {"ok": False, "error": "Fault code is not approved; no draft was created."}
        database.write_audit(approved_by, "WRITE_BLOCKED", "create_draft_service_request", raw, result)
        return json.dumps(result, sort_keys=True)
    if payload["part_id"] and payload["part_id"] != guidance["recommended_part_id"]:
        result = {"ok": False, "error": "Part does not match approved guidance; no draft was created."}
        database.write_audit(approved_by, "WRITE_BLOCKED", "create_draft_service_request", raw, result)
        return json.dumps(result, sort_keys=True)
    if payload["part_id"] and payload["part_quantity"] < 1:
        result = {"ok": False, "error": "Part quantity must be at least one; no draft was created."}
        database.write_audit(approved_by, "WRITE_BLOCKED", "create_draft_service_request", raw, result)
        return json.dumps(result, sort_keys=True)

    draft = database.insert_draft_notification(payload)
    result = {"ok": True, "mock_sap_draft": draft}
    database.write_audit(approved_by, "HUMAN_APPROVED_WRITE", "create_draft_service_request", raw, result)
    return json.dumps(result, sort_keys=True)


@server.tool()
def record_human_rejection(
    event_id: str, rejected_by: str, reason: str, close_event: bool = False
) -> str:
    """Audit a human decision, optionally closing the reviewed mock event."""
    actor = rejected_by.strip()
    explanation = reason.strip()
    if len(actor) < 2 or len(explanation) < 3:
        result = {"ok": False, "error": "Reviewer and rejection reason are required."}
        database.write_audit(actor or "unknown", "REJECT_BLOCKED", "record_human_rejection", {"event_id": event_id}, result)
        return json.dumps(result, sort_keys=True)
    if close_event and not database.close_fault_event(event_id):
        result = {"ok": False, "error": "The event was not open; no review decision was recorded."}
        database.write_audit(
            actor,
            "REJECT_BLOCKED",
            "record_human_rejection",
            {"event_id": event_id, "reason": explanation, "close_event": True},
            result,
        )
        return json.dumps(result, sort_keys=True)
    action = "HUMAN_REVIEW_CLOSED" if close_event else "HUMAN_REJECTED"
    message = (
        "Review recorded and mock event closed; no SAP draft was created."
        if close_event
        else "Decision recorded; no SAP draft was created."
    )
    database.write_audit(
        actor,
        action,
        "record_human_rejection",
        {"event_id": event_id, "reason": explanation, "close_event": close_event},
        {"ok": True},
    )
    return json.dumps({"ok": True, "message": message}, sort_keys=True)


if __name__ == "__main__":
    database.initialize_database()
    server.run(transport="stdio")

