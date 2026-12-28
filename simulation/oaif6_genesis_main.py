"""Hosted cross-main OAIF 6 Genesis host interoperability campaign.

The exact OAIF candidate declaration is admitted through the pinned verifier.
All readings and callbacks are explicitly synthetic. Local host exchange is
not native ECU execution, third-party transport qualification, or acceptance.
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path
import sys

from engineering.integration.oaif.edition6_candidate import CandidateEnvironment
from engineering.integration.oaif.edition6_data_projection import project as data_project
from engineering.integration.oaif.edition6_health_stream import HealthStream
from engineering.integration.oaif.edition6_peer_session import PeerSession, SCHEMA, exchange_local as peer_exchange
from engineering.integration.oaif.edition6_timing_boundary import declared as boundary_review
from engineering.simulation.oaif6_can_binding import project as can_project
from engineering.simulation.oaif6_someip_diagnostics import exchange_local as diagnostic_exchange


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def campaign(environment):
    bundle = environment.admit_genesis()
    identity = bundle.bundle_digest
    contract = bundle.contract_digest
    nodes = sorted(node["id"] for node in bundle.document()["node"])
    require(nodes == ["cabin", "central", "front-left", "front-right", "rear-left", "rear-right"],
            "Genesis node inventory mismatch")
    require(len(bundle.contract()["members"]) == 21 and len(bundle.document()["mapping"]) == 8,
            "Genesis contract inventory mismatch")
    # The Edition 6 timing law has to be executed somewhere. Until now `timing[]` and `delivery[]`
    # -- where the candidate schema put its new 9007199254740991 maxima -- were read by no ZARC
    # code at all, so a campaign could pass while asserting nothing about timing. This reads the
    # admitted bundle's own rows and re-asserts each bounded quantity against the bound derived
    # from the vendored schema, and it is the host path CI runs.
    boundary = boundary_review(bundle)
    require(boundary["bounds_source"] == "DERIVED_FROM_VENDORED_SCHEMA",
            "Edition 6 timing bounds were not read from the vendored schema")
    require(boundary["sections"]["timing"]["rows"] >= 1
            and boundary["sections"]["delivery"]["rows"] >= 1,
            "Genesis bundle declares no timing or delivery rows to bound")
    require(boundary["sections"]["timing"]["checked"] == boundary["sections"]["timing"]["rows"]
            and boundary["sections"]["delivery"]["checked"] == boundary["sections"]["delivery"]["rows"],
            "Edition 6 timing boundary did not check every declared row")
    stamp = {"source": "synthetic-main-ci", "epoch": "reference", "sequence": "1",
             "timestamp_ns": "1", "clock": "fixture"}
    projections = []
    for target, edition, selector, value, loss in (
        ("VSS", "4.0", "Vehicle.Speed", 42.25, "authorization"),
        ("KUKSA", "VAL v1", "Vehicle.Speed", 42.25, "authorization"),
        ("uProtocol", "1.0", "//example/1/1/8001", True, "delivery"),
    ):
        result = data_project(bundle, identity, target, edition, selector,
                              {"value": value, "quality": "valid", "source_stamp": stamp,
                               "acknowledged_losses": [loss]})
        require(result["data"]["value"] == value and result["bundle_sha256"] == identity,
                "selected data projection mismatch")
        if target == "uProtocol":
            require(result["data"]["payload_hex"] == "01", "event payload mismatch")
        projections.append(result)
    can = []
    for target, edition, selector, identifier, value, expected_hex in (
        ("CAN FD", "ISO 11898-1:2015", "291:0:16", 0x123, 500, "f401"),
        ("CAN FD", "ISO 11898-1:2015", "292:0:16", 0x124, 750, "ee02"),
        ("CAN", "OAIF CAN subset 1", "293:0:16", 0x125, 100, "6400"),
        ("CAN", "OAIF CAN subset 1", "294:0:16", 0x126, 128, "8000"),
    ):
        result = can_project(bundle, identity, target, edition,
                             [{"selector": selector, "value": value, "quality": "valid",
                               "acknowledged_losses": ["identity"]}], 2)
        require(result["identifier"] == identifier and result["payload_hex"] == expected_hex,
                "CAN projection mismatch")
        can.append(result)
    diagnostic = diagnostic_exchange(bundle, identity, ["deadline"], 5,
                                     lambda request: {"result": {"zone": request["zone"],
                                                                  "state": 1, "code": 0x1234}})
    require(diagnostic["outcome"] == {"result": {"zone": 5, "state": 1, "code": 0x1234}},
            "local diagnostic response mismatch")

    def provider(name, purpose, inputs):
        if name == "speed" and purpose == "read":
            return {"value": 42.25, "quality": "valid"}
        if name == "requestDiagnostics" and purpose == "result":
            return {"value": {"zone": inputs["zone"], "state": 0, "code": 0}, "quality": None}
        raise ValueError("unexpected synthetic provider operation")

    session = PeerSession(bundle, identity, contract, "central", "studio",
                          ("speed", "requestDiagnostics"), provider)
    peer = peer_exchange(session, [
        {"schema": SCHEMA, "kind": "hello", "client": "studio", "provider": "central",
         "bundle_sha256": identity, "contract_sha256": contract, "features": ["read", "invoke"]},
        {"schema": SCHEMA, "kind": "request", "member": "speed", "inputs": None},
        {"schema": SCHEMA, "kind": "request", "member": "requestDiagnostics", "inputs": {"zone": 5}},
        {"schema": SCHEMA, "kind": "close", "member": None, "inputs": None},
    ])
    require(peer["exchanges"][1]["response"]["outcome"]["value"] == 42.25
            and peer["exchanges"][2]["response"]["outcome"]["value"]["zone"] == 5,
            "typed local peer mismatch")
    stream = HealthStream(bundle, identity, "central", "studio-observer", clock=lambda: 0)
    token = stream.open("studio-observer", ("read", "resume"))["session"]
    observed = {"zone": 5, "state": 0, "sequence": 1, "sampleTime": 1}
    stream.publish("central", observed)
    first = stream.read_next("studio-observer", token)
    stream.disconnect("studio-observer", token)
    stream.resume("studio-observer", token, 0)
    replayed = stream.read_next("studio-observer", token)
    # The replay law: the retained row is re-delivered with every other member identical. The one
    # member a resume is defined to change is `recovered_after_resume` -- the watermark comment in
    # edition6_health_stream.py says a read below it is "a recovery from the retained buffer, not a
    # live delivery", and tests/test_edition6_observation_identity.py pins False for the live read
    # (line 654) and True for the post-resume read (line 665). Comparing the two whole records
    # therefore refused a campaign that replayed correctly. Everything else stays under the gate, and
    # the flag transition is now asserted rather than merely tolerated.
    require(first["kind"] == replayed["kind"] == "SAMPLE"
            and first["sequence"] == replayed["sequence"] == 1
            and first["provenance_state"] == replayed["provenance_state"],
            "health replay mismatch")
    require(first["recovered_after_resume"] is False
            and replayed["recovered_after_resume"] is True, "health recovery marker mismatch")
    require({key: value for key, value in first.items() if key != "recovered_after_resume"}
            == {key: value for key, value in replayed.items() if key != "recovered_after_resume"}
            and replayed["value"] == observed, "health replay mismatch")
    stream.acknowledge("studio-observer", token, 1)
    stream.close("studio-observer", token)
    # Unprefixed artifact digests must not silently become OAIF contract identities.
    try:
        can_project(bundle, identity.removeprefix("sha256:"), "CAN FD", "ISO 11898-1:2015",
                    [{"selector": "291:0:16", "value": 500, "quality": "valid",
                      "acknowledged_losses": ["identity"]}], 2)
    except ValueError:
        pass
    else:
        raise ValueError("bare artifact digest was admitted as an OAIF identity")
    return {"schema": "zarc.genesis-oaif6-main-campaign/1", "status": "HOST_REFERENCE_PASS",
            "admission": bundle.summary(), "node_ids": nodes,
            "timing_boundary": boundary,
            "data_projections": projections, "can_projections": can, "diagnostic": diagnostic,
            "peer": peer, "health": {"first": first, "replayed": replayed, "final": stream.status()},
            "scope": "SYNTHETIC_HOST_REFERENCE_WITH_ACTUAL_LOCAL_SOCKETS",
            "native_ecu_execution": "NOT RUN", "physical_timing": "NOT ASSERTED",
            "acceptance": "NOT RUN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("specification-dir", "verifier-dir", "interpreter"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        result = campaign(CandidateEnvironment(args.specification_dir, args.verifier_dir, args.interpreter))
        print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    except (ValueError, RuntimeError, OSError) as exc:
        print("Genesis OAIF 6 campaign refused: " + str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
