"""Unit tests for the Genesis zonal deployment binder (configuration only).

These tests exercise ``engineering.simulation.genesis_deployment`` as pure
Python over in-memory fixtures. Nothing is built, booted, connected or
executed: a passing test here says the allocator accepts or refuses the
declared configuration, and asserts nothing about Renode, QEMU, firmware or
network behaviour.

Expected values come from three independent sources only:
  * the module docstrings (the "configuration-only handoff", "refusal, never an
    inferred binding" and "exactly one directed route" contracts),
  * the shape of the fixtures this file constructs (route ids, dependency
    counts, sorted orders are written here, not read back from the module),
  * algebraic properties (purity, determinism, boundedness of claim fields).
"""
# SPDX-License-Identifier: Apache-2.0
import copy
import contextlib
import copy
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from engineering.simulation import genesis_deployment as gd
from engineering.simulation import reference_topology as reference

REVISION = "ab" * 20
ZONES = ("front-left", "front-right", "rear-left", "rear-right", "cabin")
HEX64 = "0" * 64


def catalog_fixture():
    return {
        "schema": "zarc.virtual-profile-catalog/1",
        "protocols": ["ethernet"],
        "profiles": [
            {"id": "zephyr-h743", "provider": "renode", "processor": "cortex-m7",
             "os": "zephyr", "target": "nucleo_h743zi", "firmware_sha256": HEX64,
             "capabilities": ["ethernet", "gateway"], "protocols": ["ethernet"],
             "route_pairs": [["ethernet", "ethernet"]]},
            {"id": "linux-qemu", "provider": "qemu", "processor": "cortex-a53",
             "os": "linux", "target": "virt", "firmware_sha256": HEX64,
             "capabilities": ["ethernet", "gateway"], "protocols": ["ethernet"],
             "route_pairs": [["ethernet", "ethernet"]]},
        ],
    }


def topology_fixture(catalog_sha256):
    def ecu(node_id, profile):
        return {"id": node_id, "profile": profile, "capabilities": ["ethernet"]}

    return {
        "schema": "zarc.reference-topology/1", "id": "genesis-reference",
        "catalog_sha256": catalog_sha256,
        "ecus": [ecu("hpc", "linux-qemu")]
                + [ecu(zone, "zephyr-h743") for zone in ZONES],
        "networks": [
            {"id": "net-a", "protocol": "ethernet",
             "members": ["hpc", "cabin", "front-left", "front-right"]},
            {"id": "net-b", "protocol": "ethernet",
             "members": ["hpc", "rear-left", "rear-right"]},
        ],
        "routes": [
            {"id": "r-hpc-fl", "source": "hpc", "destination": "front-left",
             "networks": ["net-a"], "gateways": []},
            {"id": "r-hpc-cabin", "source": "hpc", "destination": "cabin",
             "networks": ["net-a"], "gateways": []},
            {"id": "r-hpc-fr", "source": "hpc", "destination": "front-right",
             "networks": ["net-a"], "gateways": []},
            {"id": "r-fl-cabin", "source": "front-left", "destination": "cabin",
             "networks": ["net-a"], "gateways": []},
            {"id": "r-cabin-fr", "source": "cabin", "destination": "front-right",
             "networks": ["net-a"], "gateways": []},
        ],
    }


def project_fixture():
    nodes = [{"id": "hpc", "enabled": True}, {"id": "spare-zone", "enabled": False}]
    nodes += [{"id": zone, "enabled": True} for zone in ZONES]
    services = [
        {"id": "hpc.gateway", "ecu": "hpc", "requires": []},
        {"id": "cabin.telemetry", "ecu": "cabin", "requires": ["hpc.gateway"]},
        {"id": "cabin.orchestrator", "ecu": "cabin",
         "requires": ["cabin.telemetry", "fl.sensor"]},
        {"id": "fl.sensor", "ecu": "front-left", "requires": ["hpc.gateway"]},
        {"id": "fr.light", "ecu": "front-right", "requires": ["cabin.orchestrator"]},
        {"id": "rl.diag", "ecu": "rear-left", "requires": []},
        {"id": "rr.diag", "ecu": "rear-right", "requires": []},
        {"id": "spare.idle", "ecu": "spare-zone", "requires": ["hpc.gateway"]},
    ]
    links = [{"from": a, "to": b, "kind": "network"} for a, b in (
        ("hpc", "cabin"), ("hpc", "front-left"), ("hpc", "front-right"),
        ("hpc", "rear-left"), ("hpc", "rear-right"),
        ("front-left", "cabin"), ("cabin", "front-right"),
    )]
    links.append({"from": "hpc", "to": "spare-zone", "kind": "power"})
    return {"schema": "zarc.studio-portable-topology/1", "source_commit": REVISION,
            "architecture": "zonal", "kind": "EV", "nodes": nodes,
            "services": services, "links": links}


class Binder(unittest.TestCase):
    """Shared, independently-constructed valid inputs."""

    def setUp(self):
        self.catalog = catalog_fixture()
        self.catalog_sha256 = reference.fingerprint(self.catalog)
        self.topology = topology_fixture(self.catalog_sha256)
        self.topology_sha256 = reference.fingerprint(self.topology)
        self.project = project_fixture()

    def bind(self, **overrides):
        """Bind against the pins taken from the *untampered* fixture objects, so
        an overridden input keeps the caller's original (stale) digest."""
        return gd.bind(overrides.get("project", self.project),
                       overrides.get("topology", self.topology),
                       overrides.get("catalog", self.catalog),
                       REVISION, topology_sha256=self.topology_sha256,
                       catalog_sha256=self.catalog_sha256)

    def rebind(self, project=None, topology=None, catalog=None):
        """Re-pin derived digests after mutating an input, then bind. This
        isolates the guard under test from the digest preconditions."""
        project = project or self.project
        topology = topology or copy.deepcopy(self.topology)
        catalog = catalog or copy.deepcopy(self.catalog)
        sha_catalog = reference.fingerprint(catalog)
        topology["catalog_sha256"] = sha_catalog
        return gd.bind(project, topology, catalog, REVISION,
                       topology_sha256=reference.fingerprint(topology),
                       catalog_sha256=sha_catalog)


class GenesisDeploymentTests(Binder):
    def test_valid_allocation_binds_only_declared_cross_ecu_dependencies(self):
        """Docstring: "Resolve each cross-ECU service dependency to exactly one
        directed route." The fixture has 6 dependency edges, one of which is
        intra-ECU, so exactly 5 bindings must exist with these exact endpoints
        and the route ids this file assigned to each directed pair."""
        result = self.bind()
        expected = [
            {"provider": "fl.sensor", "consumer": "cabin.orchestrator",
             "source": "front-left", "destination": "cabin",
             "state": "ALLOCATED_NOT_EXECUTED", "route": "r-fl-cabin"},
            {"provider": "hpc.gateway", "consumer": "cabin.telemetry",
             "source": "hpc", "destination": "cabin",
             "state": "ALLOCATED_NOT_EXECUTED", "route": "r-hpc-cabin"},
            {"provider": "hpc.gateway", "consumer": "fl.sensor",
             "source": "hpc", "destination": "front-left",
             "state": "ALLOCATED_NOT_EXECUTED", "route": "r-hpc-fl"},
            {"provider": "cabin.orchestrator", "consumer": "fr.light",
             "source": "cabin", "destination": "front-right",
             "state": "ALLOCATED_NOT_EXECUTED", "route": "r-cabin-fr"},
            {"provider": "hpc.gateway", "consumer": "spare.idle",
             "source": "hpc", "destination": "spare-zone",
             "state": "UNAVAILABLE_DISABLED_NODE", "route": None},
        ]
        keys = ("provider", "consumer", "source", "destination", "state", "route")
        self.assertEqual(expected, [{k: b[k] for k in keys}
                                    for b in result["service_bindings"]])
        self.assertEqual(5, len(result["service_bindings"]))

    def test_intra_ecu_dependency_produces_no_route_binding(self):
        """The contract binds *cross*-ECU dependencies; cabin.telemetry ->
        cabin.orchestrator stays on one ECU and must not gain a fabric route."""
        result = self.bind()
        pairs = {(b["provider"], b["consumer"]) for b in result["service_bindings"]}
        self.assertNotIn(("cabin.telemetry", "cabin.orchestrator"), pairs)
        self.assertNotIn(("cabin.orchestrator", "cabin.telemetry"), pairs)

    def test_route_carries_the_declared_network_chain_and_gateways_verbatim(self):
        route = {r["id"]: r for r in self.topology["routes"]}["r-hpc-fl"]
        binding = {b["consumer"] + "/" + b["provider"]: b
                   for b in self.bind()["service_bindings"]}["fl.sensor/hpc.gateway"]
        self.assertEqual(route["networks"], binding["networks"])
        self.assertEqual(route["gateways"], binding["gateways"])

    def test_result_claims_no_execution_for_itself_or_any_binding(self):
        """Module docstring: "Configuration-only handoff. No process is started
        ... A route allocation does not establish a working transport or
        execution verdict." So the plan must carry the NOT RUN markers and no
        binding may claim a state outside the two allocation states."""
        result = self.bind()
        self.assertEqual("CONFIGURATION_ALLOCATION_ONLY", result["scope"])
        for field in ("network_execution", "deployment", "acceptance"):
            self.assertEqual("NOT RUN", result[field])
        states = {b["state"] for b in result["service_bindings"]}
        self.assertEqual(set(), states - {"ALLOCATED_NOT_EXECUTED",
                                          "UNAVAILABLE_DISABLED_NODE"})

    def test_allocation_inventory_matches_declared_profiles_and_service_placements(self):
        """One allocation row per hardware ECU, ordered by node id, each row
        carrying the profile identity and the sorted services this file placed
        on that node."""
        result = self.bind()
        rows = {row["node"]: row for row in result["allocations"]}
        self.assertEqual(sorted(rows), sorted(list(ZONES) + ["hpc"]))
        self.assertEqual("linux-qemu", rows["hpc"]["profile"])
        self.assertEqual("qemu", rows["hpc"]["provider"])
        self.assertEqual("linux", rows["hpc"]["os"])
        for zone in ZONES:
            self.assertEqual("zephyr-h743", rows[zone]["profile"])
            self.assertEqual("renode", rows[zone]["provider"])
        self.assertEqual(["hpc.gateway"], rows["hpc"]["services"])
        self.assertEqual(["cabin.orchestrator", "cabin.telemetry"],
                         rows["cabin"]["services"])
        self.assertEqual(["rl.diag"], rows["rear-left"]["services"])

    def test_hardware_check_counts_match_the_fixture_not_a_recomputed_value(self):
        checked = self.bind()["hardware_check"]
        self.assertEqual(len(self.topology["ecus"]), checked["ecu_count"])
        self.assertEqual(len(self.topology["networks"]), checked["network_count"])
        self.assertEqual(len(self.topology["routes"]), checked["route_count"])
        self.assertEqual(self.topology_sha256, checked["topology_sha256"])
        self.assertEqual(self.catalog_sha256, checked["catalog_sha256"])

    def test_bind_is_pure_and_deterministic_across_repeated_calls(self):
        """Purity invariant: a plan call must not mutate caller-owned inputs and
        must return an identical structure when called twice."""
        before = (copy.deepcopy(self.project), copy.deepcopy(self.topology),
                  copy.deepcopy(self.catalog))
        first = self.bind()
        second = self.bind()
        self.assertEqual(before, (self.project, self.topology, self.catalog))
        self.assertEqual(first, second)
        # Returned lists are copies: editing the plan must not reach the inputs.
        for binding in first["service_bindings"]:
            binding["networks"] = ["tampered"]
        self.assertEqual(["net-a"],
                         {r["id"]: r for r in self.topology["routes"]}["r-hpc-fl"]["networks"])

    def test_bindings_are_duplicate_free_and_bounded_by_cross_ecu_edges(self):
        """Boundedness: at most one binding per (consumer, provider) edge, and no
        more bindings than the fixture's cross-ECU dependency edges. The expected
        edge count is counted here from the declared services, not from output."""
        by_id = {s["id"]: s for s in self.project["services"]}
        edges = {(s["id"], dep) for s in self.project["services"]
                 for dep in s["requires"] if by_id[dep]["ecu"] != s["ecu"]}
        self.assertEqual(5, len(edges))
        bindings = self.bind()["service_bindings"]
        keys = [(b["consumer"], b["provider"]) for b in bindings]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(edges, set(keys))

    # --- refusal paths: the docstring says a discrepancy is a refusal -------

    def test_refuses_non_zonal_architecture(self):
        project = copy.deepcopy(self.project)
        project["architecture"] = "domain"
        with self.assertRaises(ValueError) as ctx:
            self.rebind(project=project)
        self.assertIn("zonal", str(ctx.exception))

    def test_refuses_missing_zone_or_central_computer(self):
        project = copy.deepcopy(self.project)
        project["nodes"] = [n for n in project["nodes"] if n["id"] != "rear-right"]
        project["links"] = [l for l in project["links"]
                            if "rear-right" not in (l["from"], l["to"])]
        project["services"] = [s for s in project["services"]
                               if s["ecu"] != "rear-right"]
        with self.assertRaises(ValueError) as ctx:
            self.rebind(project=project)
        self.assertIn("zone missing", str(ctx.exception))

    def test_refuses_disabled_reference_compute_node(self):
        project = copy.deepcopy(self.project)
        for node in project["nodes"]:
            if node["id"] == "cabin":
                node["enabled"] = False
        with self.assertRaises(ValueError) as ctx:
            self.rebind(project=project)
        self.assertIn("every reference compute node enabled", str(ctx.exception))

    def test_refuses_when_enabled_nodes_and_allocated_hardware_differ(self):
        """The binder must not silently drop a node that Studio enabled but the
        hardware plan does not allocate."""
        project = copy.deepcopy(self.project)
        project["nodes"].append({"id": "extra-ecu", "enabled": True})
        with self.assertRaises(ValueError) as ctx:
            self.rebind(project=project)
        self.assertIn("hardware allocation differ", str(ctx.exception))

    def test_refuses_swapped_runtime_allocation_between_hpc_and_zone(self):
        topology = copy.deepcopy(self.topology)
        for ecu in topology["ecus"]:
            ecu["profile"] = {"linux-qemu": "zephyr-h743",
                              "zephyr-h743": "linux-qemu"}[ecu["profile"]]
        with self.assertRaises(ValueError) as ctx:
            self.rebind(topology=topology)
        self.assertIn("Incorrect Genesis runtime allocation", str(ctx.exception))

    def test_refuses_declared_link_that_no_allocated_fabric_carries(self):
        project = copy.deepcopy(self.project)
        project["links"].append({"from": "front-left", "to": "rear-left",
                                 "kind": "network"})
        with self.assertRaises(ValueError) as ctx:
            self.rebind(project=project)
        self.assertIn("no allocated fabric", str(ctx.exception))

    def test_refuses_genesis_node_without_any_service_allocation(self):
        project = copy.deepcopy(self.project)
        project["services"] = [s for s in project["services"]
                               if s["ecu"] != "rear-left"]
        with self.assertRaises(ValueError) as ctx:
            self.rebind(project=project)
        self.assertIn("service allocation", str(ctx.exception))

    def test_refuses_dependency_without_declared_graph_path(self):
        """front-right is kept in the hardware allocation but stripped from the
        declared link graph; the dependency must refuse rather than infer an
        indirect or automatic route."""
        project = copy.deepcopy(self.project)
        project["links"] = [l for l in project["links"]
                            if "front-right" not in (l["from"], l["to"])]
        with self.assertRaises(ValueError) as ctx:
            self.rebind(project=project)
        self.assertIn("No declared path for service dependency", str(ctx.exception))

    def test_refuses_ambiguous_pair_with_two_directed_routes(self):
        """Docstring: "A discrepancy or ambiguous path is a refusal". Adding a
        second route for the same ordered pair must never pick one."""
        topology = copy.deepcopy(self.topology)
        clone = copy.deepcopy({r["id"]: r for r in topology["routes"]}["r-hpc-fl"])
        clone["id"] = "r-hpc-fl-alt"
        topology["routes"].append(clone)
        with self.assertRaises(ValueError) as ctx:
            self.rebind(topology=topology)
        self.assertIn("Exactly one explicit directed route required for hpc -> front-left",
                      str(ctx.exception))

    def test_refuses_dependency_when_only_the_reverse_route_is_declared(self):
        """Routes are directed: a front-left -> hpc route must not satisfy the
        hpc -> front-left dependency (no inferred reverse path)."""
        topology = copy.deepcopy(self.topology)
        for route in topology["routes"]:
            if route["id"] == "r-hpc-fl":
                route["source"], route["destination"] = "front-left", "hpc"
        with self.assertRaises(ValueError) as ctx:
            self.rebind(topology=topology)
        self.assertIn("Exactly one explicit directed route required for hpc -> front-left",
                      str(ctx.exception))

    def test_refuses_dependency_when_no_route_is_declared(self):
        topology = copy.deepcopy(self.topology)
        topology["routes"] = [r for r in topology["routes"] if r["id"] != "r-hpc-fl"]
        with self.assertRaises(ValueError) as ctx:
            self.rebind(topology=topology)
        self.assertIn("Exactly one explicit directed route required", str(ctx.exception))

    def test_refuses_when_topology_bytes_do_not_match_the_caller_pin(self):
        """The caller supplies the pins; a tampered topology must not be bound
        even though the graph itself is otherwise consistent."""
        topology = copy.deepcopy(self.topology)
        topology["id"] = "genesis-reference-renamed"
        with self.assertRaises(ValueError):
            self.bind(topology=topology, catalog=self.catalog)

    def test_refuses_dependency_naming_an_unallocated_service(self):
        """A dependency that does not resolve to an allocated service id is a
        refusal with the caller-facing ValueError type, never a KeyError that
        escapes the binder and never a fabricated binding."""
        project = copy.deepcopy(self.project)
        project["services"].append({"id": "ghost.consumer", "ecu": "cabin",
                                    "requires": ["not.a.service"]})
        with self.assertRaises(ValueError):
            self.rebind(project=project)


class GenesisDeploymentMainTests(Binder):
    """CLI refusal surface. ``check_source`` shells out to git, so it is
    replaced with a no-op double; no repository, toolchain or device is
    touched and nothing is executed."""

    def write_inputs(self, base):
        paths = {}
        for name, record in (("project", self.project), ("topology", self.topology),
                             ("catalog", self.catalog)):
            path = base / (name + ".json")
            path.write_text(json.dumps(record, sort_keys=True), encoding="utf-8")
            paths[name] = (path, hashlib.sha256(path.read_bytes()).hexdigest())
        return paths

    def run_main(self, argv, patches=None):
        out, err = io.StringIO(), io.StringIO()
        saved = list(sys.argv)
        sys.argv = ["genesis_deployment", *argv]
        try:
            with contextlib.ExitStack() as stack:
                for target, value in (patches or {}).items():
                    stack.enter_context(mock.patch.object(gd, target, value))
                stack.enter_context(mock.patch("sys.stdout", out))
                stack.enter_context(mock.patch("sys.stderr", err))
                code = gd.main()
        finally:
            sys.argv = saved
        return code, out.getvalue(), err.getvalue()

    def test_main_emits_one_json_plan_and_no_execution_claim(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            pins = self.write_inputs(base)
            code, out, err = self.run_main(
                ["--source", str(base), "--commit", REVISION,
                 "--project", str(pins["project"][0]), "--project-sha256", pins["project"][1],
                 "--topology", str(pins["topology"][0]), "--topology-sha256", pins["topology"][1],
                 "--catalog", str(pins["catalog"][0]), "--catalog-sha256", pins["catalog"][1]],
                patches={"check_source": lambda *a, **k: None})
            self.assertEqual(0, code, err)
            record = json.loads(out)
            self.assertEqual("zarc.genesis-deployment-plan/1", record["schema"])
            self.assertEqual("NOT RUN", record["network_execution"])
            self.assertEqual({"project": pins["project"][1],
                              "topology": pins["topology"][1],
                              "catalog": pins["catalog"][1]}, record["input_sha256"])

    def test_main_refuses_pinned_input_whose_bytes_changed(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            pins = self.write_inputs(base)
            pins["topology"][0].write_text(pins["topology"][0].read_text() + " ",
                                           encoding="utf-8")
            code, out, err = self.run_main(
                ["--source", str(base), "--commit", REVISION,
                 "--project", str(pins["project"][0]), "--project-sha256", pins["project"][1],
                 "--topology", str(pins["topology"][0]), "--topology-sha256", pins["topology"][1],
                 "--catalog", str(pins["catalog"][0]), "--catalog-sha256", pins["catalog"][1]],
                patches={"check_source": lambda *a, **k: None})
            self.assertEqual(2, code)
            self.assertEqual("", out)
            self.assertTrue(err.startswith("Genesis deployment allocation refused: "))


if __name__ == "__main__":
    unittest.main()
