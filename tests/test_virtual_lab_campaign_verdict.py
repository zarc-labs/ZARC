"""Regression tests for the virtual lab campaign development verdict."""
# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.tooling.verification.virtual_lab_campaign_verdict import require_success


class VirtualLabCampaignVerdictTests(unittest.TestCase):
    def test_exact_selection(self):
        for campaign, selected in (
            ("smoke", ("smoke",)),
            ("vehicle", ("vehicle",)),
            ("peripherals", ("peripherals",)),
            ("ecosystem", ("ecosystem", "synchronized")),
            ("full", ("smoke", "vehicle", "peripherals", "ecosystem", "synchronized")),
        ):
            results = {suite: "success" if suite in selected else "skipped"
                       for suite in ("smoke", "vehicle", "peripherals", "ecosystem", "synchronized")}
            with self.subTest(campaign=campaign):
                require_success(campaign, results)

    def test_selected_suite_must_pass(self):
        results = dict.fromkeys(("smoke", "vehicle", "peripherals", "ecosystem", "synchronized"), "success")
        for suite in results:
            for status in ("failure", "cancelled", "skipped", ""):
                with self.subTest(suite=suite, status=status), self.assertRaises(ValueError):
                    require_success("full", dict(results, **{suite: status}))

    def test_invalid_selection_and_inventory(self):
        results = dict.fromkeys(("smoke", "vehicle", "peripherals", "ecosystem", "synchronized"), "skipped")
        with self.assertRaises(ValueError):
            require_success("unknown", results)
        with self.assertRaises(ValueError):
            require_success("smoke", results)
        results["smoke"] = "success"
        with self.assertRaises(ValueError):
            require_success("smoke", dict(results, vehicle="success"))
        with self.assertRaises(ValueError):
            require_success("smoke", dict(results, extra="skipped"))
        del results["vehicle"]
        with self.assertRaises(ValueError):
            require_success("smoke", results)

if __name__ == "__main__":
    unittest.main()
