# SPDX-License-Identifier: Apache-2.0
import json
import unittest
from unittest.mock import patch
from engineering.platform.platform_dashboard import build_dashboard, render_dashboard


class PlatformDashboardTests(unittest.TestCase):
    def test_scoped_report_and_html(self):
        status = json.dumps([2, "id", "StatusNotification", {"connectorId": 1,
                             "errorCode": "NoError", "status": "Available"}]).encode()
        position = "$GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W*6A"
        with patch("engineering.platform.platform_dashboard.build_report",
                   return_value={"oci": {"runtime": "NOT RUN"}, "inventory": {"name": "<script>"}}):
            report = build_dashboard("unused", "unused", status, position)
        self.assertEqual(len(report["work_packages"]), 8)
        self.assertEqual(report["work_packages"]["WP42"]["results"][0]["active_revision"], 1)
        self.assertEqual(report["acceptance"], "NOT RUN")
        html = render_dashboard(report)
        self.assertEqual(html.count("<details>"), 8)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)

if __name__ == "__main__":
    unittest.main()
