from __future__ import annotations

import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import agent
from database import FAULT_LOCATIONS
from mcp_server import DraftServiceRequestInput
from pydantic import ValidationError


class WorkflowIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "workflow.db"
        self.previous_db_path = os.environ.get("TMHNA_DB_PATH")
        os.environ["TMHNA_DB_PATH"] = str(self.db_path)

    def tearDown(self) -> None:
        if self.previous_db_path is None:
            os.environ.pop("TMHNA_DB_PATH", None)
        else:
            os.environ["TMHNA_DB_PATH"] = self.previous_db_path
        self.temp_dir.cleanup()

    def _query(self, sql: str, parameters: tuple[object, ...] = ()) -> list[tuple]:
        with closing(sqlite3.connect(self.db_path)) as connection:
            return connection.execute(sql, parameters).fetchall()

    def test_scenarios_and_human_approval_gate(self) -> None:
        ready = agent.run_scenario("EVT-TMH-1001")
        shortage = agent.run_scenario("EVT-RAY-2001")
        unknown = agent.run_scenario("EVT-TMH-1002")
        known_raymond = agent.run_scenario("EVT-RAY-3101")
        unknown_raymond = agent.run_scenario("EVT-RAY-3102")

        self.assertEqual(ready["status"], "ready_for_approval")
        self.assertIsNotNone(ready["draft_payload"])
        self.assertEqual(shortage["status"], "manual_review")
        self.assertIsNone(shortage["draft_payload"])
        self.assertEqual(unknown["status"], "blocked")
        self.assertIsNone(unknown["draft_payload"])
        self.assertEqual(known_raymond["status"], "ready_for_approval")
        self.assertEqual(unknown_raymond["status"], "blocked")
        self.assertEqual(self._query("SELECT COUNT(*) FROM draft_sap_notifications")[0][0], 0)

        approved = agent.approve_draft(
            ready["draft_payload"], "Demo Approver", "Reviewed the fictional service evidence"
        )
        self.assertTrue(approved["result"]["ok"])
        self.assertEqual(
            approved["result"]["mock_sap_draft"]["notification_id"], "SN-MOCK-00001"
        )
        self.assertEqual(self._query("SELECT COUNT(*) FROM draft_sap_notifications")[0][0], 1)

    def test_dashboard_covers_all_sites_and_seed_is_idempotent(self) -> None:
        first = agent.get_fault_dashboard()
        initial_fault_count = self._query(
            "SELECT COUNT(*) FROM telematics_fault_events"
        )[0][0]
        second = agent.get_fault_dashboard()

        self.assertTrue(first["ok"])
        self.assertEqual(len(first["faults"]), 12)
        self.assertEqual(len(second["faults"]), 12)
        self.assertEqual(
            {fault["site_name"] for fault in first["faults"]}, set(FAULT_LOCATIONS)
        )
        self.assertEqual(
            {fault["completeness_status"] for fault in first["faults"]},
            {"Complete", "Needs Review", "Missing Information"},
        )
        self.assertEqual(
            {fault["status"] for fault in first["faults"]}, {"OPEN", "CLOSED"}
        )
        open_faults = [
            fault for fault in first["faults"] if fault["status"] == "OPEN"
        ]
        self.assertEqual(len(open_faults), 10)
        self.assertEqual(
            {
                severity: sum(fault["severity"] == severity for fault in open_faults)
                for severity in ("High", "Medium", "Low")
            },
            {"High": 5, "Medium": 3, "Low": 2},
        )
        self.assertEqual(
            {
                category: sum(
                    fault["completeness_status"] == category for fault in open_faults
                )
                for category in ("Complete", "Needs Review", "Missing Information")
            },
            {"Complete": 7, "Needs Review": 2, "Missing Information": 1},
        )
        self.assertEqual(
            self._query("SELECT COUNT(*) FROM telematics_fault_events")[0][0],
            initial_fault_count,
        )

        columbus = agent.get_fault_dashboard(FAULT_LOCATIONS[0])
        self.assertTrue(columbus["faults"])
        self.assertEqual(
            {fault["site_name"] for fault in columbus["faults"]},
            {FAULT_LOCATIONS[0]},
        )

    def test_incomplete_report_cannot_stage_or_approve_a_draft(self) -> None:
        workflow = agent.run_scenario("EVT-TMH-1101")

        self.assertEqual(workflow["status"], "manual_review")
        self.assertIn("prior", " ".join(
            entry["summary"] for entry in workflow["service_history"]
        ).casefold())
        self.assertIsNone(workflow["draft_payload"])

        attempted_bypass = agent.approve_draft(
            {
                "event_id": "EVT-TMH-1101",
                "equipment_id": "TMH-T104",
                "fault_code": "TMH-MOCK-101",
                "priority": "HIGH",
                "summary": "Attempt to bypass incomplete report review",
                "part_id": "TMH-FILTER-01",
                "part_quantity": 1,
            },
            "Demo Approver",
            "Testing the server-side report completeness gate",
        )
        self.assertFalse(attempted_bypass["result"]["ok"])
        self.assertIn("technician review", attempted_bypass["result"]["error"])
        self.assertEqual(self._query("SELECT COUNT(*) FROM draft_sap_notifications")[0][0], 0)

    def test_draft_input_requires_explicit_human_approval(self) -> None:
        with self.assertRaises(ValidationError):
            DraftServiceRequestInput.model_validate(
                {
                    "event_id": "EVT-TMH-1001",
                    "equipment_id": "TMH-T104",
                    "fault_code": "TMH-MOCK-101",
                    "priority": "MEDIUM",
                    "summary": "Attempt to create a draft without approval",
                    "approved_by": "Demo Approver",
                    "approval_reason": "Testing the approval gate",
                    "human_approved": False,
                }
            )

    def test_server_rejects_unknown_fault_even_if_client_claims_approval(self) -> None:
        rejected = agent.approve_draft(
            {
                "event_id": "EVT-TMH-1002",
                "equipment_id": "TMH-T109",
                "fault_code": "TMH-MOCK-999",
                "priority": "MEDIUM",
                "summary": "Unknown fault must not create a service draft",
                "part_id": None,
                "part_quantity": 0,
            },
            "Demo Approver",
            "Testing server-side approved-fault validation",
        )
        self.assertFalse(rejected["result"]["ok"])
        self.assertIn("not approved", rejected["result"]["error"])
        self.assertEqual(self._query("SELECT COUNT(*) FROM draft_sap_notifications")[0][0], 0)

    def test_stock_at_another_site_does_not_satisfy_availability(self) -> None:
        workflow = agent.run_scenario("EVT-TMH-1001")
        self.assertEqual(workflow["status"], "ready_for_approval")
        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.execute(
                "UPDATE parts_inventory SET location = ?, available_quantity = ? WHERE part_id = ?",
                ("Different Demo Site", 8, "TMH-FILTER-01"),
            )
            connection.commit()

        unavailable = agent.run_scenario("EVT-TMH-1001")
        self.assertEqual(unavailable["status"], "manual_review")
        self.assertIsNone(unavailable["draft_payload"])

        payload = {
            **workflow["draft_payload"],
        }
        rejected = agent.approve_draft(
            payload, "Demo Approver", "Attempted approval with stock at another site"
        )
        self.assertFalse(rejected["result"]["ok"])
        self.assertEqual(self._query("SELECT COUNT(*) FROM draft_sap_notifications")[0][0], 0)

    def test_human_review_can_close_event_without_creating_draft(self) -> None:
        workflow = agent.run_scenario("EVT-TMH-1002")
        self.assertEqual(workflow["status"], "blocked")

        result = agent.reject_draft(
            "EVT-TMH-1002",
            "Demo Reviewer",
            "Reviewed unknown code; closing this demo event",
            close_event=True,
        )
        self.assertTrue(result["result"]["ok"])
        self.assertEqual(
            self._query(
                "SELECT status FROM telematics_fault_events WHERE event_id = ?",
                ("EVT-TMH-1002",),
            )[0][0],
            "CLOSED",
        )
        self.assertEqual(self._query("SELECT COUNT(*) FROM draft_sap_notifications")[0][0], 0)


if __name__ == "__main__":
    unittest.main()
