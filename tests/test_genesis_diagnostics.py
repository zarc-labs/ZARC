# SPDX-License-Identifier: Apache-2.0
"""Refusal and correspondence tests for the Genesis bench diagnostics module.

Contract basis (module docstring of engineering.simulation.genesis_diagnostics
and the PR #1738 claim "tighten diagnostic refusal and allocation
correspondence"):

* every pinned input is checked by sha256 identity over exact bytes, not by
  size or shape;
* the association record must carry exactly the six documented fields;
* JSON inputs with duplicate members, floats or nonfinite constants refuse;
* deployment allocation rows must correspond bijectively to enabled
  composition nodes and mirror their hosted service sets;
* service bindings must correspond exactly to declared external
  dependencies (endpoints included);
* the capture report must be re-derivable byte-for-byte from the pinned
  raw capture, so caller-written observations refuse.

Each refusal rule is paired with an accepted positive control built from the
same fixture. Expected values come from the documented contracts and from
structure recomputed in the tests (hashlib, set algebra), never by copying
literals out of the implementation.
"""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from engineering.simulation import genesis_diagnostics as gd
from engineering.simulation.genesis_capture import inspect as capture_inspect

PREFIX = "ZARC-GENESIS-HPC "
COMMIT = hashlib.sha256(b"genesis-source-commit").hexdigest()[:40]
RUN_ID = "gen-run-1"
ZERO = [0, 0, 0, 0, 0]
ACKED = [True, True, True, True, True]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def cap_bytes(rounds, trailing=False):
    """Genesis central UART lines honouring the producer rules of
    engineering.simulation.genesis_capture.inspect (boot marker first, one
    sequence at a time, ack commands matching the declared bench logic)."""
    lines = [PREFIX + "READY zones=5"]
    for seq, (values, acked) in enumerate(rounds, 1):
        complete = all(value is not None for value in values)
        warning = complete and bool(values[0] or values[1])
        for zone, value in enumerate(values, 1):
            if value is None:
                lines.append(PREFIX + "UNAVAILABLE seq=%d zone=%d" % (seq, zone))
            else:
                lines.append(PREFIX + "SAMPLE seq=%d zone=%d value=%d" % (seq, zone, value))
        for zone, value in enumerate(values, 1):
            if value is None:
                continue
            command = 0 if not complete else (int(warning) if zone == 5 else value)
            tag = "ACK" if acked[zone - 1] else "NO_ACK"
            lines.append(PREFIX + "%s seq=%d zone=%d led=%d" % (tag, seq, zone, command))
        lines.append(PREFIX + "ROUND seq=%d complete=%d warning=%d"
                     % (seq, int(complete), int(warning)))
    if trailing:
        lines.append(PREFIX + "SAMPLE seq=%d zone=1 value=0" % (len(rounds) + 1))
    return ("\n".join(lines) + "\n").encode("ascii")


def valid_plan():
    hosted = {"front-left": ["svc-a"], "front-right": ["svc-fr"], "rear-left": ["svc-rl"],
              "rear-right": ["svc-rr"], "cabin": ["svc-cabin"], "hpc": ["svc-hpc"],
              "spare-ecu": ["svc-x"]}
    nodes = []
    for name, services in hosted.items():
        row = {"id": name, "enabled": name != "spare-ecu",
               "services": [{"id": s, "ecu": name} for s in services],
               "external_dependencies": []}
        nodes.append(row)
    nodes[1]["external_dependencies"] = [
        {"consumer": "svc-fr", "provider": "svc-a", "provider_ecu": "front-left", "state": "UNBOUND"},
        {"consumer": "svc-fr", "provider": "svc-x", "provider_ecu": "spare-ecu", "state": "UNBOUND"}]
    required = ("front-left", "front-right", "rear-left", "rear-right", "cabin", "hpc")
    allocations = [{"node": n, "profile": "profile-" + n,
                    "provider": "qemu" if n == "hpc" else "renode",
                    "processor": "cpu-1", "os": "linux" if n == "hpc" else "zephyr",
                    "target": "target-" + n,
                    "firmware_sha256": sha(b"firmware-" + n.encode("ascii")),
                    "services": hosted[n]} for n in required]
    bindings = [
        {"provider": "svc-a", "consumer": "svc-fr", "source": "front-left",
         "destination": "front-right", "state": "ALLOCATED_NOT_EXECUTED",
         "route": "r1", "networks": ["n1", "n2"], "gateways": ["hpc"]},
        {"provider": "svc-x", "consumer": "svc-fr", "source": "spare-ecu",
         "destination": "front-right", "state": "UNAVAILABLE_DISABLED_NODE", "route": None}]
    not_run = "NOT RUN"
    return {
        "schema": "zarc.genesis-deployment-plan/1", "source_commit": COMMIT,
        "architecture": "zonal", "kind": "EV",
        "hardware_check": {"schema": "zarc.reference-topology-check/1",
                           "topology": "topo-ref", "topology_sha256": sha(b"topo"),
                           "catalog_sha256": sha(b"catalog"), "ecu_count": 6,
                           "network_count": 2, "route_count": 1, "provider_count": 2,
                           "configuration_check": "PASS", "execution": not_run,
                           "acceptance": not_run, "conformance": "C0",
                           "authority": "CALLER_PINNED_NOT_AUTHENTICATED"},
        "allocations": allocations, "service_bindings": bindings,
        "local_composition": {
            "schema": "zarc.distributed-topology-plan/1", "source_commit": COMMIT,
            "architecture": "zonal", "kind": "EV", "nodes": nodes,
            "scope": "PER_ECU_CANDIDATE_COMPOSITION_WITHOUT_REMOTE_SERVICE_TRANSPORT",
            "network_execution": not_run, "deployment": not_run,
            "physical_hardware": not_run, "acceptance": not_run},
        "scope": "CONFIGURATION_ALLOCATION_ONLY", "network_execution": not_run,
        "deployment": not_run, "acceptance": not_run,
        "input_sha256": {"project": sha(b"project"), "topology": sha(b"topology"),
                         "catalog": sha(b"catalog")}}


def make_inputs(rounds=None, trailing=False, plan=None, report_mut=None, assoc_mut=None):
    """Build one internally consistent pinned evidence set; tamper hooks are
    applied to freshly computed payloads and every affected digest is
    recomputed, so refusals exercise schema/behaviour and not stale pins."""
    raw_capture = cap_bytes(rounds if rounds is not None else [(ZERO, ACKED)], trailing)
    derived = capture_inspect(raw_capture, sha(raw_capture))
    report = copy.deepcopy(derived)
    if report_mut is not None:
        report_mut(report)
    raw_report = json.dumps(report, sort_keys=True).encode("ascii")
    raw_plan = json.dumps(plan if plan is not None else valid_plan(), sort_keys=True).encode("ascii")
    assoc = {"schema": "zarc.genesis-diagnostic-input/1", "run_id": RUN_ID,
             "source_commit": COMMIT, "capture_sha256": sha(raw_capture),
             "capture_report_sha256": sha(raw_report),
             "deployment_plan_sha256": sha(raw_plan)}
    if assoc_mut is not None:
        assoc_mut(assoc)
    raw_assoc = json.dumps(assoc, sort_keys=True).encode("ascii")
    return {"assoc_raw": raw_assoc, "assoc_sha": sha(raw_assoc), "capture_raw": raw_capture,
            "report_raw": raw_report, "plan_raw": raw_plan, "derived": derived, "assoc": assoc}


def diagnose(inp):
    return gd.diagnose(inp["assoc_raw"], inp["assoc_sha"], inp["capture_raw"],
                       inp["report_raw"], inp["plan_raw"])


class DigestIdentityTests(unittest.TestCase):
    """check_bytes pins identity (sha256 over exact bytes), never size or shape."""

    def test_accepts_exact_pinned_bytes(self):
        raw = b'{"a":1}\n'
        gd.check_bytes(raw, sha(raw), 4096, "association")  # must not raise

    def test_refuses_same_length_different_bytes(self):
        original = b'"value":0'
        swapped = b'"value":1'  # identical length, different identity
        self.assertEqual(len(original), len(swapped))
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.check_bytes(swapped, sha(original), 4096, "capture")
        self.assertEqual(str(ctx.exception), "capture digest mismatch")

    def test_refuses_length_only_change_under_old_pin(self):
        original = b'"run_id": "x"'
        padded = original + b" "  # length changed, human-visible identity kept
        with self.assertRaises(gd.DiagnosticRefusal):
            gd.check_bytes(padded, sha(original), 4096, "association")

    def test_refuses_malformed_pin_shape(self):
        raw = b"x"
        for pin in (sha(raw).upper(), sha(raw)[:63], sha(raw) + "0", "z" * 64):
            with self.assertRaises(gd.DiagnosticRefusal) as ctx:
                gd.check_bytes(raw, pin, 4096, "capture")
            self.assertEqual(str(ctx.exception), "capture digest mismatch")

    def test_refuses_empty_and_non_bytes_payloads(self):
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.check_bytes(b"", sha(b""), 4096, "capture")
        self.assertEqual(str(ctx.exception), "capture size")
        with self.assertRaises(gd.DiagnosticRefusal):
            gd.check_bytes(sha(b"").encode("ascii"), sha(b""), 4096, "capture")


class JsonDisciplineTests(unittest.TestCase):
    def test_duplicate_member_refuses(self):
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.decode(b'{"a": 1, "b": 2, "a": 3}')
        self.assertEqual(str(ctx.exception), "JSON object member name: duplicate JSON member; expected each key exactly once per object")

    def test_float_refuses(self):
        with self.assertRaises(gd.DiagnosticRefusal):
            gd.decode(b'{"a": 1.5}')

    def test_nonfinite_constants_refuse(self):
        for raw in (b'{"a": NaN}', b'{"a": Infinity}', b'{"a": -Infinity}'):
            with self.assertRaises(gd.DiagnosticRefusal):
                gd.decode(raw)

    def test_integer_only_document_accepts(self):
        self.assertEqual(gd.decode(b'{"a": 1, "b": true, "c": null}'),
                         {"a": 1, "b": True, "c": None})


class ReadRegularTests(unittest.TestCase):
    def test_accepts_small_regular_file(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "in.json"
            path.write_bytes(b'{"a":1}')
            self.assertEqual(gd.read_regular(path, 4096), b'{"a":1}')

    def test_refuses_empty_file(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "empty.json"
            path.write_bytes(b"")
            with self.assertRaises(gd.DiagnosticRefusal):
                gd.read_regular(path, 4096)

    def test_refuses_directory_and_oversize(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(gd.DiagnosticRefusal) as ctx:
                gd.read_regular(Path(temp), 4096)
            self.assertEqual(str(ctx.exception), "regular input file required")
            big = Path(temp) / "big.json"
            big.write_bytes(b"x" * (gd.MAX_ASSOCIATION + 1))
            with self.assertRaises(gd.DiagnosticRefusal) as ctx:
                gd.read_regular(big, gd.MAX_ASSOCIATION)
            self.assertEqual(str(ctx.exception), "input size exceeds bound")


class AssociationRecordTests(unittest.TestCase):
    def _raw(self, assoc):
        raw = json.dumps(assoc, sort_keys=True).encode("ascii")
        return raw, sha(raw)

    def test_accepts_exact_documented_fields(self):
        record = gd.association(*self._raw(make_inputs()["assoc"]))
        self.assertEqual(record, make_inputs()["assoc"])

    def test_refuses_extra_field(self):
        assoc = dict(make_inputs()["assoc"], extra="x")
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.association(*self._raw(assoc))
        self.assertEqual(str(ctx.exception), "association fields")

    def test_refuses_missing_field(self):
        assoc = {k: v for k, v in make_inputs()["assoc"].items() if k != "run_id"}
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.association(*self._raw(assoc))
        self.assertEqual(str(ctx.exception), "association fields")

    def test_refuses_bad_commit_length(self):
        assoc = dict(make_inputs()["assoc"], source_commit=COMMIT[:39])
        self.assertEqual(len(assoc["source_commit"]), 39)  # length differs, shape "looks hex"
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.association(*self._raw(assoc))
        self.assertEqual(str(ctx.exception), "association.schema/run_id/source_commit: association identity; expected schema zarc.genesis-diagnostic-input/1, an IDENTITY run_id and a 40-hex git source_commit")

    def test_refuses_uppercase_commit(self):
        assoc = dict(make_inputs()["assoc"], source_commit=COMMIT.upper())
        with self.assertRaises(gd.DiagnosticRefusal):
            gd.association(*self._raw(assoc))

    def test_refuses_short_pin(self):
        assoc = dict(make_inputs()["assoc"], capture_sha256="ab12" * 15 + "abc")
        self.assertEqual(len(assoc["capture_sha256"]), 63)
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.association(*self._raw(assoc))
        self.assertEqual(str(ctx.exception), "association.capture_sha256/capture_report_sha256/deployment_plan_sha256: association pins; expected a 64-hex sha256 digest in each field")

    def test_refuses_duplicate_member_end_to_end(self):
        inp = make_inputs()
        injected = inp["assoc_raw"].replace(
            b'"run_id": "%s"' % RUN_ID.encode("ascii"),
            b'"run_id": "%s", "run_id": "%s"' % (RUN_ID.encode("ascii"), RUN_ID.encode("ascii")), 1)
        self.assertNotEqual(injected, inp["assoc_raw"])
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.association(injected, sha(injected))
        self.assertEqual(str(ctx.exception), "JSON object member name: duplicate JSON member; expected each key exactly once per object")


class AllocationCorrespondenceTests(unittest.TestCase):
    """check_deployment: allocation rows mirror enabled composition nodes."""

    def test_accepts_matching_plan(self):
        allocations, bindings = gd.check_deployment(valid_plan(), COMMIT)
        self.assertEqual(sorted(allocations), ["cabin", "front-left", "front-right",
                                               "hpc", "rear-left", "rear-right"])
        self.assertEqual(bindings[("svc-a", "svc-fr")][1]["route"], "r1")

    def _mutated_plan(self, mutate):
        plan = copy.deepcopy(valid_plan())
        mutate(plan)
        return plan

    def test_refuses_allocation_row_without_composition_counterpart(self):
        def add_ghost(plan):
            plan["allocations"].append(dict(plan["allocations"][0], node="ghost-node"))
            plan["hardware_check"]["ecu_count"] = 7
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.check_deployment(self._mutated_plan(add_ghost), COMMIT)
        self.assertEqual(str(ctx.exception), "unknown or duplicate allocation")

    def test_refuses_allocation_for_disabled_node(self):
        def allocate_disabled(plan):
            row = {"node": "spare-ecu", "profile": "profile-spare", "provider": "renode",
                   "processor": "cpu-1", "os": "zephyr", "target": "target-spare",
                   "firmware_sha256": sha(b"firmware-spare"), "services": ["svc-x"]}
            plan["allocations"].append(row)
            plan["hardware_check"]["ecu_count"] = 7
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.check_deployment(self._mutated_plan(allocate_disabled), COMMIT)
        self.assertEqual(str(ctx.exception), "unknown or duplicate allocation")

    def test_refuses_duplicate_allocation_row(self):
        def duplicate(plan):
            plan["allocations"].append(copy.deepcopy(plan["allocations"][0]))
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.check_deployment(self._mutated_plan(duplicate), COMMIT)
        self.assertEqual(str(ctx.exception), "unknown or duplicate allocation")

    def test_refuses_missing_allocation_for_enabled_node(self):
        def drop(plan):
            plan["allocations"] = [r for r in plan["allocations"] if r["node"] != "cabin"]
            plan["hardware_check"]["ecu_count"] = 5
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.check_deployment(self._mutated_plan(drop), COMMIT)
        self.assertEqual(str(ctx.exception), "enabled hardware allocation mismatch")

    def test_refuses_service_allocation_mismatch(self):
        def lie(plan):
            plan["allocations"][1]["services"] = ["svc-fr", "svc-phantom"]
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.check_deployment(self._mutated_plan(lie), COMMIT)
        self.assertEqual(str(ctx.exception), "allocation.services vs composition node services: service allocation mismatch; expected the allocation to list exactly the services composed on that node")

    def test_refuses_missing_declared_service(self):
        def omit(plan):
            plan["allocations"][0]["services"] = []
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.check_deployment(self._mutated_plan(omit), COMMIT)
        self.assertEqual(str(ctx.exception), "allocation.services vs composition node services: service allocation mismatch; expected the allocation to list exactly the services composed on that node")

    def test_refuses_wrong_provider_for_required_node(self):
        def swap(plan):
            plan["allocations"][5]["provider"] = "vmware"
            plan["hardware_check"]["provider_count"] = 2
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.check_deployment(self._mutated_plan(swap), COMMIT)
        self.assertEqual(str(ctx.exception),
                         "incorrect Genesis provider or empty service allocation")

    def test_refuses_ecu_count_contradiction(self):
        def inflate(plan):
            plan["hardware_check"]["ecu_count"] = 7
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.check_deployment(self._mutated_plan(inflate), COMMIT)
        self.assertEqual(str(ctx.exception), "enabled hardware allocation mismatch")

    def test_refuses_missing_required_zone_node(self):
        def remove_cabin(plan):
            plan["local_composition"]["nodes"] = [
                row for row in plan["local_composition"]["nodes"] if row["id"] != "cabin"]
            plan["allocations"] = [r for r in plan["allocations"] if r["node"] != "cabin"]
            plan["hardware_check"]["ecu_count"] = 5
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.check_deployment(self._mutated_plan(remove_cabin), COMMIT)
        self.assertEqual(str(ctx.exception), "Genesis node or service inventory")

    def test_refuses_duplicate_allocation_service_ids(self):
        def duplicate(plan):
            plan["allocations"][0]["services"] = ["svc-a", "svc-a"]
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.check_deployment(self._mutated_plan(duplicate), COMMIT)
        self.assertEqual(str(ctx.exception), "allocation services")

    def test_accepts_direct_route_without_gateway(self):
        plan = copy.deepcopy(valid_plan())
        plan["service_bindings"][0]["networks"] = ["n1"]
        plan["service_bindings"][0]["gateways"] = []  # zero gateways for a one-network route
        plan["hardware_check"]["network_count"] = 1
        allocations, bindings = gd.check_deployment(plan, COMMIT)
        self.assertEqual(len(allocations), 6)


class BindingCorrespondenceTests(unittest.TestCase):
    def _mutated_plan(self, mutate):
        plan = copy.deepcopy(valid_plan())
        mutate(plan)
        return plan

    def test_refuses_binding_endpoints_not_matching_dependency(self):
        def swap(plan):
            plan["service_bindings"][0]["destination"] = "cabin"
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.check_deployment(self._mutated_plan(swap), COMMIT)
        self.assertEqual(str(ctx.exception),
                         "binding does not correspond to a declared dependency")

    def test_refuses_missing_binding_for_declared_dependency(self):
        def drop(plan):
            plan["service_bindings"] = [plan["service_bindings"][0]]
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.check_deployment(self._mutated_plan(drop), COMMIT)
        self.assertEqual(str(ctx.exception), "missing remote service binding")

    def test_refuses_invented_binding(self):
        def invent(plan):
            plan["service_bindings"].append(
                {"provider": "svc-rl", "consumer": "svc-cabin", "source": "rear-left",
                 "destination": "cabin", "state": "ALLOCATED_NOT_EXECUTED",
                 "route": "r9", "networks": ["n1"], "gateways": []})
            plan["hardware_check"]["route_count"] = 2
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.check_deployment(self._mutated_plan(invent), COMMIT)
        self.assertEqual(str(ctx.exception),
                         "binding does not correspond to a declared dependency")

    def test_refuses_invalid_route_chain(self):
        def broken_chain(plan):
            plan["service_bindings"][0]["gateways"] = []  # 2 networks need exactly 1 gateway
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.check_deployment(self._mutated_plan(broken_chain), COMMIT)
        self.assertEqual(str(ctx.exception), "service_bindings[].networks/gateways: invalid route chain; expected at least one network, one gateway fewer than the networks, gateways drawn from the allocated ECUs and neither endpoint a gateway")

    def test_refuses_gateway_equal_to_endpoint(self):
        def endpoint_as_gateway(plan):
            plan["service_bindings"][0]["gateways"] = ["front-left"]
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.check_deployment(self._mutated_plan(endpoint_as_gateway), COMMIT)
        self.assertEqual(str(ctx.exception), "service_bindings[].networks/gateways: invalid route chain; expected at least one network, one gateway fewer than the networks, gateways drawn from the allocated ECUs and neither endpoint a gateway")

    def test_refuses_disabled_binding_with_route(self):
        def route_on_disabled(plan):
            plan["service_bindings"][1]["route"] = "r2"
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.check_deployment(self._mutated_plan(route_on_disabled), COMMIT)
        self.assertEqual(str(ctx.exception), "service_bindings[].state/route/source/destination: invalid disabled-node binding; expected state UNAVAILABLE_DISABLED_NODE, a null route and no allocated endpoint pair")

    def test_refuses_route_name_reuse_with_different_shape(self):
        def collide(plan):
            # second dependency bound on the same route name but different endpoints
            plan["local_composition"]["nodes"][0]["external_dependencies"] = [
                {"consumer": "svc-a", "provider": "svc-rr", "provider_ecu": "rear-right",
                 "state": "UNBOUND"}]
            plan["service_bindings"].append(
                {"provider": "svc-rr", "consumer": "svc-a", "source": "rear-right",
                 "destination": "front-left", "state": "ALLOCATED_NOT_EXECUTED",
                 "route": "r1", "networks": ["n1", "n2"], "gateways": ["hpc"]})
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            gd.check_deployment(self._mutated_plan(collide), COMMIT)
        self.assertEqual(str(ctx.exception), "service_bindings[].route reused with a different endpoint/network/gateway shape: contradictory route allocation; expected one route name to keep one network chain")


class DiagnoseRefusalTests(unittest.TestCase):
    def test_accepts_fully_pinned_consistent_evidence(self):
        out = diagnose(make_inputs())
        self.assertEqual(out["schema"], "zarc.genesis-diagnostics/1")
        self.assertEqual(out["run_id"], RUN_ID)
        self.assertEqual(out["source_commit"], COMMIT)
        self.assertEqual(out["assessment"], "NO_LISTED_ISSUES_IN_COMPLETED_ROUNDS")
        self.assertEqual(out["completed_rounds"], 1)
        self.assertEqual(out["acceptance"], "NOT RUN")
        self.assertEqual(sorted(out["allocation_correlations"]),
                         ["cabin", "front-left", "front-right", "rear-left", "rear-right"])
        self.assertEqual(out["findings"], [])
        self.assertEqual(out["provenance"]["producer_authenticity"], "NOT_ESTABLISHED")
        self.assertEqual(out["provenance"]["capture_to_deployment_execution_binding"],
                         "NOT_ESTABLISHED")
        front = out["allocation_correlations"]["front-left"]
        self.assertEqual(front["allocated_services"], ["svc-a"])
        self.assertEqual([b["positions"] for b in front["related_bindings"]
                          if b["provider_service"] == "svc-a"], [["provider_node"]])
        self.assertEqual(out["allocation_correlations"]["cabin"]["related_bindings"], [])

    def test_refuses_capture_tamper_of_same_length(self):
        inp = make_inputs()
        tampered = inp["capture_raw"].replace(b"value=0", b"value=1", 1)
        self.assertEqual(len(tampered), len(inp["capture_raw"]))
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            diagnose(dict(inp, capture_raw=tampered))  # pin still names the original bytes
        self.assertEqual(str(ctx.exception), "capture digest mismatch")

    def test_refuses_capture_length_change(self):
        inp = make_inputs()
        with self.assertRaises(gd.DiagnosticRefusal):
            diagnose(dict(inp, capture_raw=inp["capture_raw"] + b"\n"))

    def test_refuses_caller_written_capture_report(self):
        # Report is freshly pinned so its own digest passes; it must still
        # refuse because it no longer re-derives from the pinned raw capture.
        def flip(report):
            report["rounds"][0]["warning"] = True
        inp = make_inputs(report_mut=flip)
        self.assertEqual(sha(inp["report_raw"]), inp["assoc"]["capture_report_sha256"])
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            diagnose(inp)
        self.assertEqual(str(ctx.exception), "capture report differs from raw capture")

    def test_refuses_foreign_report_schema(self):
        def foreign(report):
            report["schema"] = "zarc.some-other-capture/1"
        inp = make_inputs(report_mut=foreign)
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            diagnose(inp)
        self.assertEqual(str(ctx.exception), "capture_report.schema 'zarc.some-other-capture/1': unsupported capture schema; expected 'zarc.genesis-native-capture/1' in a JSON object")

    def test_refuses_stale_association_pin(self):
        inp = make_inputs()
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            diagnose(dict(inp, plan_raw=inp["plan_raw"] + b"\n"))
        self.assertEqual(str(ctx.exception), "deployment plan digest mismatch")

    def test_refuses_invalid_deployment_under_valid_pins(self):
        inp = make_inputs()
        broken = copy.deepcopy(valid_plan())
        broken["allocations"].append(dict(broken["allocations"][2], node="ghost"))
        broken["hardware_check"]["ecu_count"] = 7
        raw_plan = json.dumps(broken, sort_keys=True).encode("ascii")
        assoc = dict(inp["assoc"], deployment_plan_sha256=sha(raw_plan))
        raw_assoc = json.dumps(assoc, sort_keys=True).encode("ascii")
        diagnose_input = {"assoc_raw": raw_assoc, "assoc_sha": sha(raw_assoc),
                          "capture_raw": inp["capture_raw"], "report_raw": inp["report_raw"],
                          "plan_raw": raw_plan}
        with self.assertRaises(gd.DiagnosticRefusal) as ctx:
            diagnose(diagnose_input)
        self.assertEqual(str(ctx.exception), "unknown or duplicate allocation")


class RoundFindingTests(unittest.TestCase):
    """inspect_rounds emits an observation finding exactly when the pinned
    capture shows the gap; a clean round emits none."""

    def _codes(self, out):
        return [row["code"] for row in out["findings"]]

    def test_unavailable_zone_reports_sample_gap(self):
        inp = make_inputs(rounds=[([0, 0, None, 0, 0], ACKED)])
        out = diagnose(inp)
        self.assertEqual(sorted(self._codes(out)),
                         ["ROUND_SAMPLE_INCOMPLETE", "ZONE_SAMPLE_UNAVAILABLE"])
        zone = [row for row in out["findings"] if row["code"] == "ZONE_SAMPLE_UNAVAILABLE"][0]
        self.assertEqual(zone["zone"], "rear-left")
        self.assertEqual(out["assessment"], "OBSERVATION_GAPS_OR_ACK_FAILURES")
        self.assertEqual(out["rounds"][0]["unavailable_zones"], ["rear-left"])
        self.assertFalse(out["rounds"][0]["all_zones_observed"])

    def test_missing_led_acknowledgement_reports_failure(self):
        inp = make_inputs(rounds=[(ZERO, [False, True, True, True, True])])
        out = diagnose(inp)
        self.assertEqual(self._codes(out), ["LED_ACK_NOT_RECEIVED"])
        row = out["findings"][0]
        self.assertEqual(row["zone"], "front-left")
        self.assertEqual(row["observation"], {"command": 0, "acknowledged": False})
        self.assertEqual(out["rounds"][0]["failed_ack_zones"], ["front-left"])

    def test_no_completed_rounds_reports_gap(self):
        inp = make_inputs(rounds=[], trailing=True)
        out = diagnose(inp)
        self.assertEqual(sorted(self._codes(out)),
                         ["NO_COMPLETED_ROUNDS", "TRAILING_ROUND_INCOMPLETE"])
        self.assertEqual(out["completed_rounds"], 0)
        self.assertTrue(out["trailing_round_incomplete"])

    def test_clean_round_emits_no_findings(self):
        out = diagnose(make_inputs())
        self.assertEqual(out["findings"], [])
        self.assertEqual(out["rounds"], [{"sequence": 1, "unavailable_zones": [],
                                          "failed_ack_zones": [], "all_zones_observed": True,
                                          "reported_warning": False,
                                          "evidence": {
                                                       "artifact": "capture_report",
                                                       "pointer": "/rounds/0"}}])


class CliMainTests(unittest.TestCase):
    def _write(self, root, inp):
        paths = {}
        for key, name in (("assoc_raw", "association.json"), ("capture_raw", "capture.bin"),
                          ("report_raw", "report.json"), ("plan_raw", "plan.json")):
            path = root / name
            path.write_bytes(inp[key])
            paths[key] = path
        return paths

    def _argv(self, paths, sha_value):
        return ["genesis_diagnostics", "--association", str(paths["assoc_raw"]),
                "--association-sha256", sha_value, "--capture", str(paths["capture_raw"]),
                "--capture-report", str(paths["report_raw"]),
                "--deployment-plan", str(paths["plan_raw"])]

    def test_cli_accepts_consistent_evidence(self):
        inp = make_inputs()
        with tempfile.TemporaryDirectory() as temp:
            paths = self._write(Path(temp), inp)
            stdout, stderr = __import__("io").StringIO(), __import__("io").StringIO()
            argv = sys.argv
            sys.argv = self._argv(paths, inp["assoc_sha"])
            try:
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    code = gd.main()
            finally:
                sys.argv = argv
        self.assertEqual(code, 0)
        self.assertEqual(stderr.getvalue(), "")
        report = json.loads(stdout.getvalue())
        self.assertEqual(report["schema"], "zarc.genesis-diagnostics/1")
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_cli_refusal_emits_only_refusal_record(self):
        inp = make_inputs()
        with tempfile.TemporaryDirectory() as temp:
            paths = self._write(Path(temp), inp)
            stdout, stderr = __import__("io").StringIO(), __import__("io").StringIO()
            argv = sys.argv
            sys.argv = self._argv(paths, "0" * 64)  # well-formed pin, wrong identity
            try:
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    code = gd.main()
            finally:
                sys.argv = argv
        self.assertEqual(code, 2)
        self.assertEqual(stdout.getvalue(), "")  # never partial successful JSON
        refusal = json.loads(stderr.getvalue())
        self.assertEqual(refusal["status"], "REFUSED")
        self.assertEqual(refusal["schema"], "zarc.genesis-diagnostics-refusal/1")
        self.assertEqual(refusal["reason"], "association digest mismatch")
        self.assertEqual(refusal["acceptance"], "NOT RUN")


if __name__ == "__main__":
    unittest.main()
