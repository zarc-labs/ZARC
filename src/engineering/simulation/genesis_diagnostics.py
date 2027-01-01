# SPDX-License-Identifier: Apache-2.0
"""Read-only, deterministic Genesis bench diagnostics (GEN-WP-29/33).

Consumes the CLI JSON of genesis_capture and genesis_deployment, not live
state. An independently supplied association pin is required. The association
is a caller assertion, not a signature, producer identity or proof of execution.

CLI: python -m engineering.simulation.genesis_diagnostics --association FILE
     --association-sha256 HEX --capture FILE --capture-report FILE
     --deployment-plan FILE

The association's exact JSON fields are schema (zarc.genesis-diagnostic-input/1),
run_id, source_commit, capture_sha256, capture_report_sha256 and
deployment_plan_sha256. Hashes cover exact file bytes, including newlines.
The caller must obtain the association digest through a separate trusted
channel and authorize access to the selected evidence before invocation.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

INPUT_SCHEMA = "zarc.genesis-diagnostic-input/1"
OUTPUT_SCHEMA = "zarc.genesis-diagnostics/1"
CAPTURE_SCHEMA = "zarc.genesis-native-capture/1"
PLAN_SCHEMA = "zarc.genesis-deployment-plan/1"
ROLES = ("front-left", "front-right", "rear-left", "rear-right", "cabin")
REQUIRED_NODES = set(ROLES) | {"hpc"}
MAX_ASSOCIATION = 4096
MAX_CAPTURE = 32 * 1024 * 1024
MAX_REPORT = 8 * 1024 * 1024
MAX_PLAN = 8 * 1024 * 1024
MAX_BINDINGS = 8192
MAX_SERVICES = 256
MAX_NODES = 128
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,95}")
DIGEST = re.compile(r"[a-f0-9]{64}")
COMMIT = re.compile(r"[a-f0-9]{40}")


class DiagnosticRefusal(ValueError):
    """A fixed, safe reason for a rejected input."""


def require(condition, reason):
    if not condition:
        raise DiagnosticRefusal(reason)


def exact(value, keys, reason):
    require(type(value) is dict and set(value) == set(keys), reason)


def identity(value):
    return type(value) is str and ID.fullmatch(value) is not None


def digest(value):
    return type(value) is str and DIGEST.fullmatch(value) is not None


def bounded_rows(value, limit, reason):
    require(type(value) is list and len(value) <= limit, reason)
    return value


def unique_ids(value, limit, reason):
    rows = bounded_rows(value, limit, reason)
    require(all(identity(row) for row in rows) and len(set(rows)) == len(rows), reason)
    return set(rows)


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def check_bytes(raw, pin, maximum, name):
    require(type(raw) is bytes and 0 < len(raw) <= maximum, name + " size")
    require(digest(pin) and sha256(raw) == pin, name + " digest mismatch")


def no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "JSON object member name: duplicate JSON member; expected each key exactly once per object")
        result[key] = value
    return result


def refuse_constant(_value):
    raise DiagnosticRefusal("floating-point or nonfinite JSON value is outside these record schemas")


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def decode(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=no_duplicates,
                      parse_constant=refuse_constant, parse_float=refuse_constant)


def read_regular(path, maximum):
    """Bound reads and refuse nonregular inputs without waiting on a pipe."""
    path = Path(path)
    require(not path.is_symlink() and path.is_file(), "regular input file required")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as stream:
        require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), "regular input file required")
        data = stream.read(maximum + 1)
    require(0 < len(data) <= maximum, "input size exceeds bound")
    return data


def ref(artifact, pointer):
    """RFC 6901 pointer into a digest-identified input document."""
    return {"artifact": artifact, "pointer": pointer}


def association(raw, expected):
    check_bytes(raw, expected, MAX_ASSOCIATION, "association")
    record = decode(raw)
    exact(record, ("schema", "run_id", "source_commit", "capture_sha256",
                   "capture_report_sha256", "deployment_plan_sha256"), "association fields")
    require(record["schema"] == INPUT_SCHEMA and identity(record["run_id"])
            and type(record["source_commit"]) is str
            and COMMIT.fullmatch(record["source_commit"]), "association.schema/run_id/source_commit: association identity; expected schema zarc.genesis-diagnostic-input/1, an IDENTITY run_id and a 40-hex git source_commit")
    require(all(digest(record[key]) for key in ("capture_sha256", "capture_report_sha256",
                                               "deployment_plan_sha256")), "association.capture_sha256/capture_report_sha256/deployment_plan_sha256: association pins; expected a 64-hex sha256 digest in each field")
    return record


def check_deployment(plan, revision):
    """Check the allocation and remote dependency correspondence, not execution."""
    exact(plan, ("schema", "source_commit", "architecture", "kind", "hardware_check",
                 "allocations", "service_bindings", "local_composition", "scope",
                 "network_execution", "deployment", "acceptance", "input_sha256"),
          "deployment fields")
    require(plan["schema"] == PLAN_SCHEMA and plan["source_commit"] == revision
            and plan["architecture"] == "zonal"
            and plan["kind"] in ("EV", "ICE", "Hybrid", "Commercial")
            and plan["scope"] == "CONFIGURATION_ALLOCATION_ONLY"
            and all(plan[k] == "NOT RUN" for k in ("network_execution", "deployment", "acceptance")),
            "deployment identity or scope")
    pins = plan["input_sha256"]
    exact(pins, ("project", "topology", "catalog"), "deployment input pins")
    require(all(digest(v) for v in pins.values()), "invalid deployment input digest")
    hardware = plan["hardware_check"]
    exact(hardware, ("schema", "topology", "topology_sha256", "catalog_sha256",
                     "ecu_count", "network_count", "route_count", "provider_count",
                     "configuration_check", "execution", "acceptance", "conformance",
                     "authority"), "hardware check fields")
    require(hardware["schema"] == "zarc.reference-topology-check/1"
            and hardware["configuration_check"] == "PASS"
            and hardware["execution"] == hardware["acceptance"] == "NOT RUN"
            and hardware["conformance"] == "C0"
            and hardware["authority"] == "CALLER_PINNED_NOT_AUTHENTICATED"
            and identity(hardware["topology"])
            and all(digest(hardware[k]) for k in ("topology_sha256", "catalog_sha256")),
            "hardware check identity or scope")
    require(all(type(hardware[k]) is int and 0 <= hardware[k] <= 128 for k in
                ("ecu_count", "network_count", "route_count", "provider_count")),
            "local_composition.physical_hardware.ecu_count/network_count/route_count/provider_count: invalid hardware counts; expected an int in 0..128 for each")
    # Hardware check digests identify serialized objects; input_sha256 identifies
    # source file bytes. They are intentionally not compared as equivalent hashes.
    composition = plan["local_composition"]
    exact(composition, ("schema", "source_commit", "architecture", "kind", "nodes", "scope",
                        "network_execution", "deployment", "physical_hardware", "acceptance"),
          "composition fields")
    require(composition.get("schema") == "zarc.distributed-topology-plan/1"
            and composition.get("source_commit") == revision
            and composition.get("architecture") == "zonal"
            and composition.get("kind") == plan["kind"]
            and composition.get("scope") == "PER_ECU_CANDIDATE_COMPOSITION_WITHOUT_REMOTE_SERVICE_TRANSPORT"
            and all(composition.get(k) == "NOT RUN" for k in
                    ("network_execution", "deployment", "physical_hardware", "acceptance")),
            "composition identity or scope")
    nodes, services, dependencies = {}, {}, {}
    for row in bounded_rows(composition.get("nodes"), MAX_NODES, "composition nodes"):
        require(type(row) is dict and identity(row.get("id")) and type(row.get("enabled")) is bool,
                f"composition.nodes[].id/enabled: invalid composition node; expected an IDENTITY id and a bool enabled, got {type(row.get('id')).__name__}")
        node = row["id"]
        require(node not in nodes, f"composition.nodes[].id {node!r}: duplicate composition node; expected each node id once")
        nodes[node] = row["enabled"]
        for service in bounded_rows(row.get("services"), 8, "node services"):
            require(type(service) is dict and identity(service.get("id"))
                    and service.get("ecu") == node and service["id"] not in services,
                    "invalid composition service allocation")
            services[service["id"]] = node
        for dep in bounded_rows(row.get("external_dependencies"), MAX_BINDINGS, "node dependencies"):
            exact(dep, ("consumer", "provider", "provider_ecu", "state"), "dependency fields")
            require(all(identity(dep[k]) for k in ("consumer", "provider", "provider_ecu"))
                    and dep["state"] == "UNBOUND", "node.external_dependencies[].consumer/provider/provider_ecu/state: invalid composition dependency; expected an IDENTITY in each name and state UNBOUND")
            pair = (dep["provider"], dep["consumer"])
            require(pair not in dependencies and len(dependencies) < MAX_BINDINGS,
                    "duplicate or excessive remote dependencies")
            dependencies[pair] = (dep["provider_ecu"], node)
    require(len(services) <= MAX_SERVICES and REQUIRED_NODES <= set(nodes)
            and all(nodes[node] for node in REQUIRED_NODES), "Genesis node or service inventory")
    for (provider, consumer), (source, destination) in dependencies.items():
        require(source != destination and services.get(provider) == source
                and services.get(consumer) == destination, f"remote dependency {provider}->{consumer} declares provider_ecu {source!r} and consumer_ecu {destination!r}: inconsistent remote dependency; expected distinct ECUs holding the provider and the consumer service")

    allocations = {}
    for index, row in enumerate(bounded_rows(plan["allocations"], 64, "allocations")):
        exact(row, ("node", "profile", "provider", "processor", "os", "target",
                    "firmware_sha256", "services"), "allocation fields")
        require(all(identity(row[k]) for k in ("node", "profile", "provider", "processor",
                                               "os", "target"))
                and digest(row["firmware_sha256"]), f"allocations[{index}].node/profile/provider/processor/os/target/firmware_sha256: invalid allocation identity; expected an IDENTITY in each name and a 64-hex firmware digest")
        node = row["node"]
        require(node not in allocations and nodes.get(node) is True, "unknown or duplicate allocation")
        require(unique_ids(row["services"], 8, "allocation services")
                == {key for key, host in services.items() if host == node}, "allocation.services vs composition node services: service allocation mismatch; expected the allocation to list exactly the services composed on that node")
        if node in REQUIRED_NODES:
            expected = ("qemu", "linux") if node == "hpc" else ("renode", "zephyr")
            require((row["provider"].lower(), row["os"].lower()) == expected and row["services"],
                    "incorrect Genesis provider or empty service allocation")
        allocations[node] = (index, row)
    require(set(allocations) == {node for node, enabled in nodes.items() if enabled}
            and len(allocations) == hardware["ecu_count"], "enabled hardware allocation mismatch")

    bindings, route_shapes = {}, {}
    for index, row in enumerate(bounded_rows(plan["service_bindings"], MAX_BINDINGS, "bindings")):
        require(type(row) is dict, f"service_bindings[{index}]: invalid binding record; expected a JSON object")
        is_allocated = row.get("state") == "ALLOCATED_NOT_EXECUTED"
        fields = ("provider", "consumer", "source", "destination", "state", "route")
        exact(row, fields + (("networks", "gateways") if is_allocated else ()), "binding fields")
        require(all(identity(row[k]) for k in ("provider", "consumer", "source", "destination")),
                f"service_bindings[{index}].provider/consumer/source/destination: invalid binding identity; expected an IDENTITY name in each")
        pair = (row["provider"], row["consumer"])
        source, destination = row["source"], row["destination"]
        require(pair not in bindings and dependencies.get(pair) == (source, destination),
                "binding does not correspond to a declared dependency")
        if is_allocated:
            require(source in allocations and destination in allocations and identity(row["route"]),
                    "service_bindings[].source/destination/route: invalid allocated route; expected both endpoints present in the allocation set and an IDENTITY route name")
            networks = unique_ids(row["networks"], 128, "route networks")
            gateways = unique_ids(row["gateways"], 64, "route gateways")
            require(networks and len(gateways) == len(networks) - 1
                    and gateways <= set(allocations) and not ({source, destination} & gateways),
                    "service_bindings[].networks/gateways: invalid route chain; expected at least one network, one gateway fewer than the networks, gateways drawn from the allocated ECUs and neither endpoint a gateway")
            route_shape = (source, destination, tuple(row["networks"]), tuple(row["gateways"]))
            require(route_shapes.setdefault(row["route"], route_shape) == route_shape,
                    "service_bindings[].route reused with a different endpoint/network/gateway shape: contradictory route allocation; expected one route name to keep one network chain")
        else:
            require(row["state"] == "UNAVAILABLE_DISABLED_NODE" and row["route"] is None
                    and not (source in allocations and destination in allocations),
                    "service_bindings[].state/route/source/destination: invalid disabled-node binding; expected state UNAVAILABLE_DISABLED_NODE, a null route and no allocated endpoint pair")
        bindings[pair] = (index, row)
    require(set(bindings) == set(dependencies), "missing remote service binding")
    require(len(route_shapes) <= hardware["route_count"]
            and len({network for shape in route_shapes.values() for network in shape[2]})
            <= hardware["network_count"]
            and len({row["provider"] for _, row in allocations.values()}) == hardware["provider_count"],
            "hardware inventory counts contradict allocations")
    return allocations, bindings


def correlate(allocations, bindings):
    """Direct allocation and route associations only; not observed dependencies."""
    result = {}
    for role in ROLES:
        index, allocation = allocations[role]
        related = []
        for pair in sorted(bindings):
            binding_index, row = bindings[pair]
            positions = []
            if row["source"] == role:
                positions.append("provider_node")
            if row["destination"] == role:
                positions.append("consumer_node")
            if role in row.get("gateways", []):
                positions.append("gateway_node")
            if positions:
                related.append({"provider_service": row["provider"], "consumer_service": row["consumer"],
                                "source": row["source"], "destination": row["destination"],
                                "route": row["route"], "allocation_state": row["state"],
                                "positions": positions,
                                "evidence": ref("deployment_plan", "/service_bindings/" + str(binding_index))})
        result[role] = {
            "node": role, "allocated_services": sorted(allocation["services"]),
            "allocated_firmware_sha256": allocation["firmware_sha256"],
            "related_bindings": related,
            "evidence": ref("deployment_plan", "/allocations/" + str(index)),
            "classification": "CONFIGURATION_CORRELATION_NOT_OBSERVED_SERVICE_FAILURE",
        }
    return result


def finding(code, sequence, role, evidence, observation, uncertainty, follow_up):
    return {"code": code, "sequence": sequence, "zone": role,
            "classification": "CAPTURE_OBSERVATION",
            "observation": observation, "uncertainty": uncertainty,
            "suggested_inspection": follow_up,
            "allocation_correlation": role, "evidence": evidence}


def inspect_rounds(capture):
    findings, summaries = [], []
    for index, row in enumerate(capture["rounds"]):
        sequence = row["sequence"]
        pointer = "/rounds/" + str(index)
        unavailable, failed = [], []
        for zone_index, zone in enumerate(row["zones"]):
            role = zone["id"]
            zone_pointer = pointer + "/zones/" + str(zone_index)
            if zone["quality"] == "unavailable":
                unavailable.append(role)
                findings.append(finding(
                    "ZONE_SAMPLE_UNAVAILABLE", sequence, role,
                    [ref("capture_report", zone_pointer)],
                    {"quality": zone["quality"], "button": None, "led": None},
                    "Central report lacks this sample; ECU, link and sensor causes are not distinguished.",
                    "Inspect the zone console, capture path and communication diagnostics."))
            elif not zone["led"]["acknowledged"]:
                failed.append(role)
                findings.append(finding(
                    "LED_ACK_NOT_RECEIVED", sequence, role,
                    [ref("capture_report", zone_pointer + "/led")],
                    {"command": zone["led"]["command"], "acknowledged": False},
                    "Missing acknowledgement does not establish command delivery or actuator state.",
                    "Inspect independent GPIO readback and command/response traces."))
        if not row["all_zones_observed"]:
            findings.append(finding(
                "ROUND_SAMPLE_INCOMPLETE", sequence, None,
                [ref("capture_report", pointer + "/all_zones_observed")] +
                [ref("capture_report", pointer + "/zones/" + str(i))
                 for i, zone in enumerate(row["zones"]) if zone["quality"] == "unavailable"],
                {"unavailable_zones": unavailable, "warning": row["warning"]},
                "A false warning in an incomplete round is not proof of obstacle absence or safe operation.",
                "Recover missing samples and independently verify the bench response."))
        summaries.append({"sequence": sequence, "unavailable_zones": unavailable,
                          "failed_ack_zones": failed, "all_zones_observed": row["all_zones_observed"],
                          "reported_warning": row["warning"],
                          "evidence": ref("capture_report", pointer)})
    if capture["trailing_round_incomplete"]:
        findings.append(finding(
            "TRAILING_ROUND_INCOMPLETE", capture["completed_rounds"] + 1, None,
            [ref("capture_report", "/trailing_round_incomplete"),
             ref("capture_report", "/completed_rounds")],
            {"completed_rounds": capture["completed_rounds"]},
            "Partial round contents are not retained by the capture reader; affected zones are unknown.",
            "Retain the complete central log and repeat capture if authorized."))
    if not capture["completed_rounds"]:
        findings.append(finding(
            "NO_COMPLETED_ROUNDS", None, None, [ref("capture_report", "/completed_rounds")],
            {"completed_rounds": 0}, "No complete round is available for zone assessment.",
            "Obtain a completed capture; do not infer vehicle health from the boot marker."))
    return summaries, findings


def diagnose(association_raw, association_sha256, capture_raw, capture_report_raw,
             deployment_plan_raw):
    """Validate exact inputs before producing any findings or correlations."""
    source = association(association_raw, association_sha256)
    check_bytes(capture_raw, source["capture_sha256"], MAX_CAPTURE, "capture")
    check_bytes(capture_report_raw, source["capture_report_sha256"], MAX_REPORT, "capture report")
    check_bytes(deployment_plan_raw, source["deployment_plan_sha256"], MAX_PLAN, "deployment plan")
    # Reuse the producer's parser rather than accept caller-written observations.
    # This import is available after dependency PR #1734 is integrated.
    from .genesis_capture import inspect
    capture = decode(capture_report_raw)
    require(type(capture) is dict and capture.get("schema") == CAPTURE_SCHEMA,
            f"capture_report.schema {capture.get('schema')!r}: unsupported capture schema; expected {CAPTURE_SCHEMA!r} in a JSON object")
    derived = inspect(capture_raw, source["capture_sha256"])
    require(encode(capture) == encode(derived), "capture report differs from raw capture")
    require(all(tuple(zone["id"] for zone in row["zones"]) == ROLES for row in derived["rounds"])
            and derived["producer_authenticity"] == "NOT_ESTABLISHED"
            and derived["clock_order"] == "SEQUENCE_ONLY"
            and derived["observed_scope"] == "CAPTURED_CENTRAL_UDP_REPORTS_NOT_INDEPENDENT_GPIO_READBACK"
            and derived["acceptance"] == "NOT RUN", "capture.rounds[].zones/producer_authenticity/clock_order/observed_scope/acceptance: unsupported capture scope; expected the ROLES zone order per round, NOT_ESTABLISHED authenticity, SEQUENCE_ONLY clock order, the central-report observed scope and acceptance NOT RUN")
    plan = decode(deployment_plan_raw)
    allocations, bindings = check_deployment(plan, source["source_commit"])
    correlations = correlate(allocations, bindings)
    summaries, findings = inspect_rounds(derived)
    return {
        "schema": OUTPUT_SCHEMA,
        "run_id": source["run_id"],
        "source_commit": source["source_commit"],
        "provenance": {
            "association": {"sha256": association_sha256, "scope": "CALLER_ASSERTED_ASSOCIATION"},
            "capture": {"sha256": source["capture_sha256"], "scope": "CENTRAL_REPORT_BYTES"},
            "capture_report": {"sha256": source["capture_report_sha256"],
                               "scope": "RECOMPUTED_FROM_PINNED_CAPTURE"},
            "deployment_plan": {"sha256": source["deployment_plan_sha256"],
                                "scope": "PINNED_CONFIGURATION_RECORD"},
            "deployment_input_sha256": plan["input_sha256"],
            "producer_authenticity": "NOT_ESTABLISHED",
            "capture_to_deployment_execution_binding": "NOT_ESTABLISHED",
        },
        "method": "DETERMINISTIC_READ_ONLY_RULES",
        "scope": derived["observed_scope"],
        "clock_order": derived["clock_order"],
        "assessment": ("OBSERVATION_GAPS_OR_ACK_FAILURES" if findings
                       else "NO_LISTED_ISSUES_IN_COMPLETED_ROUNDS"),
        "completed_rounds": derived["completed_rounds"],
        "trailing_round_incomplete": derived["trailing_round_incomplete"],
        "rounds": summaries,
        "allocation_correlations": correlations,
        "findings": findings,
        "limitations": [
            "Association digest protects selected bytes; caller authorization and association correctness are external.",
            "Deployment input digests are recorded declarations; original project, topology and catalog are not revalidated here.",
            "No producer identity, firmware execution identity, independent GPIO state, packet loss cause, or service health is established.",
            "Only direct service allocations and declared route endpoints/gateways are correlated; transitive impact is not assessed.",
            "Sequence order is not a synchronized clock, latency measurement, or deterministic replay result.",
            "No live runtime access, artificial intelligence inference, command execution or acceptance decision is provided.",
        ],
        "acceptance": "NOT RUN",
    }


def main():
    parser = argparse.ArgumentParser(prog=__name__, description=__doc__, allow_abbrev=False)
    parser.add_argument("--association", required=True, type=Path)
    parser.add_argument("--association-sha256", required=True)
    parser.add_argument("--capture", required=True, type=Path)
    parser.add_argument("--capture-report", required=True, type=Path)
    parser.add_argument("--deployment-plan", required=True, type=Path)
    args = parser.parse_args()
    try:
        association_raw = read_regular(args.association, MAX_ASSOCIATION)
        association(association_raw, args.association_sha256)
        report = diagnose(association_raw, args.association_sha256,
                          read_regular(args.capture, MAX_CAPTURE),
                          read_regular(args.capture_report, MAX_REPORT),
                          read_regular(args.deployment_plan, MAX_PLAN))
        # Serialize fully before publishing; never emit partial successful JSON
        # on a validation refusal.
        output = encode(report)
    except DiagnosticRefusal as exc:
        print(encode({"schema": "zarc.genesis-diagnostics-refusal/1", "status": "REFUSED",
                      "reason": str(exc), "acceptance": "NOT RUN"}), file=sys.stderr)
        return 2
    except (ValueError, KeyError, TypeError, OSError, ImportError, RecursionError, OverflowError):
        # Do not expose source content, paths or arbitrary dependency exceptions.
        print(encode({"schema": "zarc.genesis-diagnostics-refusal/1", "status": "REFUSED",
                      "reason": "malformed input or unavailable capture reader",
                      "acceptance": "NOT RUN"}), file=sys.stderr)
        return 2
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
