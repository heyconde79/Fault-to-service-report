"""Producer-checker workflow. All business data access goes through MCP tools."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


SERVER_PATH = Path(__file__).with_name("mcp_server.py")


async def _ensure_database_async() -> None:
    """Start the server once so its startup hook initializes the mock database."""
    server_params = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_PATH)],
        env={**os.environ, "PYTHONUNBUFFERED": "1"},
    )
    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            await session.list_tools()


def ensure_database_initialized() -> None:
    asyncio.run(_ensure_database_async())


def _parse_tool_result(result: Any) -> dict[str, Any]:
    if getattr(result, "isError", False):
        message = "MCP tool returned an error."
        for item in getattr(result, "content", []):
            if getattr(item, "text", None):
                message = item.text
                break
        return {"ok": False, "error": message}
    for item in getattr(result, "content", []):
        text = getattr(item, "text", None)
        if text:
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return {"ok": True, "value": text}
    return {"ok": True, "value": None}


async def _call_tool(session: ClientSession, name: str, args: dict[str, Any], trace: list[dict[str, Any]]) -> dict[str, Any]:
    result = await session.call_tool(name, args)
    parsed = _parse_tool_result(result)
    trace.append({"tool": name, "arguments": args, "result": parsed})
    return parsed


async def _run_scenario_async(event_id: str) -> dict[str, Any]:
    trace: list[dict[str, Any]] = []
    server_params = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_PATH)],
        env={**os.environ, "PYTHONUNBUFFERED": "1"},
    )

    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            fault_result = await _call_tool(
                session, "get_open_fault", {"event_id": event_id}, trace
            )
            fault = fault_result.get("fault")
            if not fault:
                return {
                    "status": "blocked",
                    "message": "No open fault event was found. Refresh the demo database or choose another scenario.",
                    "trace": trace,
                    "draft_payload": None,
                }

            equipment_result = await _call_tool(
                session,
                "get_equipment",
                {"equipment_id": fault["equipment_id"]},
                trace,
            )
            equipment = equipment_result.get("equipment")
            if not equipment:
                return _blocked("Equipment master record is missing.", trace)

            history_result = await _call_tool(
                session,
                "get_service_history",
                {"equipment_id": equipment["equipment_id"]},
                trace,
            )
            history = history_result.get("service_history", [])

            if fault.get("completeness_status", "Complete") != "Complete":
                missing_fields = fault.get("missing_fields")
                missing_text = f" Missing report details: {missing_fields}." if missing_fields else ""
                return {
                    "status": "manual_review",
                    "message": (
                        "The fault report is not complete. A technician must review "
                        f"the report before a service request can be prepared.{missing_text}"
                    ),
                    "fault": fault,
                    "equipment": equipment,
                    "service_history": history,
                    "trace": trace,
                    "draft_payload": None,
                }

            guidance_result = await _call_tool(
                session,
                "get_fault_guidance",
                {"fault_code": fault["fault_code"], "brand": equipment["brand"]},
                trace,
            )
            guidance = guidance_result.get("guidance")
            if not guidance:
                return {
                    "status": "blocked",
                    "message": f"Unknown or unapproved fault code {fault['fault_code']}. The agent will not recommend a repair or stage a service transaction.",
                    "fault": fault,
                    "equipment": equipment,
                    "service_history": history,
                    "trace": trace,
                    "draft_payload": None,
                }

            part_id = guidance.get("recommended_part_id")
            inventory_result = await _call_tool(
                session,
                "check_parts",
                {"part_id": part_id, "location": equipment["site"]},
                trace,
            )
            inventory = inventory_result.get("inventory")

            if not inventory or inventory["available_quantity"] <= 0:
                return {
                    "status": "manual_review",
                    "message": "Approved fault guidance was found, but the recommended part is unavailable. No draft is staged; route this case for parts sourcing and human review.",
                    "fault": fault,
                    "equipment": equipment,
                    "service_history": history,
                    "guidance": guidance,
                    "inventory": inventory,
                    "trace": trace,
                    "draft_payload": None,
                }

            # Deterministic checker: verify event/asset/fault consistency and approved guidance.
            if (
                fault["equipment_id"] != equipment["equipment_id"]
                or fault["fault_code"] != guidance["fault_code"]
                or guidance["approved"] != 1
                or inventory["available_quantity"] < 1
            ):
                return _blocked("Producer-checker validation failed. Human review is required.", trace)

            draft = {
                "event_id": fault["event_id"],
                "equipment_id": equipment["equipment_id"],
                "fault_code": fault["fault_code"],
                "priority": fault["severity"].upper(),
                "summary": (
                    f"{equipment['brand']} {equipment['model']} service review for "
                    f"{guidance['title']}. Guidance: {guidance['guidance']}"
                ),
                "part_id": part_id,
                "part_quantity": 1,
            }
            return {
                "status": "ready_for_approval",
                "message": "The proposed service request passed deterministic checks and is awaiting a named human approver.",
                "fault": fault,
                "equipment": equipment,
                "service_history": history,
                "guidance": guidance,
                "inventory": inventory,
                "draft_payload": draft,
                "trace": trace,
            }


def _blocked(message: str, trace: list[dict[str, Any]]) -> dict[str, Any]:
    return {"status": "blocked", "message": message, "trace": trace, "draft_payload": None}


def run_scenario(event_id: str) -> dict[str, Any]:
    """Synchronous wrapper used by Streamlit; starts an isolated MCP stdio client."""
    return asyncio.run(_run_scenario_async(event_id))


async def _get_fault_dashboard_async(site_name: str | None) -> dict[str, Any]:
    trace: list[dict[str, Any]] = []
    server_params = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_PATH)],
        env={**os.environ, "PYTHONUNBUFFERED": "1"},
    )
    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            result = await _call_tool(
                session, "get_fault_dashboard", {"site_name": site_name}, trace
            )
    return {**result, "trace": trace}


def get_fault_dashboard(site_name: str | None = None) -> dict[str, Any]:
    """Fetch mock dashboard faults through the governed MCP read tool."""
    return asyncio.run(_get_fault_dashboard_async(site_name))


async def _approve_async(payload: dict[str, Any], approver: str, reason: str) -> dict[str, Any]:
    trace: list[dict[str, Any]] = []
    server_params = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_PATH)],
        env={**os.environ, "PYTHONUNBUFFERED": "1"},
    )
    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            args = {
                **payload,
                "approved_by": approver,
                "approval_reason": reason,
                "human_approved": True,
            }
            result = await _call_tool(session, "create_draft_service_request", args, trace)
    return {"result": result, "trace": trace}


def approve_draft(payload: dict[str, Any], approver: str, reason: str) -> dict[str, Any]:
    """Call the human-gated MCP write tool only from the UI approval action."""
    return asyncio.run(_approve_async(payload, approver, reason))


async def _reject_async(
    event_id: str, reviewer: str, reason: str, close_event: bool
) -> dict[str, Any]:
    trace: list[dict[str, Any]] = []
    server_params = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_PATH)],
        env={**os.environ, "PYTHONUNBUFFERED": "1"},
    )
    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            result = await _call_tool(
                session,
                "record_human_rejection",
                {
                    "event_id": event_id,
                    "rejected_by": reviewer,
                    "reason": reason,
                    "close_event": close_event,
                },
                trace,
            )
    return {"result": result, "trace": trace}


def reject_draft(
    event_id: str, reviewer: str, reason: str, close_event: bool = False
) -> dict[str, Any]:
    return asyncio.run(_reject_async(event_id, reviewer, reason, close_event))

