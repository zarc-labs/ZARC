# SPDX-License-Identifier: Apache-2.0
"""Read-only communication projection; no automotive wire or physical claim."""
from copy import deepcopy

from .communication_console import observations as functional_observations
from .reference_socket_campaign import verify_delivery
from .reference_topology import fingerprint, digest
from .studio_virtual_graph import verify_virtual_graph

PROFILES = ("host-only", "functional-reference", "can", "canfd", "canxl",
            "lin", "flexray", "ethernet", "tsn", "isotp", "j1939", "canopen",
            "isobus", "virtual-kernel", "regression", "graph-virtual",
            "lin-pty", "tsn-taprio", "graph-regression")
GRAPH_PROFILES = ("graph-virtual", "graph-regression")
REGRESSION_PROFILES = ("regression", "graph-regression")
REQUIRED_SUPPLEMENTAL = ("ldf", "dbc", "flexray", "can_capture", "synchronized_capture")

NATIVE = {
    "can": ("communication_socketcan", "exchange"),
    "canfd": ("communication_socketcan", "exchange"),
    "canxl": ("communication_canxl", "exchange_virtual"),
    "isotp": ("diagnostic_isotp", "exchange"),
    "j1939": ("communication_j1939", "exchange_virtual"),
    "canopen": ("communication_canopen", "exchange_virtual"),
    "isobus": ("isobus_gateway", "exchange_virtual"),
    "lin-pty": ("studio_provider_inputs", "native_lin"),
    "tsn-taprio": ("studio_provider_inputs", "native_tsn"),
}
MODEL = ("lin", "flexray", "ethernet", "tsn")


def selected_protocols(profile):
    if type(profile) is not str or profile not in PROFILES:
        raise ValueError("unsupported communication profile")
    if profile == "virtual-kernel":
        return tuple(NATIVE)
    if profile in REGRESSION_PROFILES:
        return tuple(NATIVE) + MODEL
    return (profile,) if profile in NATIVE or profile in MODEL else ()


def load_database(path):
    import json
    from pathlib import Path
    p = Path(path)
    if not p.is_file() or p.is_symlink() or p.stat().st_size > 65536:
        raise ValueError("invalid signal database file")
    return json.loads(p.read_text(encoding="utf-8"))


def database_mapping(database, components):
    if database is None:
        return {}
    if type(database) is not dict or set(database) != {"schema", "signals"} or database["schema"] != "zarc.studio-signal-database/1":
        raise ValueError("invalid signal database")
    rows = database["signals"]
    if type(rows) is not list or len(rows) > 256:
        raise ValueError("invalid signal inventory")
    result = {}
    for row in rows:
        if type(row) is not dict or set(row) != {"source", "signal", "label"}:
            raise ValueError("invalid signal record")
        role, signal, label = row["source"], row["signal"], row["label"]
        if (not all(type(v) is str and 0 < len(v) <= 80 for v in (role, signal, label))
                or role not in components or signal not in components[role]["outputs"]
                or (role, signal) in result):
            raise ValueError("unallocated or duplicate signal")
        result[role, signal] = label
    return result


def model_probe(protocol):
    if protocol == "lin":
        from .lin import FrameProfile, ChecksumMode
        from .lin_cluster import LinCluster, ClusterBinding
        binding = ClusterBinding(FrameProfile(1, 1, ChecksumMode.ENHANCED),
                                 "sensor", ("controller", "observer"))
        cluster = LinCluster("controller", ("controller", "sensor", "observer"), (binding,))
        cluster.publish("sensor", 1, b"Z")
        a = cluster.run_slot("controller", 1, 10)
        b = cluster.run_slot("controller", 1, 10)
        return {"clock": "LIN_LOGICAL_NS", "received": a.result.payload.hex(),
                "subscribers": list(a.subscribers), "missing": b.result.status.name}
    if protocol == "flexray":
        from .communication_flexray import Slot, StaticSchedule
        schedule = StaticSchedule((Slot(1, "A", 0, 1, 4),))
        return {"clock": "FLEXRAY_LOGICAL_CYCLE", "cycle": 0,
                "received": schedule.observe("A", 1, 0, b"ZARC", valid=True).hex(),
                "invalid": schedule.observe("A", 1, 1, b"", valid=False)}
    if protocol == "tsn":
        from .tsn_gate import Entry, GateSchedule
        g = GateSchedule((Entry(1, 1000), Entry(2, 1000)), classes=2,
                         base_ns=100, rate_bps=10**9)
        return {"clock": "TSN_LOGICAL_NS", "observations": [
            {"time_ns": t, "synchronized_input": sync,
             "state": g.admit(0, t, 100, synchronized=sync)}
            for t, sync in ((300, True), (301, True), (1100, True), (2100, False))]}
    if protocol == "ethernet":
        return {"clock": "SESSION_LOGICAL_TICK", "phases": [
            {"phase": p["phase"], "link": p["snapshot"]["links"]["ethernet"],
             "delivered": [e for e in p["delivered"] if e["link"] == "ethernet"]}
            for p in functional_observations()]}
    raise ValueError("unsupported model")


def execute_providers(profile):
    from importlib import import_module
    results = {}
    native_cache = {}
    for protocol in selected_protocols(profile):
        native = protocol in NATIVE
        scope = "ISOLATED_VIRTUAL_PROVIDER" if native else "FUNCTIONAL_MODEL"
        try:
            if native:
                module, function = NATIVE[protocol]
                key = (module, function)
                if key not in native_cache:
                    native_cache[key] = getattr(import_module("." + module, __package__), function)()
                data = deepcopy(native_cache[key])
            else:
                data = model_probe(protocol)
            record = {"protocol": protocol, "scope": scope, "status": "COMPLETED",
                      "observation": data, "acceptance": "NOT RUN"}
            record_digest = fingerprint(record)
        except (ValueError, RuntimeError, OSError, ImportError, TypeError) as error:
            record = {"protocol": protocol, "scope": scope, "status": "FAILED_OR_UNAVAILABLE",
                      "error_type": type(error).__name__, "acceptance": "NOT RUN"}
            record_digest = fingerprint(record)
        results[protocol] = {"record": record, "sha256": record_digest}
    return results


# Existing candidates, not a declaration of execution or conformance.
CANDIDATES = (
    ("can", "communication_socketcan", "LINUX_VCAN"),
    ("canfd", "communication_socketcan", "LINUX_VCAN"),
    ("canxl", "communication_canxl", "LINUX_CANXL_VCAN"),
    ("lin", "lin_cluster / lin_peer_quality", "FUNCTIONAL_OR_PTY"),
    ("flexray", "communication_flexray / flexray SIL Kit", "EVENT_LEVEL_SIL"),
    ("ethernet", "communication_session", "FUNCTIONAL_MODEL"),
    ("tsn", "tsn_gate / tsn_linux", "LOGICAL_OR_CONFIGURATION_READBACK"),
    ("isotp", "communication_isotp", "LINUX_VCAN"),
    ("j1939", "communication_j1939", "LINUX_VCAN"),
    ("canopen", "communication_canopen", "LIMITED_HEARTBEAT_PROFILE"),
    ("isobus", "isobus_gateway", "READ_ONLY_SYNTHETIC_MAPPING"),
    ("lin-pty", "lin_peer_quality", "POSIX_PTY_NOT_LIN_WIRE"),
    ("tsn-taprio", "tsn_linux", "CONFIGURATION_READBACK"),
)


def provider_assessment(topology, profile):
    if type(profile) is not str or profile not in PROFILES:
        raise ValueError("unsupported communication profile")
    declared = {n["protocol"] for n in topology["networks"]}
    return [{"protocol": protocol, "candidate": candidate, "candidate_scope": scope,
             "declared_in_topology": protocol in declared,
             "selected_separate_functional_model": profile == "functional-reference"
             and protocol in ("can", "canfd", "lin", "ethernet"),
             "selected_provider": protocol in selected_protocols(profile),
             "protocol_provider_execution": "NOT RUN",
             "wire_execution": "NOT RUN"}
            for protocol, candidate, scope in CANDIDATES]


def build_report(topology, components, frames, transcript, transport_digest, profile, *,
                 database=None, recorded=False, virtual_graph=False, supplemental=None,
                 host_digest=None):
    """Project only a completed host run. Keep independent logical clocks separate."""
    providers = provider_assessment(topology, profile)
    labels = database_mapping(database, components)
    if type(recorded) is not bool or type(virtual_graph) is not bool:
        raise ValueError("invalid observation mode")
    if recorded and (profile != "host-only" or supplemental):
        raise ValueError("recorded evidence cannot execute providers or claim supplemental execution")
    if (not recorded and virtual_graph != (profile in GRAPH_PROFILES)) or (virtual_graph and transcript is None):
        raise ValueError("virtual graph profile requires its verified transcript")
    if (frames or recorded or transcript is not None or host_digest is not None) and not digest(host_digest):
        raise ValueError("host evidence digest required for captured observations")
    if supplemental is not None:
        if type(supplemental) is not dict or set(supplemental) - {"ldf", "dbc", "flexray", "can_capture", "synchronized_capture"}:
            raise ValueError("invalid supplemental evidence inventory")
        for entry in supplemental.values():
            if (type(entry) is not dict or set(entry) != {"record", "sha256"}
                    or not digest(entry["sha256"]) or fingerprint(entry["record"]) != entry["sha256"]):
                raise ValueError("supplemental evidence digest mismatch")
    if (transcript is None) != (transport_digest is None):
        raise ValueError("transport transcript and digest must be paired")
    records = []
    if transcript is not None:
        if not digest(transport_digest):
            raise ValueError("invalid transport digest")
        if virtual_graph:
            verify_virtual_graph(transcript, frames)
        else:
            verify_delivery(transcript, frames)
        networks = {n["id"]: n for n in topology["networks"]}
        routes = {r["id"]: r for r in topology["routes"]}
        for row in transcript["records"]:
            source, out, destination, inp = row["connection"]
            route = routes[row["route"]]
            network = networks[row["network"]]
            if (route["source"] != source or route["destination"] != destination
                    or route["networks"][row["hop"]] != network["id"]):
                raise ValueError("route allocation mismatch")
            records.append({
                "sequence": row["sequence"],
                "logical_ms": frames[row["sequence"]]["end_ms"],
                "clock": "HOST_FIXTURE_FRAME_END_LOGICAL_MS",
                "source": source, "destination": destination,
                "signal": out, "destination_signal": inp,
                "label": labels.get((source, out), out),
                "unit": components[source]["outputs"][out],
                "value": row["value"], "network": network["id"],
                "route": route["id"], "hop": row["hop"],
                "gateways": route["gateways"],
                "declared_protocol": network["protocol"],
                "actual_transport": row["transport"] if virtual_graph else "AF_UNIX_LOCAL_DATAGRAM_SOCKETPAIR",
                "verification": (("RECORDED_MATCHED_VIRTUAL_GRAPH_PAYLOAD" if virtual_graph else "RECORDED_MATCHED_HOST_DATAGRAM_ONLY")
                                 if recorded else ("MATCHED_VIRTUAL_GRAPH_PAYLOAD" if virtual_graph else "MATCHED_HOST_DATAGRAM_ONLY")),
                **({"payload_hex": row["payload_hex"], "host_elapsed_ns": row["host_elapsed_ns"]}
                   if virtual_graph else {"datagram_sha256": row["datagram_sha256"]}),
            })
    if transcript is None and frames:
        from .reference_vehicle_demo import build_demo
        _, _, campaign, _, _ = build_demo()
        routes = {r["id"]: r for r in topology["routes"]}
        networks = {n["id"]: n for n in topology["networks"]}
        for frame in frames:
            for binding in campaign["route_bindings"]:
                source, out, destination, inp = binding["connection"]
                route = routes[binding["route"]]
                for hop, net in enumerate(route["networks"]):
                    records.append({"sequence": frame["sequence"], "logical_ms": frame["end_ms"],
                                    "clock": "HOST_FIXTURE_FRAME_END_LOGICAL_MS", "source": source,
                                    "destination": destination, "signal": out,
                                    "destination_signal": inp, "label": labels.get((source, out), out),
                                    "unit": components[source]["outputs"][out],
                                    "value": frame["inputs"][destination][inp], "network": net,
                                    "route": route["id"], "hop": hop, "gateways": route["gateways"],
                                    "declared_protocol": networks[net]["protocol"],
                                    "actual_transport": "NOT OBSERVED",
                                    "verification": "RECORDED_LOGICAL_INPUT_ONLY" if recorded else "LOGICAL_INPUT_ONLY"})
    graph_database = None
    if virtual_graph and supplemental and "dbc" in supplemental:
        from .studio_provider_inputs import graph_dbc_observations
        dbc = supplemental["dbc"]["record"]
        graph_database = {"database_sha256": dbc["database_sha256"],
                          "observations": graph_dbc_observations(records, {int(k): v for k, v in dbc["messages"].items()})}
    timing = summarize_routes(records)
    # Complete evidence admission before executing any separately selected fixture.
    provider_results = {} if recorded else execute_providers(profile)
    for p in providers:
        if p["protocol"] in provider_results:
            p["protocol_provider_execution"] = provider_results[p["protocol"]]["record"]["status"]
    separate = list(functional_observations()) if profile == "functional-reference" or profile in REGRESSION_PROFILES else None
    gateways = gateway_paths(records)
    campaign = integrated_campaign(profile, provider_results, supplemental or {}, virtual_graph,
                                   graph_database, separate, gateways)
    report = {
        "schema": "zarc.studio-communication/1", "profile": profile,
        "topology_sha256": fingerprint(topology),
        "host_evidence_sha256": host_digest,
        "transport_evidence_sha256": transport_digest,
        "source": (("RECORDED_" if recorded else "") + ("MATCHED_VIRTUAL_GRAPH_TRANSCRIPT" if virtual_graph else "MATCHED_LOCAL_DATAGRAM_TRANSCRIPT")) if transcript is not None else "NO_DATAGRAM_TRANSCRIPT",
        "freshness": "HISTORICAL" if recorded else "CURRENT_SESSION",
        "source_authentication": "NOT ASSERTED",
        "supplemental_provider_evidence": supplemental or {},
        "graph_database": graph_database,
        "route_timing": timing,
        "gateway_paths": gateways,
        "integrated_campaign": campaign,
        "observations": records, "providers": providers, "provider_results": provider_results,
        "provider_campaign": ("NOT RUN" if not provider_results else "COMPLETED" if all(v["record"]["status"] == "COMPLETED" for v in provider_results.values()) else "INCOMPLETE"),
        "signal_database_sha256": fingerprint(database) if database is not None else None,
        "functional_reference": separate,
        "functional_reference_scope": "SEPARATE_SESSION_LOGICAL_TICK" if separate is not None else "NOT RUN",
        "cross_clock_synchronization": "NOT ASSERTED",
        "wire_execution": "NOT RUN", "target_execution": "NOT RUN",
        "physical_timing": "NOT ASSERTED", "acceptance": "NOT RUN",
        "conformance": "C0", "reverse_authority": False,
    }
    return {"report": deepcopy(report), "sha256": fingerprint(report)}


def summarize_routes(records):
    """Summarize measured host elapsed duration only; no physical synchronization."""
    from collections import defaultdict
    grouped = defaultdict(list)
    for row in records:
        grouped[(row["route"], row["network"], row["actual_transport"])].append(row)
    result = []
    for (route, network, transport), rows in sorted(grouped.items()):
        durations = sorted(r["host_elapsed_ns"] for r in rows if "host_elapsed_ns" in r)
        result.append({"route": route, "network": network, "actual_transport": transport,
                       "observed_count": len(rows), "timed_count": len(durations),
                       "clock": "HOST_MONOTONIC_ELAPSED_NS" if durations else "NOT MEASURED",
                       "minimum_ns": durations[0] if durations else None,
                       "maximum_ns": durations[-1] if durations else None,
                       "p95_ns": durations[(95 * len(durations) + 99)//100 - 1] if durations else None,
                       "physical_timing": "NOT ASSERTED"})
    return result


def gateway_paths(records):
    """Group admitted observations into ordered graph routes; not gateway firmware proof."""
    from collections import defaultdict
    grouped = defaultdict(list)
    for row in records:
        grouped[(row["sequence"], row["route"], row["source"], row["signal"],
                 row["destination"], row["destination_signal"])].append(row)
    result = []
    for (sequence, route, source, signal, destination, destination_signal), rows in sorted(grouped.items()):
        hops = sorted(rows, key=lambda row: row["hop"])
        if [row["hop"] for row in hops] != list(range(len(hops))):
            raise ValueError("non-contiguous gateway path")
        if any(row["value"] != hops[0]["value"] or row["gateways"] != hops[0]["gateways"] for row in hops):
            raise ValueError("inconsistent gateway path")
        result.append({"sequence": sequence, "route": route, "source": source, "signal": signal,
                       "destination": destination, "destination_signal": destination_signal,
                       "value": hops[0]["value"], "declared_gateways": hops[0]["gateways"],
                       "hops": [{k: row[k] for k in ("hop", "network", "declared_protocol",
                                                     "actual_transport", "verification")} for row in hops],
                       "scope": "OBSERVATION_PATH_NOT_GATEWAY_FIRMWARE_QUALIFICATION"})
    return result


def integrated_campaign(profile, results, supplemental, virtual_graph, graph_database, phases, paths):
    """Account for each selected check, without promoting evidence scope."""
    if profile not in REGRESSION_PROFILES:
        return {"status": "NOT RUN", "checks": []}
    checks = []
    def add(name, status, scope):
        checks.append({"id": name, "status": status, "scope": scope})
    for name in selected_protocols(profile):
        record = results.get(name, {}).get("record", {})
        status = "COMPLETED" if record.get("status") == "COMPLETED" else "FAILED_OR_UNAVAILABLE"
        add("provider:" + name, status, record.get("scope", "NO_PROVIDER_EVIDENCE"))
    phases = {row["phase"]: row for row in phases or []}
    loss = phases.get("link-loss", {}).get("snapshot", {}).get("links", {}).get("canfd", {})
    expiry = phases.get("expiry", {}).get("snapshot", {}).get("links", {}).get("ethernet", {})
    recovery = phases.get("recovery", {}).get("delivered", [])
    recovered = any(row.get("link") == "canfd" for row in recovery)
    add("loss-expiry-recovery", "COMPLETED" if loss.get("invalidated", 0) > 0 and
        expiry.get("expired", 0) > 0 and recovered else "FAILED_OR_UNAVAILABLE",
        "SEPARATE_SESSION_LOGICAL_TICK")
    if profile == "graph-regression":
        add("virtual-graph", "COMPLETED" if virtual_graph and paths else "FAILED_OR_UNAVAILABLE",
            "DEDICATED_VCAN_FD_AND_LOOPBACK_IP")
        add("gateway-paths", "COMPLETED" if any(len(row["hops"]) > 1 for row in paths) else
            "FAILED_OR_UNAVAILABLE", "OBSERVED_ALLOCATED_HOPS")
        for key in REQUIRED_SUPPLEMENTAL:
            record = supplemental.get(key, {}).get("record", {})
            # These are admitted local fixture records, not independent source authentication.
            present = False
            if key == "ldf":
                present = record.get("scope") == "SELECTED_LDF_2_2_FUNCTIONAL" and bool(record.get("observations"))
            elif key == "dbc":
                present = graph_database is not None and bool(graph_database.get("observations"))
            elif key == "flexray":
                present = record.get("scope") == "SILKIT_EVENT_FIXTURE" and record.get("fixture_verdict") == "PASS"
            elif key == "can_capture":
                present = record.get("scope") == "CALLER_PINNED_RECORDED_CAN" and bool(record.get("observations"))
            elif key == "synchronized_capture":
                present = record.get("schema") == "zarc.synchronized-replay-result/1" and record.get("logical_replay") == "MATCH"
            add("supplemental:" + key, "COMPLETED" if present else "FAILED_OR_UNAVAILABLE",
                "ADMITTED_SELECTED_FIXTURE_CONTENT")
    return {"status": "COMPLETED" if all(row["status"] == "COMPLETED" for row in checks) else "INCOMPLETE",
            "checks": checks, "acceptance": "NOT RUN", "physical_timing": "NOT ASSERTED"}
