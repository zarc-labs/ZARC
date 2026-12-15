"""Bind functional graph execution to a selected ECU topology and route inventory."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from hashlib import sha256

from .cosim_master import GraphMaster, validate_graph
from .reference_topology import fingerprint, validate_reference_topology

MAX_FIRMWARE_BYTES = 16 * 1024 * 1024
MAX_TOTAL_BYTES = 64 * 1024 * 1024


def run_reference_graph(topology, catalog, campaign, firmware, participants, *,
                        expected_topology_sha256, expected_catalog_sha256,
                        expected_campaign_sha256, observer=None, transport=None):
    """Execute a bounded functional graph, never a native firmware or wire claim.

    Participant objects are trusted caller-provisioned functional models. Actual
    firmware bytes are fingerprinted for configuration binding, not executed.
    """
    configuration = validate_reference_topology(
        topology, catalog, expected_topology_sha256=expected_topology_sha256,
        expected_catalog_sha256=expected_catalog_sha256)
    if (type(campaign) is not dict or set(campaign) != {
            "schema", "topology_sha256", "graph", "route_bindings", "stimuli"}
            or campaign["schema"] != "zarc.reference-graph-campaign/1"
            or campaign["topology_sha256"] != expected_topology_sha256
            or fingerprint(campaign) != expected_campaign_sha256):
        raise ValueError("campaign identity or topology mismatch")
    graph = validate_graph(campaign["graph"])
    ecus = {e["id"]: e for e in topology["ecus"]}
    profiles = {p["id"]: p for p in catalog["profiles"]}
    if set(graph["components"]) != set(ecus):
        raise ValueError("graph must allocate every selected ECU exactly once")
    used_profiles = {e["profile"] for e in ecus.values()}
    if type(firmware) is not dict or set(firmware) != used_profiles:
        raise ValueError("exact firmware inventory required")
    total = 0
    for profile, data in firmware.items():
        if (type(data) is not bytes or not 1 <= len(data) <= MAX_FIRMWARE_BYTES
                or sha256(data).hexdigest() != profiles[profile]["firmware_sha256"]):
            raise ValueError("firmware artifact identity mismatch")
        total += len(data)
        if total > MAX_TOTAL_BYTES:
            raise ValueError("firmware inventory exceeds aggregate limit")
    routes = {r["id"]: r for r in topology["routes"]}
    expected = {tuple(c) for c in graph["connections"]}
    bindings = campaign["route_bindings"]
    if type(bindings) is not list or len(bindings) != len(expected):
        raise ValueError("exact graph route binding inventory required")
    assigned = set()
    for row in bindings:
        if (type(row) is not dict or set(row) != {"connection", "route"}
                or type(row["connection"]) is not list or len(row["connection"]) != 4
                or any(type(v) is not str for v in row["connection"])
                or type(row["route"]) is not str or row["route"] not in routes):
            raise ValueError("invalid graph route binding")
        connection = tuple(row["connection"])
        route = routes[row["route"]]
        if (connection not in expected or connection in assigned
                or (connection[0], connection[2]) != (route["source"], route["destination"])):
            raise ValueError("route endpoints or graph connection mismatch")
        assigned.add(connection)
    stimuli = campaign["stimuli"]
    if type(stimuli) is not list or len(stimuli) != graph["steps"]:
        raise ValueError("one stimulus per graph step required")
    # Preflight the complete stimulus inventory before participants are reset.
    connected = {(b, inp) for _, _, b, inp in graph["connections"]}
    ports = {name: set(c["inputs"]) - {p for n, p in connected if n == name}
             for name, c in graph["components"].items()}
    from math import isfinite
    for frame in stimuli:
        if type(frame) is not dict or set(frame) != set(ports):
            raise ValueError("stimulus component inventory mismatch")
        for name, values in frame.items():
            if (type(values) is not dict or set(values) != ports[name]
                    or any(type(v) not in (int, float) or abs(v) > 10**12
                           or not isfinite(v) for v in values.values())):
                raise ValueError("stimulus port or scalar mismatch")
    if observer is not None and not callable(observer):
        raise ValueError("observer must be callable")
    # Detach all remaining admitted values before invoking trusted model or
    # observer callbacks. These may share caller-owned configuration objects.
    stimuli = deepcopy(stimuli)
    bindings = deepcopy(bindings)
    firmware_identities = {p: profiles[p]["firmware_sha256"] for p in sorted(used_profiles)}
    master = GraphMaster(graph, participants, transport=transport)
    master.start()
    for stimulus in stimuli:
        frame = master.step(stimulus)
        if observer is not None:
            observer(deepcopy(frame))
    graph_run = master.report()
    record = {"schema": "zarc.reference-graph-run/1", "configuration": configuration,
              "campaign_sha256": expected_campaign_sha256, "graph_run": graph_run,
              "route_bindings": bindings,
              "firmware_sha256_by_profile": firmware_identities,
              "functional_execution": "COMPLETED", "native_execution": "NOT RUN",
              "wire_execution": "NOT RUN", "physical_correlation": "NOT RUN",
              "participant_identity": "CALLER_PROVISIONED_FUNCTIONAL_MODELS",
              "reverse_authority": False, "acceptance": "NOT RUN", "conformance": "C0"}
    return {"record": record, "record_sha256": fingerprint(record)}
