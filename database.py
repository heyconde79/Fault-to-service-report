"""SQLite mock data and persistence helpers for the TMHNA demo.

The database contains fictional training data only. Nothing here connects to SAP,
MyInsights, iWAREHOUSE, or physical equipment.
"""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator


DB_PATH = Path(
    os.environ.get("TMHNA_DB_PATH", Path(__file__).with_name("tmhna_mock.db"))
)

FAULT_LOCATIONS = (
    "TMHNA / TMH — Columbus, Indiana",
    "Raymond — Greene, New York",
    "Raymond — Muscatine, Iowa",
    "Toyota Material Handling Heavy Duty — East Chicago, Indiana",
    "Konstant — Brantford, Ontario, Canada",
)


SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS equipment (
    equipment_id TEXT PRIMARY KEY,
    brand TEXT NOT NULL CHECK (brand IN ('Toyota', 'Raymond')),
    model TEXT NOT NULL,
    serial_number TEXT NOT NULL UNIQUE,
    site TEXT NOT NULL,
    dealer TEXT NOT NULL,
    warranty_status TEXT NOT NULL,
    in_service_date TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS telematics_fault_events (
    event_id TEXT PRIMARY KEY,
    equipment_id TEXT NOT NULL REFERENCES equipment(equipment_id),
    source_system TEXT NOT NULL CHECK (source_system IN ('MyInsights', 'iWAREHOUSE')),
    fault_code TEXT NOT NULL,
    description TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('Low', 'Medium', 'High')),
    event_time TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'CLOSED'))
);

CREATE TABLE IF NOT EXISTS fault_report_details (
    event_id TEXT PRIMARY KEY REFERENCES telematics_fault_events(event_id) ON DELETE CASCADE,
    site_name TEXT NOT NULL,
    completeness_status TEXT NOT NULL
        CHECK (completeness_status IN ('Complete', 'Needs Review', 'Missing Information')),
    missing_fields TEXT NOT NULL DEFAULT '',
    review_note TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_fault_report_details_site
    ON fault_report_details(site_name);

CREATE TABLE IF NOT EXISTS service_history (
    service_id TEXT PRIMARY KEY,
    equipment_id TEXT NOT NULL REFERENCES equipment(equipment_id),
    completed_at TEXT NOT NULL,
    summary TEXT NOT NULL,
    technician TEXT NOT NULL,
    outcome TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS parts_inventory (
    part_id TEXT PRIMARY KEY,
    brand TEXT NOT NULL CHECK (brand IN ('Toyota', 'Raymond', 'Shared')),
    description TEXT NOT NULL,
    location TEXT NOT NULL,
    available_quantity INTEGER NOT NULL CHECK (available_quantity >= 0),
    last_updated TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS approved_fault_guidance (
    fault_code TEXT PRIMARY KEY,
    brand TEXT NOT NULL CHECK (brand IN ('Toyota', 'Raymond', 'Any')),
    title TEXT NOT NULL,
    guidance TEXT NOT NULL,
    recommended_part_id TEXT REFERENCES parts_inventory(part_id),
    source_reference TEXT NOT NULL,
    approved INTEGER NOT NULL DEFAULT 1 CHECK (approved IN (0, 1))
);

CREATE TABLE IF NOT EXISTS draft_sap_notifications (
    notification_id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL UNIQUE REFERENCES telematics_fault_events(event_id),
    equipment_id TEXT NOT NULL REFERENCES equipment(equipment_id),
    fault_code TEXT NOT NULL,
    priority TEXT NOT NULL,
    summary TEXT NOT NULL,
    part_id TEXT,
    part_quantity INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK (status IN ('DRAFT', 'REJECTED')),
    approved_by TEXT NOT NULL,
    approval_reason TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    arguments_json TEXT NOT NULL,
    result_json TEXT NOT NULL
);
"""


SEED_DATA: dict[str, list[tuple[Any, ...]]] = {
    "equipment": [
        ("TMH-T104", "Toyota", "8FBE20", "MOCK-TMH-000104", "Columbus Demo Warehouse", "Demo Dealer - Midwest", "Active", "2024-03-15"),
        ("RAY-R220", "Raymond", "8210 Pallet Truck", "MOCK-RAY-000220", "Greene Demo Distribution Center", "Demo Raymond Support Center - East", "Active", "2023-11-02"),
        ("TMH-T109", "Toyota", "Core Electric Demo", "MOCK-TMH-000109", "Muscatine Demo Plant", "Demo Dealer - Midwest", "Active", "2025-01-20"),
        ("TMH-T105", "Toyota", "8FBE20", "MOCK-TMH-000105", "Columbus Demo Warehouse", "Demo Dealer - Midwest", "Active", "2024-06-03"),
        ("RAY-R222", "Raymond", "8210 Pallet Truck", "MOCK-RAY-000222", "Greene Demo Distribution Center", "Demo Raymond Support Center - East", "Active", "2023-09-14"),
        ("RAY-R221", "Raymond", "8210 Pallet Truck", "MOCK-RAY-000221", "Muscatine Demo Center", "Demo Raymond Support Center - Midwest", "Active", "2024-02-12"),
        ("TMH-HD01", "Toyota", "Core Electric Demo HD", "MOCK-TMH-HD-0001", "East Chicago Demo Facility", "TMH Heavy Duty Demo Center", "Active", "2024-04-22"),
        ("TMH-HD02", "Toyota", "Core Electric Demo HD", "MOCK-TMH-HD-0002", "East Chicago Demo Facility", "TMH Heavy Duty Demo Center", "Active", "2024-05-09"),
        ("TMH-KN01", "Toyota", "8FBE20", "MOCK-TMH-KN-0001", "Brantford Demo Location", "Konstant Demo Service Partner", "Active", "2024-01-18"),
    ],
    "telematics_fault_events": [
        ("EVT-TMH-1001", "TMH-T104", "MyInsights", "TMH-MOCK-101", "Hydraulic temperature alert; inspect per approved service procedure.", "Medium", "2026-12-01T08:42:00Z", "OPEN"),
        ("EVT-RAY-2001", "RAY-R220", "iWAREHOUSE", "RAY-MOCK-205", "Drive-wheel temperature alert; service review recommended.", "High", "2026-12-01T09:05:00Z", "OPEN"),
        ("EVT-TMH-1002", "TMH-T109", "MyInsights", "TMH-MOCK-999", "Unrecognized telemetry code for this demo.", "Medium", "2026-12-01T09:17:00Z", "OPEN"),
        ("EVT-TMH-1101", "TMH-T104", "MyInsights", "TMH-MOCK-101", "Repeat hydraulic temperature alert; compare with prior demo service history.", "High", "2026-12-03T08:16:00Z", "OPEN"),
        ("EVT-TMH-1102", "TMH-T105", "MyInsights", "TMH-DEMO-102", "Synthetic report is missing technician notes and operating hours.", "Low", "2026-12-03T08:32:00Z", "OPEN"),
        ("EVT-RAY-2101", "RAY-R222", "iWAREHOUSE", "RAY-DEMO-999", "Synthetic, unrecognized Raymond demo fault code.", "High", "2026-12-03T08:45:00Z", "OPEN"),
        ("EVT-RAY-2102", "RAY-R220", "iWAREHOUSE", "RAY-MOCK-205", "Closed demo event retained for status-history display.", "Low", "2026-12-02T16:20:00Z", "CLOSED"),
        ("EVT-RAY-3101", "RAY-R221", "iWAREHOUSE", "RAY-DEMO-301", "Synthetic drive-system service alert; report fields are complete.", "Medium", "2026-12-03T09:02:00Z", "OPEN"),
        ("EVT-RAY-3102", "RAY-R221", "iWAREHOUSE", "RAY-DEMO-999", "Synthetic, unrecognized Raymond demo fault code.", "High", "2026-12-03T09:14:00Z", "OPEN"),
        ("EVT-HD-4101", "TMH-HD01", "MyInsights", "TMH-DEMO-401", "Synthetic heavy-duty service alert awaiting technician review.", "High", "2026-12-03T09:23:00Z", "OPEN"),
        ("EVT-HD-4102", "TMH-HD02", "MyInsights", "TMH-DEMO-999", "Closed demo event with incomplete report details.", "Low", "2026-12-02T12:40:00Z", "CLOSED"),
        ("EVT-KN-5101", "TMH-KN01", "MyInsights", "TMH-DEMO-501", "Synthetic service alert at the Konstant demo location.", "Medium", "2026-12-03T09:31:00Z", "OPEN"),
        ("EVT-KN-5102", "TMH-KN01", "MyInsights", "TMH-DEMO-502", "Synthetic follow-up alert at the Konstant demo location.", "Low", "2026-12-03T09:46:00Z", "OPEN"),
    ],
    "fault_report_details": [
        ("EVT-TMH-1001", FAULT_LOCATIONS[0], "Complete", "", "Complete synthetic report; relevant prior service history is available."),
        ("EVT-RAY-2001", FAULT_LOCATIONS[1], "Complete", "", "Mock part is unavailable at this site; source the part and review."),
        ("EVT-TMH-1101", FAULT_LOCATIONS[0], "Needs Review", "Technician confirmation", "Repeat fault; compare with the prior demo service entry."),
        ("EVT-TMH-1102", FAULT_LOCATIONS[0], "Missing Information", "Technician notes; operating hours", "Request the missing report details before drafting service."),
        ("EVT-RAY-2101", FAULT_LOCATIONS[1], "Complete", "", "Unknown synthetic code; escalate without inferring repair guidance."),
        ("EVT-RAY-2102", FAULT_LOCATIONS[1], "Needs Review", "Close-out note", "Closed demonstration record."),
        ("EVT-RAY-3101", FAULT_LOCATIONS[2], "Complete", "", "Complete synthetic report with mock approved demo guidance."),
        ("EVT-RAY-3102", FAULT_LOCATIONS[2], "Complete", "", "Unknown synthetic code; escalate without inferring repair guidance."),
        ("EVT-HD-4101", FAULT_LOCATIONS[3], "Needs Review", "Technician confirmation", "Prompt review required; no safety status is inferred."),
        ("EVT-HD-4102", FAULT_LOCATIONS[3], "Missing Information", "Operator notes; attachment", "Closed demonstration record with incomplete details."),
        ("EVT-KN-5101", FAULT_LOCATIONS[4], "Complete", "", "Unknown synthetic code; escalate without inferring repair guidance."),
        ("EVT-KN-5102", FAULT_LOCATIONS[4], "Complete", "", "Synthetic event; no OEM fault-code mapping is claimed."),
    ],
    "service_history": [
        ("HIST-001", "TMH-T104", "2026-10-18", "Scheduled inspection completed; no open follow-up.", "Demo Technician A", "Completed"),
        ("HIST-002", "TMH-T104", "2026-08-06", "Battery and connector inspection recorded.", "Demo Technician B", "Completed"),
        ("HIST-003", "RAY-R220", "2026-09-22", "Routine pallet-truck inspection completed.", "Demo Technician C", "Completed"),
        ("HIST-004", "TMH-T109", "2026-11-11", "Commissioning inspection recorded.", "Demo Technician A", "Completed"),
        ("HIST-005", "TMH-T104", "2026-11-18", "Prior demo service report for TMH-MOCK-101; history reference only, not repair guidance.", "Demo Technician B", "Completed"),
    ],
    "parts_inventory": [
        ("TMH-FILTER-01", "Toyota", "Mock hydraulic service kit", "Columbus Demo Warehouse", 8, "2026-12-01T08:00:00Z"),
        ("RAY-WHEEL-02", "Raymond", "Mock drive-wheel service kit", "Greene Demo Distribution Center", 0, "2026-12-01T08:00:00Z"),
        ("RAY-DEMO-KIT-01", "Raymond", "Synthetic demo service kit", "Muscatine Demo Center", 4, "2026-12-03T08:00:00Z"),
        ("TMH-DEMO-KIT-01", "Toyota", "Synthetic demo service kit", "East Chicago Demo Facility", 2, "2026-12-03T08:00:00Z"),
    ],
    "approved_fault_guidance": [
        ("TMH-MOCK-101", "Toyota", "Hydraulic temperature alert", "Use the approved site safety process and route the truck to a qualified service technician for inspection. This demo does not provide operating or repair instructions.", "TMH-FILTER-01", "MOCK-SOP-TMH-101 v1.0", 1),
        ("RAY-MOCK-205", "Raymond", "Drive-wheel temperature alert", "Use the approved site safety process and route the truck to a qualified service technician for inspection. This demo does not provide operating or repair instructions.", "RAY-WHEEL-02", "MOCK-SOP-RAY-205 v1.0", 1),
        ("RAY-DEMO-301", "Raymond", "Synthetic drive-system service alert", "DEMO GUIDANCE ONLY: follow approved site procedures and route the case to a qualified technician. No operating or repair instructions are provided.", "RAY-DEMO-KIT-01", "SYNTHETIC DEMO REFERENCE — NOT OEM GUIDANCE", 1),
        ("TMH-DEMO-401", "Toyota", "Synthetic heavy-duty service alert", "DEMO GUIDANCE ONLY: follow approved site procedures and route the case to a qualified technician. No operating or repair instructions are provided.", "TMH-DEMO-KIT-01", "SYNTHETIC DEMO REFERENCE — NOT OEM GUIDANCE", 1),
    ],
}


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """Yield a row-enabled connection and always close it after use."""
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database(reset: bool = False) -> None:
    """Create schema and idempotently seed fictional demo records."""
    if reset and DB_PATH.exists():
        DB_PATH.unlink()
    with get_connection() as connection:
        connection.executescript(SCHEMA)
        for table, rows in SEED_DATA.items():
            columns = len(rows[0])
            placeholders = ",".join("?" for _ in range(columns))
            connection.executemany(
                f"INSERT OR IGNORE INTO {table} VALUES ({placeholders})", rows
            )


def fetch_one(sql: str, parameters: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    """Read one row. Callers must use fixed SELECT statements, never user SQL."""
    with get_connection() as connection:
        row = connection.execute(sql, parameters).fetchone()
    return dict(row) if row else None


def fetch_all(sql: str, parameters: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    """Read rows from a fixed SELECT statement."""
    with get_connection() as connection:
        rows = connection.execute(sql, parameters).fetchall()
    return [dict(row) for row in rows]


def write_audit(
    actor: str,
    action: str,
    tool_name: str,
    arguments: dict[str, Any],
    result: dict[str, Any],
) -> None:
    """Persist a structured audit record; write access stays in this module."""
    with get_connection() as connection:
        connection.execute(
            """INSERT INTO audit_log
               (timestamp, actor, action, tool_name, arguments_json, result_json)
               VALUES (datetime('now'), ?, ?, ?, ?, ?)""",
            (
                actor or "system",
                action,
                tool_name,
                json.dumps(arguments, sort_keys=True, default=str),
                json.dumps(result, sort_keys=True, default=str),
            ),
        )


def list_table(table_name: str, limit: int = 100) -> list[dict[str, Any]]:
    """Read-only table viewer with an allowlist; does not accept arbitrary SQL."""
    allowed = {
        "equipment",
        "telematics_fault_events",
        "fault_report_details",
        "service_history",
        "parts_inventory",
        "approved_fault_guidance",
        "draft_sap_notifications",
        "audit_log",
    }
    if table_name not in allowed:
        raise ValueError("Table is not available in the demo viewer.")
    return fetch_all(f'SELECT * FROM "{table_name}" ORDER BY 1 LIMIT ?', (limit,))


def get_fault_dashboard(site_name: str | None = None) -> list[dict[str, Any]]:
    """Return synthetic faults with equipment and report-completeness details."""
    return fetch_all(
        """SELECT f.event_id, f.fault_code, f.description, f.severity, f.event_time,
                  f.status, f.source_system, e.equipment_id, e.brand, e.model, e.dealer,
                  d.site_name, d.completeness_status, d.missing_fields, d.review_note
           FROM telematics_fault_events AS f
           JOIN equipment AS e ON e.equipment_id = f.equipment_id
           JOIN fault_report_details AS d ON d.event_id = f.event_id
           WHERE (? IS NULL OR d.site_name = ?)
           ORDER BY CASE f.status WHEN 'OPEN' THEN 0 ELSE 1 END,
                    CASE f.severity WHEN 'High' THEN 0 WHEN 'Medium' THEN 1 ELSE 2 END,
                    f.event_time DESC""",
        (site_name, site_name),
    )


def close_fault_event(event_id: str) -> bool:
    """Mark an open mock event closed after a human review."""
    with get_connection() as connection:
        cursor = connection.execute(
            "UPDATE telematics_fault_events SET status = 'CLOSED' WHERE event_id = ?",
            (event_id,),
        )
    return cursor.rowcount == 1


def insert_draft_notification(payload: dict[str, Any]) -> dict[str, Any]:
    """Create a mock draft transaction after server-side human approval checks."""
    with get_connection() as connection:
        existing = connection.execute(
            "SELECT * FROM draft_sap_notifications WHERE event_id = ?",
            (payload["event_id"],),
        ).fetchone()
        if existing:
            return {**dict(existing), "duplicate_prevented": True}

        next_number = connection.execute(
            "SELECT COUNT(*) + 1 AS n FROM draft_sap_notifications"
        ).fetchone()["n"]
        notification_id = f"SN-MOCK-{next_number:05d}"
        connection.execute(
            """INSERT INTO draft_sap_notifications
               (notification_id, event_id, equipment_id, fault_code, priority, summary,
                part_id, part_quantity, status, approved_by, approval_reason, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'DRAFT', ?, ?, datetime('now'))""",
            (
                notification_id,
                payload["event_id"],
                payload["equipment_id"],
                payload["fault_code"],
                payload["priority"],
                payload["summary"],
                payload.get("part_id"),
                payload.get("part_quantity", 0),
                payload["approved_by"],
                payload["approval_reason"],
            ),
        )
        row = connection.execute(
            "SELECT * FROM draft_sap_notifications WHERE notification_id = ?",
            (notification_id,),
        ).fetchone()
    return dict(row)

