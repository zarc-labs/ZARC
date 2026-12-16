"""PL-010 exact configuration evidence regression fixtures."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest

from engineering.platform.capability_maturity import digest, reconcile_capabilities


class CapabilityMaturityTests(unittest.TestCase):
    def setUp(self):
        self.identity = dict(family="fixture", board="board-a", board_revision="1",
            profile="core", transport="local", os="zephyr", os_version="fixture",
            toolchain="gcc", toolchain_version="fixture", capability="gpio",
            source_commit="a"*40, configuration_sha256="b"*64, image_sha256="c"*64,
            driver_sha256="d"*64, application_sha256="e"*64)
        self.plan = dict(schema="zarc.capability-plan/1", release="5.0.0",
                         targets=[dict(identity=deepcopy(self.identity),
                                      required_gates=["software", "physical", "independent"])])
        self.evidence = dict(schema="zarc.capability-evidence/1", records=[
            dict(identity=deepcopy(self.identity), gate="software", verdict="PASS",
                 evidence_sha256="f"*64, origin="synthetic")])

    def check(self, **overrides):
        return reconcile_capabilities(self.plan, self.evidence, **{
            "plan_sha256": digest(self.plan), "evidence_sha256": digest(self.evidence),
            **overrides})["record"]

    def test_missing_and_failed_gates_are_held(self):
        result = self.check()
        row = result["rows"][0]
        self.assertEqual(row["open_required_gates"], ["physical", "independent"])
        self.assertEqual(row["gates"]["simulation"]["reported_verdict"], "NOT RUN")
        self.evidence["records"].append(dict(identity=deepcopy(self.identity),
            gate="physical", verdict="FAIL", evidence_sha256="1"*64, origin="fixture"))
        self.assertEqual(self.check()["rows"][0]["gates"]["physical"]["reported_verdict"], "FAIL")
        self.assertEqual(self.check()["result"], "HOLD")

    def test_all_reported_passes_never_authorize_publication(self):
        for gate in ("physical", "independent"):
            self.evidence["records"].append(dict(identity=deepcopy(self.identity),
                gate=gate, verdict="PASS", evidence_sha256="1"*64, origin="fixture"))
        result = self.check()
        self.assertEqual(result["result"], "REPORTED_GATES_PASS")
        self.assertFalse(result["publication_authority"])
        self.assertFalse(result["authority_verified"])
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result, self.check())

    def test_other_board_or_build_cannot_inherit_evidence(self):
        for key, value in (("board_revision", "2"), ("image_sha256", "0"*64),
                           ("driver_sha256", "0"*64), ("application_sha256", "0"*64),
                           ("toolchain_version", "other")):
            with self.subTest(key=key):
                original = self.evidence["records"][0]["identity"][key]
                self.evidence["records"][0]["identity"][key] = value
                with self.assertRaises(ValueError):
                    self.check()
                self.evidence["records"][0]["identity"][key] = original

    def test_distinct_target_retains_open_gates(self):
        other = deepcopy(self.identity)
        other["board"] = "board-b"
        self.plan["targets"].append(dict(identity=other, required_gates=["software"]))
        rows = {r["identity"]["board"]: r for r in self.check()["rows"]}
        self.assertEqual(rows["board-b"]["open_required_gates"], ["software"])
        self.assertEqual(rows["board-b"]["gates"]["software"]["reported_verdict"], "NOT RUN")

    def test_unavailable_cannot_cite_execution(self):
        record = self.evidence["records"][0]
        record["verdict"] = "UNAVAILABLE"
        with self.assertRaises(ValueError):
            self.check()
        record["evidence_sha256"] = None
        self.assertEqual(self.check()["result"], "HOLD")

    def test_pin_and_duplicate_refusal(self):
        with self.assertRaises(ValueError):
            self.check(plan_sha256="0"*64)
        self.evidence["records"].append(deepcopy(self.evidence["records"][0]))
        with self.assertRaises(ValueError):
            self.check()

if __name__ == "__main__":
    unittest.main()
