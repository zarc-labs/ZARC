
"""Record scoped interface observations from a completed native vehicle fixture."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from engineering.local_exchange.serialization import load_json, sha256_file, sha256_object, write_json
from engineering.simulation.diagnostic_native_capture import collect_native_vehicle
from engineering.simulation.provider import ROLES, VARIANTS, RenodeArtifactProvider, compare_replays
from simulation.vehicle.verify_multi_stream import verify as verify_multi_stream
from simulation.vehicle.verify_stream import verify_stream

ROBOT_SCENARIOS = {"Run A Native Four Node Scenario", "Run B Native Four Node Scenario"}


def interface_observations(folder: Path, variant: str, commit: str) -> dict:
    provenance = load_json(folder / "provenance.json")
    if (not re.fullmatch(r"[a-f0-9]{40}", commit) or variant not in VARIANTS
            or provenance.get("source_commit") != commit or provenance.get("variant") != variant):
        raise ValueError("interface observation revision or variant mismatch")

    robot = folder / "robot.xml"
    robot_digest = sha256_file(robot)
    if provenance.get("robot_sha256") != robot_digest:
        raise ValueError("native Robot result digest mismatch")
    tests = ET.parse(robot).getroot().findall(".//test")
    if (len(tests) != len(ROBOT_SCENARIOS) or {test.get("name") for test in tests} != ROBOT_SCENARIOS
            or any(test.find("status") is None or test.find("status").get("status") != "PASS"
                   for test in tests)):
        raise ValueError("native Robot scenarios did not both pass")

    provider = RenodeArtifactProvider()
    captures = {run: provider.observe(folder / run, variant) for run in ("a", "b")}
    replay = compare_replays(captures["a"], captures["b"])
    stream = verify_multi_stream(folder, variant)
    verify_stream(folder, variant)
    uart = {
        f"{run}/{role}.uart": capture["nodes"][role]["sha256"]
        for run, capture in captures.items()
        for role in ROLES
    }
    native_files = {"robot.xml": robot_digest, **uart}
    stream_files = {
        "multi-live.sse": sha256_file(folder / "multi-live.sse"),
        "live.sse": sha256_file(folder / "live.sse"),
        **{name: digest for name, digest in uart.items() if name.startswith("a/")},
    }
    return {
        "schema": "zarc.native-interface-observations/1",
        "source_commit": commit,
        "variant": variant,
        "environment": "SIL",
        "fixture_provenance_sha256": sha256_file(folder / "provenance.json"),
        "accepted_interface_contracts": 0,
        "acceptance": "NOT RUN",
        "observations": [
            {
                "interface_id": "INT-016",
                "fixture_result": "PASS",
                "observation": {"role_count": len(ROLES), "logical_replay": replay["logical_state"]},
                "scope": "Two Renode runs expose the same logical role observations.",
                "limits": "Fixture command API, other providers, physical timing and exact clock synchronization.",
                "raw_sha256": native_files,
            },
            {
                "interface_id": "INT-017",
                "fixture_result": stream["verdict"],
                "observation": {"roles": stream["roles"], "reverse_authority": False},
                "scope": "Body and multi-role read-only streams match native UART observations.",
                "limits": "Selected external twin, authenticated peer, schema compatibility and physical measurement.",
                "raw_sha256": stream_files,
            },
            {
                "interface_id": "INT-025",
                "fixture_result": "PASS",
                "observation": {
                    "rejected_malformed_by_run": {
                        run: capture["nodes"]["gateway"]["markers"].count("ZARC-VEH REJECT gateway malformed")
                        for run, capture in captures.items()
                    },
                    "body_commanded_duty_percent": captures["a"]["nodes"]["body"]["events"][1]["duty"],
                },
                "scope": "Four-node virtual CAN FD fixture reports ordered input and rejects its malformed frame.",
                "limits": "Physical bus behavior, full frame inventory, approved vectors and independent peer verification.",
                "raw_sha256": native_files,
            },
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=VARIANTS)
    parser.add_argument("commit")
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    evidence = interface_observations(args.folder, args.variant, args.commit)
    write_json(args.folder / "interface-observations.json", evidence)
    provenance = load_json(args.folder / "provenance.json")
    builds = {role: sha256_file(args.folder / "elfs" / f"{role}.elf") for role in ROLES}
    if builds != provenance["elfs"]:
        raise ValueError("native ELF identity mismatch")
    # Use the same execution's artifact inventory; this is not an independent
    # attestation. Distinguish both run epochs and selected configuration.
    configuration = sha256_object({"variant": args.variant,
                                   "scenario_sha256": provenance["scenario_sha256"],
                                   "models": provenance["models"]})
    raw_pins = evidence["observations"][0]["raw_sha256"]
    diagnostic = {
        run: collect_native_vehicle(args.folder / run, args.variant, epoch=f"run-{run}",
                                    expected_captures={role: raw_pins[f"{run}/{role}.uart"]
                                                       for role in ROLES},
                                    build_digests=builds, configuration_sha256=configuration)
        for run in ("a", "b")
    }
    write_json(args.folder / "diagnostic-native-correlation.json", diagnostic)


if __name__ == "__main__":
    main()
