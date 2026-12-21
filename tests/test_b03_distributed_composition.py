# SPDX-License-Identifier: Apache-2.0
"""B03 distributed composition verification (ZARC-SVC-001/002/003/013).

Multi-service and multi-ECU virtual configurations on the synthetic host:
controller placement across three ECUs, an aggregate supervision manifest
mirroring the declared cross-controller dependencies, dependency-loss and
recovery scenarios, and registry publication over the aggregate. No engine,
hardware or physical effect; arbitration and deployment authority remain
NOT RUN by construction.
"""
import copy
import unittest

from engineering.services.composition import resolve_service_configuration
from engineering.services.controller_placement import (
    PlacementRejection,
    resolve_controller_placement,
    review_controller_moves,
)
from engineering.services.lifecycle_supervision import LifecycleSupervisor
from engineering.services.service_registry import publish_service_registry


def service(sid, deps, resource, mandatory=True):
    return {"id": sid, "version": "1", "selected": True, "mandatory": mandatory,
            "requires": ["virtual"], "dependencies": list(deps),
            "resources": [resource],
            "allocation": {"ram_bytes": 1, "flash_bytes": 1, "cpu_permille": 1}}


def controller(services):
    return {"schema": "zarc.service-composition/1", "target": "b03-zonal",
            "environment": "SYNTHETIC_HOST", "execution_mode": "isolated-host",
            "capabilities": {"virtual": True},
            "budgets": {"ram_bytes": 3, "flash_bytes": 3, "cpu_permille": 3},
            "services": services}


def topology():
    return {
        "schema": "zarc.controller-placement/1",
        "controllers": {
            "ecu-front": controller([service("sensor-driver", [], "front-io"),
                                     service("can-bridge", ["sensor-driver"], "front-can")]),
            # Cross-ECU edges are declared only in cross_dependencies; the
            # per-controller manifests carry local dependencies alone.
            "ecu-center": controller([service("fusion", [], "center-ram"),
                                      service("planner", ["fusion"], "center-plan")]),
            "ecu-rear": controller([service("actuator-gateway", [], "rear-io"),
                                    service("log-relay", [], "rear-log", False)]),
        },
        "bindings": {
            "ecu-front": {"front-io": "front-io", "front-can": "front-can",
                          "rear-log": "rear-log"},
            "ecu-center": {"center-ram": "center-ram", "center-plan": "center-plan"},
            "ecu-rear": {"rear-io": "rear-io", "rear-log": "rear-log"},
        },
        "resources": {
            physical: {"mode": "exclusive", "owner": owner}
            for physical, owner in (
                ("front-io", "sensor-driver"), ("front-can", "can-bridge"),
                ("center-ram", "fusion"), ("center-plan", "planner"),
                ("rear-io", "actuator-gateway"), ("rear-log", "log-relay"))
        },
        "allowed_placements": {
            "sensor-driver": ["ecu-front"], "can-bridge": ["ecu-front"],
            "fusion": ["ecu-center"], "planner": ["ecu-center"],
            "actuator-gateway": ["ecu-rear"], "log-relay": ["ecu-rear", "ecu-front"],
        },
        "cross_dependencies": [["fusion", "sensor-driver"],
                               ["fusion", "can-bridge"],
                               ["planner", "fusion"],
                               ["actuator-gateway", "planner"]],
    }


AGGREGATE_ORDER = ["log-relay", "sensor-driver", "can-bridge",
                   "fusion", "planner", "actuator-gateway"]


def aggregate_manifest():
    """One synthetic-host composition over every selected component, with
    dependencies mirroring the declared cross-controller edges."""
    dependencies = {
        "sensor-driver": [], "can-bridge": ["sensor-driver"],
        "fusion": ["sensor-driver", "can-bridge"], "planner": ["fusion"],
        "actuator-gateway": ["planner"], "log-relay": [],
    }
    mandatory = {"log-relay": False}
    services = [service(sid, deps, sid, mandatory.get(sid, True))
                for sid, deps in dependencies.items()]
    return {"schema": "zarc.service-composition/1", "target": "b03-aggregate",
            "environment": "SYNTHETIC_HOST", "execution_mode": "isolated-host",
            "capabilities": {"virtual": True},
            "budgets": {"ram_bytes": 6, "flash_bytes": 6, "cpu_permille": 6},
            "services": services}


def aggregate_policies():
    policies = {sid: dict(startup_ticks=3, max_restarts=1)
                for sid in AGGREGATE_ORDER}
    policies["log-relay"]["permitted_work"] = ["log-flush"]
    return policies


def catalog_for(manifest):
    catalog = {"schema": "zarc.service-catalog/1", "services": {}}
    for item in manifest["services"]:
        catalog["services"][item["id"]] = {
            "version": item["version"], "dependencies": list(item["dependencies"]),
            "mandatory": item["mandatory"],
            "allocation": copy.deepcopy(item["allocation"]),
            "access": "LOCAL_ONLY", "readiness_ref": "ready-fixture",
            "lifecycle": {name: {"deadline_ticks": 3, "policy_ref": "policy-fixture"}
                          for name in ("start", "stop", "pause", "resume")},
        }
    return catalog


def relocation_allocation(recovery="ecu-center"):
    return {"schema": "zarc.relocation-allocation/1", "state_transfer_sha256": "a" * 64,
            "timing_budget_ms": 500, "recovery_controller": recovery,
            "recovery_sha256": "b" * 64, "approval_reference": "approval-fixture",
            "approval_sha256": "c" * 64}


class DistributedCompositionTests(unittest.TestCase):
    def test_multi_ecu_placement_resolves_deterministically(self):
        placed = resolve_controller_placement(topology())
        self.assertEqual(placed, resolve_controller_placement(topology()))
        self.assertEqual(placed["dependency_order"], AGGREGATE_ORDER)
        self.assertEqual(sorted(placed["resource_assignments"]),
                         ["center-plan", "center-ram", "front-can", "front-io",
                          "rear-io", "rear-log"])
        self.assertEqual(placed["authority"], "CALLER_DECLARED_NOT_AUTHENTICATED")
        self.assertFalse(placed["deployment_authority"])
        self.assertEqual(placed["acceptance"], "NOT RUN")

    def test_placement_moves_stay_within_declared_authority(self):
        base = topology()
        review = review_controller_moves(base, [
            {"proposal_id": "p1", "component": "log-relay", "destination": "ecu-front"},
            {"proposal_id": "p2", "component": "fusion", "destination": "ecu-front"},
            {"proposal_id": "p3", "component": "log-relay", "destination": "ecu-center"},
        ], {"p1": relocation_allocation(), "p2": relocation_allocation(),
            "p3": relocation_allocation()})
        decisions = {entry["proposal_id"]: entry["decision"]
                     for entry in review["placements"]}
        self.assertEqual(decisions, {"p1": "VALID_CANDIDATE", "p2": "REJECTED",
                                     "p3": "REJECTED"})
        self.assertEqual(base, topology())
        # A cyclic cross-controller edge is refused at admission.
        cyclic = topology()
        cyclic["cross_dependencies"].append(["sensor-driver", "fusion"])
        with self.assertRaises(PlacementRejection):
            resolve_controller_placement(cyclic)

    def setUp(self):
        self.manifest = aggregate_manifest()
        self.resolved = resolve_service_configuration(self.manifest)
        self.supervisor = LifecycleSupervisor(self.manifest, aggregate_policies())

    def state(self, sid):
        return self.supervisor.snapshot()["services"][sid]["state"]

    def bring_up(self):
        tickets = {}
        for sid in self.resolved["start_order"]:
            ticket = self.supervisor.begin_start(sid, authorized=True)
            self.supervisor.observe(sid, ticket, "READY", trusted=True)
            tickets[sid] = ticket
        return tickets

    def test_aggregate_start_order_spans_all_three_ecus(self):
        self.assertEqual(self.resolved["start_order"], AGGREGATE_ORDER)
        tickets = self.bring_up()
        snapshot = self.supervisor.snapshot()
        self.assertTrue(snapshot["mandatory_services_ready"])
        self.assertTrue(all(entry["state"] == "READY"
                            for entry in snapshot["services"].values()))
        # Dependent readiness never precedes its declared dependency.
        order = self.resolved["start_order"]
        for sid in order:
            for dep in self.manifest["services"][
                    next(i for i, s in enumerate(self.manifest["services"])
                         if s["id"] == sid)]["dependencies"]:
                self.assertLess(order.index(dep), order.index(sid))
        self.assertEqual(tickets["log-relay"], 1)

    def test_cross_ecu_dependency_loss_and_recovery(self):
        tickets = self.bring_up()
        # Dependency loss on ecu-front: everything downstream is blocked,
        # the independent ecu-rear relay continues (containment).
        self.supervisor.observe("sensor-driver", tickets["sensor-driver"],
                                "RESOURCE_EXHAUSTED", trusted=True)
        snapshot = self.supervisor.snapshot()
        self.assertEqual(self.state("sensor-driver"), "FAULT")
        for sid in ("can-bridge", "fusion", "planner", "actuator-gateway"):
            self.assertEqual(self.state(sid), "BLOCKED")
            self.assertEqual(snapshot["services"][sid]["reason"],
                             "DEPENDENCY_UNAVAILABLE")
        self.assertEqual(self.state("log-relay"), "READY")
        self.assertFalse(snapshot["mandatory_services_ready"])
        # Recovery: cleaned dependents first, deepest first.
        with self.assertRaises(ValueError):
            self.supervisor.confirm_cleanup("sensor-driver",
                                            tickets["sensor-driver"], trusted=True)
        self.supervisor.confirm_cleanup("actuator-gateway",
                                        tickets["actuator-gateway"], trusted=True)
        self.supervisor.confirm_cleanup("planner", tickets["planner"], trusted=True)
        self.supervisor.confirm_cleanup("fusion", tickets["fusion"], trusted=True)
        self.supervisor.confirm_cleanup("can-bridge", tickets["can-bridge"],
                                        trusted=True)
        self.supervisor.confirm_cleanup("sensor-driver", tickets["sensor-driver"],
                                        trusted=True)
        for sid in ("sensor-driver", "can-bridge", "fusion", "planner",
                    "actuator-gateway"):
            ticket = self.supervisor.begin_start(sid, authorized=True)
            self.supervisor.observe(sid, ticket, "READY", trusted=True)
        self.assertTrue(self.supervisor.snapshot()["mandatory_services_ready"])

    def test_startup_timeout_blocks_dependents_before_readiness(self):
        # ZARC-SVC-003: readiness is withheld until every check succeeds.
        sensor = self.supervisor.begin_start("sensor-driver", authorized=True)
        self.supervisor.observe("sensor-driver", sensor, "READY", trusted=True)
        self.supervisor.begin_start("can-bridge", authorized=True)
        self.supervisor.advance(3, trusted=True)
        self.assertEqual(self.state("can-bridge"), "FAULT")
        self.assertEqual(self.supervisor.snapshot()["services"]["can-bridge"]["reason"],
                         "TIMEOUT")
        # The dependent cannot be admitted while its dependency is faulted.
        before = self.supervisor.snapshot()
        with self.assertRaises(ValueError):
            self.supervisor.begin_start("fusion", authorized=True)
        self.assertEqual(self.supervisor.snapshot(), before)
        self.supervisor.confirm_cleanup("can-bridge",
                                        self.supervisor.snapshot()["services"]
                                        ["can-bridge"]["ticket"], trusted=True)
        retry = self.supervisor.begin_start("can-bridge", authorized=True)
        self.supervisor.observe("can-bridge", retry, "READY", trusted=True)
        # The dependent still requires its own explicit initialization.
        fusion = self.supervisor.begin_start("fusion", authorized=True)
        self.supervisor.observe("fusion", fusion, "READY", trusted=True)
        self.assertEqual(self.state("fusion"), "READY")
        self.assertFalse(self.supervisor.snapshot()["mandatory_services_ready"])

    def test_quiescent_and_stopped_components_in_distributed_configuration(self):
        self.bring_up()
        # Suspend the independent relay: permitted work only.
        ticket = self.supervisor.begin_suspend("log-relay", authorized=True)
        self.supervisor.observe("log-relay", ticket, "QUIESCENT", trusted=True)
        self.assertEqual(self.state("log-relay"), "QUIESCENT")
        self.supervisor.submit_work("log-relay", "log-flush", authorized=True)
        with self.assertRaises(ValueError):
            self.supervisor.submit_work("log-relay", "control-command",
                                        authorized=True)
        # Stop the actuator path end to end, then reinitialize it.
        stop = self.supervisor.begin_stop("actuator-gateway", authorized=True)
        self.supervisor.observe("actuator-gateway", stop, "STOPPED", trusted=True)
        self.assertEqual(self.state("actuator-gateway"), "STOPPED")
        start = self.supervisor.begin_start("actuator-gateway", authorized=True)
        self.assertEqual(self.state("actuator-gateway"), "STARTING")
        self.supervisor.observe("actuator-gateway", start, "READY", trusted=True)
        self.assertTrue(self.supervisor.snapshot()["mandatory_services_ready"])

    def test_session_reset_over_distributed_configuration(self):
        self.bring_up()
        epoch = self.supervisor.snapshot()["session_epoch"]
        self.supervisor.reset_session("maintenance-cycle", trusted=True,
                                      retained={"log-relay": epoch})
        snapshot = self.supervisor.snapshot()
        self.assertEqual(snapshot["session_epoch"], epoch + 1)
        self.assertEqual(snapshot["retained_state"], {"log-relay": epoch})
        self.assertTrue(all(entry["state"] == "NOT_STARTED"
                            for entry in snapshot["services"].values()))
        self.bring_up()
        self.assertTrue(self.supervisor.snapshot()["mandatory_services_ready"])

    def test_registry_publication_over_multi_service_configuration(self):
        catalog = catalog_for(self.manifest)
        observation = {
            "manifest_sha256": self.resolved["manifest_sha256"],
            "services": {"sensor-driver": "READY", "can-bridge": "READY",
                         "fusion": "READY", "planner": "READY",
                         "actuator-gateway": "READY", "log-relay": "QUIESCENT"},
        }
        result = publish_service_registry(self.manifest, catalog, observation)
        self.assertEqual([row["id"] for row in result["services"]], AGGREGATE_ORDER)
        self.assertTrue(result["mandatory_services_reported_ready"])
        relay = next(row for row in result["services"] if row["id"] == "log-relay")
        self.assertEqual(relay["observed_state"], "QUIESCENT")
        self.assertFalse(relay["ready"])
        # A dependency observed as stopped withholds dependent readiness.
        observation["services"]["sensor-driver"] = "STOPPED"
        degraded = publish_service_registry(self.manifest, catalog, observation)
        downstream = {row["id"]: row["ready"] for row in degraded["services"]}
        self.assertFalse(downstream["fusion"])
        self.assertFalse(downstream["planner"])
        self.assertFalse(degraded["mandatory_services_reported_ready"])
        self.assertEqual(degraded["native_readiness"], "NOT ASSESSED")


if __name__ == "__main__":
    unittest.main()