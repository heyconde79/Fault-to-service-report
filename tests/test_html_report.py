from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from html_report import (
    RECOMMENDATION_PRIORITIES,
    render_html_report,
    render_recommendation_brief,
    write_html_report,
    write_recommendation_brief,
)


class HtmlReportTests(unittest.TestCase):
    def test_report_is_standalone_and_escapes_workflow_values(self) -> None:
        workflow = {
            "status": "ready_for_approval",
            "message": "Review <script>alert('x')</script>",
            "fault": {"event_id": "EVT-1", "severity": "High"},
            "equipment": {"brand": "Toyota", "equipment_id": "TMH-1"},
            "trace": [
                {
                    "tool": "get_open_fault",
                    "arguments": {"event_id": "EVT-1"},
                    "result": {"ok": True},
                }
            ],
        }

        report = render_html_report(workflow)

        self.assertIn("<!doctype html>", report)
        self.assertIn("Ready for human approval", report)
        self.assertIn("&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt;", report)
        self.assertNotIn("<script>alert", report)
        self.assertIn("get_open_fault", report)

    def test_write_report_creates_output_directory_and_html_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "output"
            report_path = write_html_report({"status": "blocked"}, output_dir=output_dir)

            self.assertEqual(report_path, output_dir / "workflow_report.html")
            self.assertTrue(report_path.is_file())
            self.assertIn("Telematics Faults &amp; Service", report_path.read_text(encoding="utf-8"))

    def test_dashboard_report_includes_site_metrics_charts_and_fault_rows(self) -> None:
        workflow = {
            "status": "ready_for_approval",
            "fault": {"event_id": "EVT-1", "severity": "High"},
        }
        faults = [
            {
                "event_id": "EVT-1",
                "fault_code": "DEMO-HY-01",
                "description": "Synthetic hydraulic warning",
                "brand": "Raymond",
                "model": "DEMO-4000",
                "equipment_id": "ASSET-1",
                "site_name": "Raymond — Muscatine, Iowa",
                "event_time": "2026-03-10T10:30:00Z",
                "severity": "High",
                "completeness_status": "Needs Review",
                "missing_fields": "battery_voltage",
                "status": "OPEN",
            },
            {
                "event_id": "EVT-2",
                "fault_code": "DEMO-UNK-99",
                "description": "Unknown synthetic fault",
                "brand": "Raymond",
                "model": "DEMO-4000",
                "equipment_id": "ASSET-2",
                "site_name": "Raymond — Muscatine, Iowa",
                "event_time": "2026-03-10T09:30:00Z",
                "severity": "Low",
                "completeness_status": "Complete",
                "status": "CLOSED",
            },
        ]

        report = render_html_report(
            workflow,
            dashboard_faults=faults,
            dashboard_site="Raymond — Muscatine, Iowa",
        )

        self.assertIn("Site filter: <strong>Raymond — Muscatine, Iowa</strong>", report)
        self.assertIn("High-severity open faults</div><div class=\"value\">1", report)
        self.assertIn("Open report completeness", report)
        self.assertIn("DEMO-HY-01", report)
        self.assertIn("battery_voltage", report)
        self.assertIn("Closed", report)
        self.assertIn("Unknown codes require review", report)

    def test_dashboard_report_handles_empty_fault_list(self) -> None:
        report = render_html_report(
            {"status": "blocked"},
            dashboard_faults=[],
            dashboard_site="Konstant — Brantford, Ontario, Canada",
        )

        self.assertIn("No mock faults found for this location.", report)
        self.assertIn("No open faults in this category.", report)
        self.assertIn("Konstant — Brantford, Ontario, Canada", report)

    def test_recommendation_brief_preserves_priority_order_and_decision_boundaries(self) -> None:
        brief = render_recommendation_brief()
        titles = [priority["title"] for priority in RECOMMENDATION_PRIORITIES]

        self.assertEqual(len(titles), 3)
        self.assertLess(brief.index(titles[0]), brief.index(titles[1]))
        self.assertLess(brief.index(titles[1]), brief.index(titles[2]))
        self.assertIn("authorized planner", brief)
        self.assertIn("Squid AI", brief)
        self.assertIn("Lost sales due to availability", brief)
        self.assertIn("distinct customer-service opportunity", brief)

    def test_write_recommendation_brief_creates_standalone_html(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "output"
            brief_path = write_recommendation_brief(output_dir=output_dir)

            self.assertEqual(brief_path.name, "recommendation_priorities.html")
            self.assertTrue(brief_path.is_file())
            self.assertIn("Lead with product availability", brief_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
