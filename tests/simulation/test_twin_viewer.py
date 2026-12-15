"""Offline 3D replay projection and browser smoke check."""
# SPDX-License-Identifier: Apache-2.0
import json
import shutil
import unittest

from engineering.simulation.closed_loop_scenario import SCHEMA
from engineering.simulation.twin_viewer import functional_viewer

SCENARIO = {"schema": SCHEMA, "seed": 42, "steps": 4, "initial_speed_mm_s": 1000,
            "targets_mm_s": [3000, 3000, 3000, 0], "sensor_unavailable_steps": [1]}
CHECKS = [{"sequence": 3, "id": "Zarc.Bench.PlantPosition", "unit": "mm", "min": 490, "max": 490}]


@unittest.skipUnless(shutil.which("g++"), "C++ compiler unavailable")
class TwinViewerTests(unittest.TestCase):
    def test_projection(self):
        html, campaign = functional_viewer(SCENARIO, CHECKS)
        data = json.loads(html.split('<script id="payload" type="application/json">', 1)[1].split("</script>", 1)[0])
        self.assertEqual(len(data["observations"]), 5)
        self.assertEqual(data["mode"], "FUNCTIONAL_SIMULATION")
        self.assertEqual(data["metadata"]["campaign_sha256"], campaign["record_sha256"])
        self.assertEqual(len(data["meshes"]), 3)
        self.assertFalse(data["metadata"]["reverse_authority"])

    def test_browser(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("optional Playwright unavailable")
        executable = shutil.which("chromium")
        if not executable:
            self.skipTest("optional Chromium unavailable")
        html, _ = functional_viewer(SCENARIO, CHECKS)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=executable, headless=True,
                                                 args=["--no-sandbox"])
            try:
                page = browser.new_page()
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.set_content(html)
                self.assertGreater(int(page.locator("canvas").get_attribute("data-triangles")), 0)
                first = page.locator("canvas").evaluate("canvas => canvas.toDataURL()")
                page.locator("#frame").fill("4")
                final = page.locator("canvas").evaluate("canvas => canvas.toDataURL()")
                self.assertNotEqual(first, final)
                page.locator("#yaw").fill("-30")
                self.assertNotEqual(final, page.locator("canvas").evaluate("canvas => canvas.toDataURL()"))
                self.assertIn("0.400", page.locator("#status").inner_text())
                self.assertIn("490", page.locator("#details").inner_text())
                self.assertEqual(errors, [])
            finally:
                browser.close()


if __name__ == "__main__":
    unittest.main()
