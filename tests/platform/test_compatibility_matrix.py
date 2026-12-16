"""Selected version-product coverage and conservative verdicts."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import unittest

from engineering.platform.interoperability import DIMENSIONS, compatibility_matrix


class CompatibilityMatrixTests(unittest.TestCase):
    def report(self, evidence=(), **overrides):
        args = dict(runtime_versions=("r1", "r2"), data_versions=("d1", "d2"),
                    peer_versions=("p1", "p2"), configuration="selected",
                    evidence=evidence)
        if evidence:
            args["expected_sha256"] = hashlib.sha256(json.dumps(
                evidence, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        args.update(overrides)
        return compatibility_matrix(**args)["report"]

    def entry(self, runtime="r1", **changes):
        dimensions = {d: dict(applicability="APPLICABLE", verdict="PASS",
                              evidence_id="a" * 64, reason="Fixture record")
                      for d in DIMENSIONS}
        return dict(runtime_version=runtime, data_version="d1", peer_version="p1",
                    configuration="selected", dimensions=dimensions, **changes)

    def test_complete_product_and_missing_cells(self):
        report = self.report((self.entry(),))
        self.assertEqual(len(report["cells"]), 8)
        self.assertEqual(report["cells"][0]["aggregate"], "PASS")
        self.assertEqual(report["cells"][1]["aggregate"], "NOT RUN")
        self.assertEqual(report["aggregate"], "NOT RUN")
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_runtime_failure_and_unverified_target_not_hidden(self):
        entry = self.entry()
        entry["dimensions"]["binary"]["verdict"] = "FAIL"
        entry["dimensions"]["target_behavior"]["verdict"] = "NOT RUN"
        report = self.report((entry,))
        cell = report["cells"][0]
        self.assertEqual(cell["dimensions"]["data_semantics"]["verdict"], "PASS")
        self.assertEqual(cell["dimensions"]["binary"]["verdict"], "FAIL")
        self.assertEqual(cell["dimensions"]["target_behavior"]["verdict"], "NOT RUN")
        self.assertEqual(report["aggregate"], "FAIL")

    def test_unknown_fields_and_no_applicable_dimensions(self):
        entry = self.entry()
        entry["dimensions"]["data_semantics"]["verdict"] = "BLOCKED"
        self.assertEqual(self.report((entry,))["aggregate"], "BLOCKED")
        for row in entry["dimensions"].values():
            row.update(applicability="NOT_APPLICABLE", verdict="NOT APPLICABLE")
        report = self.report((entry,), runtime_versions=("r1",),
                             data_versions=("d1",), peer_versions=("p1",))
        self.assertEqual(report["aggregate"], "NOT APPLICABLE")

    def test_scope_and_pin_rejection(self):
        for entries in ((self.entry("other"),), (self.entry(), self.entry())):
            with self.assertRaises(ValueError):
                self.report(entries)
        with self.assertRaises(ValueError):
            self.report((self.entry(),), expected_sha256="b" * 64)
        with self.assertRaises(ValueError):
            self.report(runtime_versions=("r1", "r1"))
        with self.assertRaises(ValueError):
            self.report(runtime_versions=("r1",) * 17)

    def test_pass_requires_evidence_in_every_applicable_cell(self):
        self.assertEqual(self.report((self.entry(),), runtime_versions=("r1",),
                                    data_versions=("d1",), peer_versions=("p1",))
                         ["aggregate"], "PASS")


if __name__ == "__main__":
    unittest.main()
