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


class ReleaseGateTests(unittest.TestCase):
    """Documented breaking-version decisions gate the release verdict."""

    def matrix(self, verdicts=None):
        from engineering.platform.interoperability import compatibility_matrix
        dimensions = {d: dict(applicability="APPLICABLE",
                              verdict=(verdicts or {}).get(d, "PASS"),
                              evidence_id="a" * 64, reason="Fixture record")
                      for d in DIMENSIONS}
        evidence = (dict(runtime_version="r1", data_version="d1", peer_version="p1",
                         configuration="selected", dimensions=dimensions),)
        pin = hashlib.sha256(json.dumps(evidence, sort_keys=True,
                                        separators=(",", ":")).encode()).hexdigest()
        return compatibility_matrix(runtime_versions=("r1", "r2"), data_versions=("d1",),
                                    peer_versions=("p1",), configuration="selected",
                                    evidence=evidence, expected_sha256=pin)["report"]

    def decision(self, dimension="binary", **changes):
        record = dict(decision_id="DEC-1", runtime_version="r1", data_version="d1",
                      peer_version="p1", configuration="selected", dimension=dimension,
                      classification="BREAKING", remediation="Hold the r1 data pairing.",
                      rationale="Binary dimension fails for the selected pairing.",
                      recorded_by="release-owner")
        record.update(changes)
        return record

    def pin(self, decisions):
        return hashlib.sha256(json.dumps(decisions, sort_keys=True,
                                         separators=(",", ":")).encode()).hexdigest()

    def test_uncovered_blocking_finding_blocks_release(self):
        from engineering.platform.interoperability import release_gate
        report = self.matrix({"binary": "FAIL"})
        gate = release_gate(report, ())
        self.assertEqual(gate["verdict"], "RELEASE_BLOCKED")
        self.assertEqual(gate["uncovered_blocking_findings"],
                         [{"coordinate": {"runtime_version": "r1", "data_version": "d1",
                                          "peer_version": "p1", "configuration": "selected"},
                           "dimension": "binary", "verdict": "FAIL"}])
        self.assertEqual(gate["approval"], "NOT VERIFIED")
        self.assertEqual(gate["acceptance"], "NOT RUN")
        # A BLOCKED dimension is equally uncovered.
        blocked = self.matrix({"data_semantics": "BLOCKED"})
        self.assertEqual(release_gate(blocked, ())["verdict"], "RELEASE_BLOCKED")

    def test_recorded_decision_covers_blocking_finding(self):
        from engineering.platform.interoperability import release_gate
        report = self.matrix({"binary": "FAIL", "target_behavior": "BLOCKED"})
        decisions = (self.decision("binary"),
                     self.decision("target_behavior", decision_id="DEC-2",
                                   classification="API_UPGRADE"))
        gate = release_gate(report, decisions, expected_decisions_sha256=self.pin(decisions))
        self.assertEqual(gate["verdict"], "NO_UNCOVERED_FINDINGS")
        self.assertEqual(len(gate["covered_blocking_findings"]), 2)
        self.assertEqual(gate["uncovered_blocking_findings"], [])
        # Unrun dimensions are coverage gaps, not decisions.
        self.assertEqual(gate["unrun_dimensions"], 5)
        self.assertEqual(gate["deprecation_policy"], "NOT DECLARED")

    def test_decision_record_validation(self):
        from engineering.platform.interoperability import release_gate
        report = self.matrix({"binary": "FAIL"})
        for bad in (self.decision(classification="OTHER"),
                    self.decision(dimension="unknown"),
                    self.decision(runtime_version="r9"),
                    self.decision(remediation=""),
                    self.decision(rationale="  "),
                    self.decision(recorded_by=""),
                    self.decision(extra=1)):
            with self.subTest(bad=str(bad)[:40]):
                with self.assertRaises(ValueError):
                    release_gate(report, (bad,), expected_decisions_sha256=self.pin((bad,)))
        # Duplicate coordinate+dimension refused.
        duplicate = (self.decision("binary"), self.decision("binary", decision_id="DEC-2"))
        with self.assertRaises(ValueError):
            release_gate(report, duplicate, expected_decisions_sha256=self.pin(duplicate))

    def test_decision_inventory_pin_enforced(self):
        from engineering.platform.interoperability import release_gate
        report = self.matrix({"binary": "FAIL"})
        decisions = (self.decision(),)
        with self.assertRaises(ValueError):
            release_gate(report, decisions)
        with self.assertRaises(ValueError):
            release_gate(report, decisions, expected_decisions_sha256="b" * 64)

    def test_policy_designations_and_upgrade_pairs_reported(self):
        from engineering.platform.interoperability import release_gate
        report = self.matrix()
        policy = {"deprecated": {"runtime_versions": ("r2",)},
                  "lts": {"data_versions": ("d1",)}}
        gate = release_gate(report, (), policy=policy)
        self.assertEqual(gate["deprecation_policy"], "DECLARED")
        self.assertEqual(gate["deprecated_versions"], ["r2"])
        self.assertEqual(gate["lts_versions"], ["d1"])
        self.assertEqual(gate["cells_on_deprecated_versions"],
                         [{"runtime_version": "r2", "data_version": "d1",
                           "peer_version": "p1", "configuration": "selected"}])
        self.assertEqual(len(gate["cells_on_lts_versions"]), 2)
        for bad in ({"deprecated": {"runtime_versions": ["r2"]}},
                    {"unknown": {}}, {"lts": {"peer_versions": ("",)}}):
            with self.subTest(policy=bad), self.assertRaises(ValueError):
                release_gate(report, (), policy=bad)


if __name__ == "__main__":
    unittest.main()
