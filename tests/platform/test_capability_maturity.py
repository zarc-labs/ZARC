"""PL-010 exact configuration evidence regression fixtures."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest

from engineering.platform.capability_maturity import (
    build_release_support_statement, digest, reconcile_capabilities)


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


def identity(**overrides):
    base = dict(family="fixture", board="board-a", board_revision="1",
                profile="core", transport="local", os="zephyr", os_version="fixture",
                toolchain="gcc", toolchain_version="fixture", capability="gpio",
                source_commit="a"*40, configuration_sha256="b"*64, image_sha256="c"*64,
                driver_sha256="d"*64, application_sha256="e"*64)
    base.update(overrides)
    return base


class ReleaseSupportStatementTests(unittest.TestCase):
    def statement(self, gates, required=("software",), claims=(), dependencies=(),
                  board="board-a"):
        plan = dict(schema="zarc.capability-plan/1", release="5.0.0",
                    targets=[dict(identity=identity(board=board), required_gates=list(required))])
        evidence = dict(schema="zarc.capability-evidence/1", records=[
            dict(identity=identity(board=board), gate=gate, verdict="PASS",
                 evidence_sha256="f"*64, origin="synthetic") for gate in gates])
        maturity = reconcile_capabilities(plan, evidence, plan_sha256=digest(plan),
                                          evidence_sha256=digest(evidence))
        return build_release_support_statement(
            maturity, {"dependencies": list(dependencies)}, list(claims))

    def claim(self, state, **overrides):
        return dict(partner="SUP-A", identity=identity(**overrides), claimed_state=state)

    def test_states_are_separated_and_excess_claims_refused(self):
        result = self.statement(("software", "simulation"),
                                claims=[self.claim("SIMULATED"),
                                        self.claim("PHYSICALLY_VALIDATED")],
                                dependencies=[dict(id="DEP-001", status="HOLD")])
        self.assertEqual(result["targets"][0]["reported_state"], "SIMULATED")
        self.assertEqual([c["status"] for c in result["claims"]], ["CONSISTENT", "REFUSED"])
        self.assertEqual(result["claims"][1]["reason"], "unsupported claim")
        self.assertEqual(result["refused_claims"], 1)
        self.assertEqual(result["dependency_limitations"], ["DEP-001"])
        self.assertEqual(result["statement_state"], "HOLD")
        self.assertFalse(result["publication_authority"])
        self.assertFalse(result["authority_verified"])
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_full_gate_chain_reaches_independent_state(self):
        result = self.statement(("software", "simulation", "physical", "independent"),
                                claims=[self.claim(state) for state in
                                        ("CANDIDATE", "SIMULATED", "PHYSICALLY_VALIDATED",
                                         "INDEPENDENTLY_QUALIFIED")],
                                dependencies=[dict(id="DEP-002", status="REVIEW_INPUT_PRESENT")])
        self.assertEqual(result["targets"][0]["reported_state"], "INDEPENDENTLY_QUALIFIED")
        self.assertEqual(result["refused_claims"], 0)
        self.assertEqual(result["dependency_limitations"], [])
        self.assertEqual(result["statement_state"], "RECONCILED")
        self.assertEqual(result["evd002_partner_claim_consistency"], "CHECKED")

    def test_held_configuration_refuses_every_claim(self):
        result = self.statement(("software",), required=("software", "physical"),
                                claims=[self.claim("CANDIDATE")])
        self.assertEqual(result["targets"][0]["reported_state"], "HOLD")
        self.assertEqual(result["claims"][0]["reason"], "configuration held open")
        self.assertEqual(result["statement_state"], "HOLD")

    def test_unallocated_configuration_claim_refused(self):
        result = self.statement(("software", "simulation"),
                                claims=[self.claim("SIMULATED", board="board-b")])
        self.assertEqual(result["claims"][0]["reason"], "unallocated configuration")

    def test_stale_pins_and_malformed_inputs_refused(self):
        plan = dict(schema="zarc.capability-plan/1", release="5.0.0",
                    targets=[dict(identity=identity(), required_gates=["software"])])
        evidence = dict(schema="zarc.capability-evidence/1", records=[
            dict(identity=identity(), gate="software", verdict="PASS",
                 evidence_sha256="f"*64, origin="synthetic")])
        maturity = reconcile_capabilities(plan, evidence, plan_sha256=digest(plan),
                                          evidence_sha256=digest(evidence))
        with self.assertRaises(ValueError):
            build_release_support_statement(dict(maturity, record_sha256="0"*64),
                                            {"dependencies": []}, [])
        stale = deepcopy(maturity)
        stale["record"]["release"] = "6.0.0"
        with self.assertRaises(ValueError):
            build_release_support_statement(stale, {"dependencies": []}, [])
        with self.assertRaises(ValueError):
            build_release_support_statement(maturity, {"dependencies": "x"}, [])
        with self.assertRaises(ValueError):
            build_release_support_statement(maturity,
                                            {"dependencies": [dict(id="DEP-001", status="OK")]}, [])
        with self.assertRaises(ValueError):
            build_release_support_statement(maturity, {"dependencies": []},
                                            [dict(partner=" ", identity=identity(),
                                                  claimed_state="CANDIDATE")])
        with self.assertRaises(ValueError):
            build_release_support_statement(maturity, {"dependencies": []},
                                            [self.claim("APPROVED")])

if __name__ == "__main__":
    unittest.main()
