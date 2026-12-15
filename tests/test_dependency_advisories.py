# SPDX-License-Identifier: Apache-2.0
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from engineering.tooling.dependencies.check_python_advisories import (
    assess, inventory, main, query)

class DependencyAdvisoryTests(unittest.TestCase):
    def test_exact_package_query_and_status(self):
        with patch("engineering.tooling.dependencies.check_python_advisories.urlopen", return_value=io.BytesIO(b'{"results":[{},{"vulns":[{"id":"OSV-TEST"}]}]}')) as mocked:
            result = query([("demo", "1.2"), ("other", "2")])
        self.assertEqual(result[0]["advisories"], "none-reported")
        self.assertEqual(result[1]["advisory_ids"], ["OSV-TEST"])
        # OSV querybatch carries no PyPI support or EOL signal, so none is claimed.
        self.assertEqual(result[0]["support"], "NOT ESTABLISHED")
        self.assertEqual(json.loads(mocked.call_args.args[0].data)["queries"][0]["version"], "1.2")

    def test_incomplete_response_held(self):
        for response in (b'{"results":[]}', b'{"results":[{"next_page_token":"next"}]}'):
            with patch("engineering.tooling.dependencies.check_python_advisories.urlopen", return_value=io.BytesIO(response)):
                with self.assertRaises(ValueError):
                    query([("demo", "1")])

    def test_assess_names_the_advisory_bearing_components(self):
        self.assertEqual(assess([]), ("NO_ADVISORIES_REPORTED", []))
        self.assertEqual(assess([{"name": "clean", "advisory_ids": []}]),
                         ("NO_ADVISORIES_REPORTED", []))
        status, flagged = assess([{"name": "pillow", "advisory_ids": ["GHSA-1"]},
                                  {"name": "clean", "advisory_ids": []},
                                  {"name": "another", "advisory_ids": ["GHSA-2"]}])
        self.assertEqual(status, "ADVISORIES_REPORTED")
        self.assertEqual(flagged, ["another", "pillow"])

    # inventory() reads whatever the interpreter has installed, so it is pinned here.
    # A build in the same checkout drops an egg-info beside the installed distribution,
    # which the tool refuses as a duplicate; that refusal belongs to
    # test_inventory_refuses_an_ambiguous_environment, not to the exit-code assertions.
    AMBIENT = [("clean", "1"), ("pillow", "1")]

    def run_main(self, components, flags=()):
        with tempfile.TemporaryDirectory() as holder:
            out = Path(holder) / "report.json"
            argv = sys.argv
            sys.argv = ["check_python_advisories", *flags, "--out", str(out)]
            try:
                installed = "engineering.tooling.dependencies.check_python_advisories.inventory"
                with patch("engineering.tooling.dependencies.check_python_advisories.query",
                           return_value=components), patch(installed, return_value=self.AMBIENT):
                    code = main()
                return code, json.loads(out.read_text(encoding="utf-8"))
            finally:
                sys.argv = argv

    def test_strict_discriminates_on_advisories(self):
        clean = [{"name": "clean", "version": "1", "advisory_ids": [],
                  "advisories": "none-reported", "support": "NOT ESTABLISHED"}]
        flagged = [{"name": "pillow", "version": "1", "advisory_ids": ["GHSA-1"],
                    "advisories": "open", "support": "NOT ESTABLISHED"}]
        code, report = self.run_main(clean)
        self.assertEqual((code, report["status"]), (0, "NO_ADVISORIES_REPORTED"))
        self.assertEqual(report["components_with_advisories"], [])
        code, report = self.run_main(flagged)
        # A non-strict run records the finding; it does not decide acceptance.
        self.assertEqual((code, report["status"]), (0, "ADVISORIES_REPORTED"))
        self.assertEqual(report["components_with_advisories"], ["pillow"])
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["support_status"], "NOT ESTABLISHED")
        # Strict holds on an actual advisory and passes without one, so it discriminates.
        self.assertEqual(self.run_main(clean, ["--strict"])[0], 0)
        self.assertEqual(self.run_main(flagged, ["--strict"])[0], 1)

    def test_inventory_refuses_an_ambiguous_environment(self):
        """The strictness the pinned ambient inventory stands in for stays under test."""
        class Dist:
            def __init__(self, name, version):
                self.metadata = {"Name": name}
                self.version = version

        cases = (
            ([Dist("pillow", "1"), Dist("Pillow", "2")], "duplicate distribution"),
            ([Dist("pillow", "1"), Dist(None, "2")], "unidentified distribution"),
            ([], "empty installed inventory"),
        )
        for dists, expected in cases:
            with self.subTest(case=expected):
                with patch("engineering.tooling.dependencies.check_python_advisories.md.distributions",
                           return_value=dists):
                    with self.assertRaisesRegex(ValueError, expected):
                        inventory()
        with patch("engineering.tooling.dependencies.check_python_advisories.md.distributions",
                   return_value=[Dist("Pillow", "1"), Dist("demo-lib", "2")]):
            self.assertEqual(inventory(), [("demo-lib", "2"), ("pillow", "1")])

    def test_query_failure_holds_in_both_modes(self):
        for flags in ([], ["--strict"]):
            with tempfile.TemporaryDirectory() as holder:
                out = Path(holder) / "report.json"
                argv = sys.argv
                sys.argv = ["check_python_advisories", *flags, "--out", str(out)]
                try:
                    with patch("engineering.tooling.dependencies.check_python_advisories.inventory",
                               side_effect=ValueError("empty installed inventory")):
                        self.assertEqual(main(), 1)
                finally:
                    sys.argv = argv
                report = json.loads(out.read_text(encoding="utf-8"))
                self.assertEqual(report["status"], "HOLD")
                self.assertEqual(report["error"], "empty installed inventory")


if __name__ == "__main__":
    unittest.main()
