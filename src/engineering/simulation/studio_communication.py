# SPDX-License-Identifier: MIT
"""Read-only communication projection; no automotive wire or physical claim."""
from copy import deepcopy

from .communication_console import observations as functional_observations
from .reference_socket_campaign import verify_delivery
from .reference_topology import fingerprint, digest

PROFILES = ("host-only", "functional-reference")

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
)


def provider_assessment(topology, profile):
    if profile not in PROFILES:
        raise ValueError("unsupported communication profile")
    declared = {n["protocol"] for n in topology["networks"]}
    return [{"protocol": protocol, "candidate": candidate, "candidate_scope": scope,
             "declared_in_topology": protocol in declared,
             "selected_separate_functional_model": profile == "functional-reference"
             and protocol in ("can", "canfd", "lin", "ethernet"),
             "protocol_provider_execution": "NOT RUN",
             "wire_execution": "NOT RUN"}
            for protocol, candidate, scope in CANDIDATES]


def build_report(topology, components, frames, transcript, transport_digest, profile):
    """Project only a completed host run. Keep independent logical clocks separate."""
    providers = provider_assessment(topology, profile)
    if (transcript is None) != (transport_digest is None):
        raise ValueError("transport transcript and digest must be paired")
    records = []
    if transcript is not None:
        if not digest(transport_digest):
            raise ValueError("invalid transport digest")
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
                "unit": components[source]["outputs"][out],
                "value": row["value"], "network": network["id"],
                "route": route["id"], "hop": row["hop"],
                "gateways": route["gateways"],
                "declared_protocol": network["protocol"],
                "actual_transport": "AF_UNIX_LOCAL_DATAGRAM_SOCKETPAIR",
                "verification": "MATCHED_HOST_DATAGRAM_ONLY",
                "datagram_sha256": row["datagram_sha256"],
            })
    separate = list(functional_observations()) if profile == "functional-reference" else None
    report = {
        "schema": "zarc.studio-communication/1", "profile": profile,
        "topology_sha256": fingerprint(topology),
        "transport_evidence_sha256": transport_digest,
        "source": "MATCHED_LOCAL_DATAGRAM_TRANSCRIPT" if transcript is not None else "NO_DATAGRAM_TRANSCRIPT",
        "observations": records, "providers": providers,
        "functional_reference": separate,
        "functional_reference_scope": "SEPARATE_SESSION_LOGICAL_TICK" if separate is not None else "NOT RUN",
        "cross_clock_synchronization": "NOT ASSERTED",
        "wire_execution": "NOT RUN", "target_execution": "NOT RUN",
        "physical_timing": "NOT ASSERTED", "acceptance": "NOT RUN",
        "conformance": "C0", "reverse_authority": False,
    }
    return {"report": deepcopy(report), "sha256": fingerprint(report)}
