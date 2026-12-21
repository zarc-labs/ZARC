# SPDX-License-Identifier: Apache-2.0
"""Declared vehicle-topology placement refuses invalid configurations and reports limits."""
import unittest

from engineering.platform.topology_placement import (
    TOPOLOGY_KINDS, evaluate_placement, validate_composition, validate_topology,
)


def topology(kind="standalone", zones=(("central", "owner-a", "central-domain"),
                                       ("edge", "owner-b", "edge-domain"))):
    return {"schema": "zarc.vehicle-topology/1", "topology_id": "topo-1", "kind": kind,
            "zones": [{"zone_id": z, "owner": o, "domain": d} for z, o, d in zones]}


def composition(components=(("app-a", "owner-a", None, []),
                            ("app-b", "owner-b", "edge-domain", ["dma-0"]))):
    return {"schema": "zarc.application-composition/1", "composition_id": "comp-1",
            "components": [{"component_id": c, "owner": o, "required_domain": d,
                            "exclusive_resources": r} for c, o, d, r in components]}


class TopologyPlacementTests(unittest.TestCase):
    def test_standalone_and_zonal_placement_report(self):
        for kind in ("standalone", "zonal", "hybrid"):
            with self.subTest(kind=kind):
                topo = topology(kind=kind)
                comp = composition()
                report = evaluate_placement(comp, topo, {"app-a": "central", "app-b": "edge"})
                self.assertEqual(report["schema"], "zarc.topology-placement/1")
                self.assertEqual(report["topology_kind"], kind)
                self.assertEqual([p["component_id"] for p in report["placements"]],
                                 ["app-a", "app-b"])
                self.assertEqual(report["placements"][0]["domain"], "central-domain")
                self.assertEqual(report["placements"][1]["zone_owner"], "owner-b")
                self.assertFalse(report["deployment_authority"])
                self.assertEqual(report["acceptance"], "NOT RUN")

    def test_required_domain_not_satisfied_refused(self):
        comp = composition(components=(("app-a", "owner-a", "central-domain", []),))
        topo = topology(zones=(("edge", "owner-b", "edge-domain"),))
        with self.assertRaises(ValueError):
            evaluate_placement(comp, topo, {"app-a": "edge"})

    def test_exclusive_resource_conflict_refused(self):
        comp = composition(components=(("app-a", "owner-a", None, ["dma-0"]),
                                       ("app-b", "owner-b", None, ["dma-0"])))
        topo = topology()
        with self.assertRaises(ValueError):
            evaluate_placement(comp, topo, {"app-a": "central", "app-b": "central"})

    def test_missing_assignment_and_unknown_zone_refused(self):
        comp = composition()
        topo = topology()
        with self.assertRaises(ValueError):
            evaluate_placement(comp, topo, {"app-a": "central"})
        with self.assertRaises(ValueError):
            evaluate_placement(comp, topo, {"app-a": "central", "app-b": "nowhere"})
        with self.assertRaises(ValueError):
            evaluate_placement(comp, topo, {"app-a": "central", "app-b": "edge", "extra": "edge"})

    def test_topology_and_composition_validation(self):
        for bad in (topology(kind="mesh"),
                    {"schema": "zarc.vehicle-topology/2", "topology_id": "t", "kind": "zonal",
                     "zones": [{"zone_id": "z", "owner": "o", "domain": "d"}]},
                    topology(zones=(("z", "o", "d"), ("z", "o", "d"))),
                    topology(zones=(("z", "", "d"),)),
                    topology(zones=())):
            with self.subTest(bad=str(bad)[:40]), self.assertRaises(ValueError):
                validate_topology(bad)
        for bad in (composition(components=(("app-a", "owner-a", None, []),
                                            ("app-a", "owner-b", None, []))),
                    composition(components=(("app-a", "", None, []),)),
                    composition(components=(("app-a", "owner-a", None, ["r", "r"]),)),
                    {"schema": "zarc.application-composition/2", "composition_id": "c",
                     "components": [{"component_id": "a", "owner": "o",
                                     "required_domain": None, "exclusive_resources": []}]},
                    composition(components=())):
            with self.subTest(bad=str(bad)[:40]), self.assertRaises(ValueError):
                validate_composition(bad)
        self.assertEqual(TOPOLOGY_KINDS, ("standalone", "zonal", "hybrid"))

    def test_migration_limits_distinguish_pinned_and_portable(self):
        comp = composition(components=(("app-a", "owner-a", None, []),
                                       ("app-b", "owner-b", "central-domain", [])))
        topo = topology()
        report = evaluate_placement(comp, topo, {"app-a": "edge", "app-b": "central"})
        limits = {row["component_id"]: row for row in report["migration_limits"]}
        self.assertEqual(limits["app-a"]["migration"], "DOMAIN_PORTABLE")
        self.assertFalse(limits["app-a"]["pinned"])
        self.assertEqual(limits["app-a"]["satisfying_zones"], ["central", "edge"])
        self.assertEqual(limits["app-b"]["migration"], "DOMAIN_PINNED")
        self.assertTrue(limits["app-b"]["pinned"])
        self.assertEqual(limits["app-b"]["satisfying_zones"], ["central"])


if __name__ == "__main__":
    unittest.main()
