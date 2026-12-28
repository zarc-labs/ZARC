# SPDX-License-Identifier: Apache-2.0
"""The zonal architecture-class register and the placement reviewer enforce the OAIF 6.0.0 clauses.

`governance/enforcement.json` in the pinned release marks OAIF2-085, 086 and 087 `EXTERNAL`, which
means the consumer writes the checker or the clauses go unenforced. These tests are that checker's
own control set. The posture is the point: a green run here describes an architecture, and
`test_a_clean_review_still_grants_nothing` keeps it from becoming a product claim.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from engineering.platform import sdv_classes as SDV  # noqa: E402
from engineering.platform import zonal_placement as ZP  # noqa: E402

HARD_PIN = "examples/embedded_speed.yaml"
SOFT_PIN = "examples/simulator.yaml"


def component(name, cls, substrate, inside=None, profiles=(), pin=HARD_PIN, claim=None,
              reservation="", dependencies=()):
    return {"name": name, "class": cls, "substrate": substrate, "inside": inside,
            "profiles": list(profiles), "pin": pin, "claimed_timing_class": claim,
            "reservation": reservation, "dependencies": list(dependencies)}


def deployment(components, *, connected=True, scope="vehicle"):
    return {"schema": ZP.SCHEMA, "deployment_id": "zonal-can-lin-01", "vehicle_connected": connected,
            "operator_scope": scope, "components": components}


def zone_root(**over):
    base = dict(profiles=("embedded", "realtime"), reservation="fixed-cycle master outside zone load")
    base.update(over)
    return component("zc_front", "zone_controller", "soc", **base)


class ArchitectureClassRegisterTests(unittest.TestCase):
    def test_the_register_meets_the_count_the_pinned_specification_states(self) -> None:
        """Both sides are measured: the prose count and the register length, not a remembered number."""
        self.assertEqual(SDV.class_cardinality(), 29)
        self.assertEqual(len(SDV.ARCHITECTURE_CLASSES), SDV.class_cardinality())

    def test_the_register_is_internally_clean(self) -> None:
        self.assertEqual(SDV.validate_register(), [])
        self.assertEqual(len(SDV.by_id()), len(SDV.ARCHITECTURE_CLASSES))

    def test_every_class_carries_the_four_declared_attributes(self) -> None:
        lex = SDV.vocabularies()
        self.assertEqual(lex["timing"], ("hard", "firm", "soft", "best_effort"))
        self.assertEqual(lex["ownership"], ("local", "vehicle", "edge", "cloud", "federated"))
        # Cross-checked against a second vendored artifact: the vocabulary is read from bytes, and
        # a register that quietly tracked a stale literal list would disagree here.
        import json
        catalog = json.loads(SDV.source_text("schemas/profiles.json"))["profiles"]
        self.assertEqual(sorted(lex["modes"]), sorted(catalog))
        self.assertEqual(len(lex["modes"]), 19)
        for row in SDV.ARCHITECTURE_CLASSES:
            self.assertTrue(row["substrates"], row["id"])
            self.assertTrue(row["assumption"].strip(), row["id"])
            self.assertIn(row["timing_ceiling"], lex["timing"], row["id"])
            self.assertIn(row["ownership"], lex["ownership"], row["id"])
            self.assertIn(row["isolation"], lex["isolation"], row["id"])
            self.assertTrue(set(row["admits"]) <= set(lex["modes"]), row["id"])
            self.assertTrue(row["evidence"], row["id"])

    def test_cited_evidence_is_real_bytes_not_a_stub(self) -> None:
        """A class that cites a path nobody can open is a fictional architecture position."""
        graded = SDV.class_exercisability()
        self.assertEqual([k for k, v in graded.items() if v["implementation"] != "CODE_PRESENT"], [])
        self.assertFalse([v for v in graded.values() if v["supported"] or v["exercised"]])

    def test_a_falsified_pin_on_the_prose_blocks_the_cardinality(self) -> None:
        """The register inherits its only upstream number from documented bytes, so those bytes are checked.

        `verify_pinned_bytes()` covers executed paths only; this proves the documented leg is
        load-bearing here rather than assumed correct because a different leg exists.
        """
        record = SDV.authority()
        original = dict(record["files"]["specification/core.md"])
        tampered = dict(record)
        tampered["files"] = dict(record["files"])
        tampered["files"]["specification/core.md"] = dict(original, sha256="0" * 64)
        with mock.patch.object(SDV, "authority", return_value=tampered):
            with self.assertRaises(SDV.CorpusError):
                SDV.class_cardinality()
        self.assertEqual(SDV.class_cardinality(), 29)

    def test_a_nesting_loop_is_refused_as_not_a_strict_order(self) -> None:
        rows = [dict(r) for r in SDV.ARCHITECTURE_CLASSES]
        by = {r["id"]: r for r in rows}
        by["zone_controller"]["nests_into"] = ("sensor_actor_domain",)
        with mock.patch.object(SDV, "ARCHITECTURE_CLASSES", tuple(rows)):
            with self.assertRaises(SDV.CorpusError):
                SDV.class_order()
            self.assertTrue(any("strict order" in line for line in SDV.validate_register()))

    def test_an_unstated_assumption_blocks_admission(self) -> None:
        rows = [dict(r) for r in SDV.ARCHITECTURE_CLASSES]
        by = {r["id"]: r for r in rows}
        by["zone_controller"]["assumption"] = "   "
        with mock.patch.object(SDV, "ARCHITECTURE_CLASSES", tuple(rows)):
            self.assertTrue(any("reader assumption" in line for line in SDV.validate_register()))

    def test_a_host_edge_nobody_can_place_is_a_defect(self) -> None:
        rows = [dict(r) for r in SDV.ARCHITECTURE_CLASSES]
        by = {r["id"]: r for r in rows}
        by["legacy_bus_node"]["substrates"] = ("simulated",)
        with mock.patch.object(SDV, "ARCHITECTURE_CLASSES", tuple(rows)):
            self.assertTrue(any("no placement can realise" in line for line in SDV.validate_register()))


class ZonalPlacementReviewTests(unittest.TestCase):
    def test_a_declared_zonal_deploy_is_described_without_authority(self) -> None:
        result = ZP.review(deployment([
            zone_root(),
            component("door_node", "legacy_bus_node", "mcu", inside="zc_front",
                      profiles=("embedded",), pin="examples/temperature.json"),
        ]))
        self.assertEqual(result["refusals"], [], result["refusals"])
        self.assertEqual(result["deployment_authority"], False)
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result["format"], "oaif/3.0.0")
        self.assertEqual(result["release"], "6.0.0")

    def test_an_empty_deployment_is_refused_as_describing_nothing(self) -> None:
        result = ZP.review(deployment([]))
        self.assertTrue(any("empty deployment" in line for line in result["refusals"]))

    def test_duplicate_component_names_are_refused(self) -> None:
        twin = component("zc_front", "zone_controller", "soc", profiles=("embedded", "realtime"),
                         reservation="fixed-cycle master")
        result = ZP.review(deployment([zone_root(), twin]))
        self.assertTrue(any("unique" in line for line in result["refusals"]))

    def test_self_nesting_is_refused(self) -> None:
        result = ZP.review(deployment([component("loop", "zone_controller", "soc", inside="loop",
                                                profiles=("embedded",))]))
        self.assertTrue(any("self-nesting" in line for line in result["refusals"]))

    def test_a_class_declaring_no_admission_for_the_profile_set_is_refused(self) -> None:
        result = ZP.review(deployment([component("bad", "zone_controller", "soc",
                                                profiles=("agent",), reservation="x")]))
        self.assertTrue(any("no admission" in line for line in result["refusals"]),
                        result["refusals"])

    def test_a_host_substrate_that_cannot_hold_the_guest_is_refused(self) -> None:
        result = ZP.review(deployment([
            zone_root(),
            component("accel", "accelerator_job_host", "heterogeneous_soc", inside="zc_front",
                      profiles=("accelerated",)),
        ]))
        self.assertTrue(any("cannot hold" in line for line in result["refusals"]), result["refusals"])

    def test_an_undeclared_profile_is_refused_against_the_schema_mode_set(self) -> None:
        result = ZP.review(deployment([zone_root(profiles=("embedded", "not_a_profile"))]))
        self.assertTrue(any("mode set the schema declares" in line for line in result["refusals"]),
                        result["refusals"])

    def test_a_missing_pin_is_a_refusal_not_an_unchecked_row(self) -> None:
        result = ZP.review(deployment([zone_root(pin=None)]))
        text = " ".join(result["refusals"])
        self.assertIn("refused rather than reported as unchecked", text)
        self.assertNotIn("unchecked:", text)

    def test_a_pin_outside_the_pinned_release_is_refused(self) -> None:
        result = ZP.review(deployment([zone_root(pin="examples/does_not_exist.yaml")]))
        self.assertTrue(any("not part of the pinned release" in line for line in result["refusals"]))

    def test_the_obligation_is_read_from_the_pin_not_the_description(self) -> None:
        """The deployment claims soft against a pin that obligates hard; the pin wins."""
        result = ZP.review(deployment([zone_root(claim="soft", reservation="sized for it")]))
        self.assertTrue(any("the pinned contract" in line and "obligates 'hard'" in line
                            for line in result["refusals"]), result["refusals"])

    def test_an_obligation_stricter_than_the_class_ceiling_needs_a_reservation(self) -> None:
        without = ZP.review(deployment([zone_root(reservation="")]))
        self.assertTrue(any("no stated reservation" in line for line in without["refusals"]),
                        without["refusals"])
        with_reservation = ZP.review(deployment([zone_root(reservation="always-on, outside zone load")]))
        self.assertEqual(with_reservation["refusals"], [], with_reservation["refusals"])

    def test_a_pin_whose_ceiling_is_met_needs_no_reservation(self) -> None:
        result = ZP.review(deployment([zone_root(pin=SOFT_PIN)]))
        self.assertEqual(result["refusals"], [], result["refusals"])
        self.assertEqual(result["placements"][0]["obligation"], "soft")

    def test_an_external_dependency_is_reported_with_what_it_reaches_through(self) -> None:
        result = ZP.review(deployment([
            zone_root(pin=SOFT_PIN),
            component("door_node", "legacy_bus_node", "mcu", inside="zc_front",
                      profiles=("embedded",), pin="examples/temperature.json",
                      dependencies=[{"to": "fleet_backend", "scope": "cloud"}]),
        ]))
        self.assertEqual(result["refusals"], [], result["refusals"])
        reach = result["external_dependencies"]
        self.assertEqual(len(reach), 1)
        self.assertEqual(reach[0]["reaches_through"], ["door_node", "zc_front"])

    def test_a_disconnected_vehicle_may_not_place_an_externally_owned_class(self) -> None:
        result = ZP.review(deployment(
            [component("export", "telemetry_exporter", "soc", profiles=("distributed",))],
            connected=False))
        self.assertTrue(any("disconnected vehicle" in line for line in result["refusals"]),
                        result["refusals"])

    def test_a_described_architecture_is_never_reported_as_supported_or_exercised(self) -> None:
        result = ZP.review(deployment([zone_root(pin=SOFT_PIN)]))
        self.assertEqual(result["coverage"]["claim"], "DECLARED_ONLY")
        self.assertFalse(result["coverage"]["supported"])
        self.assertFalse(result["coverage"]["exercised"])
        self.assertIn("no platform is reported as supported or exercised",
                      result["coverage"]["limit"].lower())

    def test_an_unsupported_field_set_is_refused_before_any_review_runs(self) -> None:
        doc = deployment([zone_root()])
        doc["deploys_now"] = True
        with self.assertRaises(SDV.CorpusError):
            ZP.review(doc)


if __name__ == "__main__":
    unittest.main()
