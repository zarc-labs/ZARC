"""Assess a verified four-ECU development envelope against synthetic recipient limits."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import json
from pathlib import Path

from engineering.simulation.provider import ROLES, VARIANTS
from engineering.simulation.vehicle_presentation import presentation
from .serialization import canonical_bytes, load_json, sha256_file, sha256_object

RUNS = ("first", "second")
SCHEMA = "synthetic.vehicle-recipient-profiles/1"
# Recipient and configuration identifiers are carried into report filenames, so
# they are restricted to characters that are inert in a shell and a filesystem.
IDENTITY = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"


def validate_profiles(document):
    if not isinstance(document, dict) or set(document) != {"schema", "profiles"} or document["schema"] != SCHEMA:
        raise ValueError("invalid recipient profile schema")
    rows = document["profiles"]
    if not isinstance(rows, list) or len(rows) != 3:
        raise ValueError("three recipient profiles required")
    identities, configurations = set(), set()
    for profile in rows:
        if not isinstance(profile, dict) or set(profile) != {
            "recipient_id", "configuration_id", "minimum_command_percent",
            "maximum_command_percent"
        }:
            raise ValueError("invalid profile fields")
        for key in ("recipient_id", "configuration_id"):
            value = profile[key]
            if not isinstance(value, str) or not 1 <= len(value) <= 80 or not all(c in IDENTITY for c in value):
                raise ValueError("invalid profile identity")
        identity, configuration = profile["recipient_id"], profile["configuration_id"]
        if identity in identities or configuration in configurations:
            raise ValueError("duplicate recipient or configuration")
        identities.add(identity)
        configurations.add(configuration)
        minimum, maximum = profile["minimum_command_percent"], profile["maximum_command_percent"]
        if type(minimum) is not int or type(maximum) is not int or not 0 <= minimum <= maximum <= 100:
            raise ValueError("invalid command limits")
    return sorted(rows, key=lambda row: row["recipient_id"])


def _observe_variant(data, variant, profile):
    runs = []
    limit_low = profile["minimum_command_percent"]
    limit_high = profile["maximum_command_percent"]
    record = data["variants"][variant]
    for run in RUNS:
        nodes = record["runs"][run]
        body = nodes["body"]
        events = body["events"]
        if len(events) != 3 or [(e["sequence"], e["button"]) for e in events] != [(0, False), (1, True), (2, False)]:
            raise ValueError("unexpected body command sequence")
        # Every observed duty is bounded before it is compared: the release
        # command check reads the first and last events, not only the middle one.
        duties = [event["duty"] for event in events]
        if any(type(duty) is not int or not 0 <= duty <= 100 for duty in duties):
            raise ValueError("invalid observed duty")
        value = duties[1]
        gateway = nodes["gateway"]
        rejected = "ZARC-VEH REJECT gateway malformed" in gateway["markers"]
        checks = [
            {"check_id": "COMMAND_RANGE", "observed_percent": value,
             "minimum_percent": limit_low, "maximum_percent": limit_high,
             "result": "PASS" if limit_low <= value <= limit_high else "FAIL",
             "capture_sha256": body["sha256"], "sequence": 1,
             "body_elf_sha256": record["elfs"]["body"]},
            {"check_id": "RELEASE_COMMAND", "observed_percent": [duties[0], duties[2]],
             "result": "PASS" if duties[0] == duties[2] == 0 else "FAIL",
             "capture_sha256": body["sha256"], "sequences": [0, 2]},
            {"check_id": "GATEWAY_REJECTION", "observed_rejection": rejected,
             "result": "PASS" if rejected else "FAIL",
             "capture_sha256": gateway["sha256"]},
        ]
        runs.append({"run": run, "checks": checks})
    return {"variant": variant, "runs": runs,
            "result": "PASS" if all(c["result"] == "PASS" for r in runs for c in r["checks"]) else "FAIL"}


def review_vehicle_delivery(bundle: Path, expected_digest: str, profiles_path: Path, expected_source_commit: str) -> dict:
    """Verify the complete supplied envelope, then evaluate all recipient checks.

    The two firmware variants are a developer fixture, not an actual supplier
    release. Native executions are not launched by this read-only importer.
    No test is skipped and no cross-configuration evidence reuse is authorized.
    """
    profiles_pin = sha256_file(profiles_path)
    profiles = validate_profiles(load_json(profiles_path))
    data = presentation(bundle, expected_digest)
    if data["source_commit"] != expected_source_commit:
        raise ValueError("source revision differs from expected revision")
    if data["integrity"] != "PASS" or data["environment"] != "SIL" or data["acceptance"] != "NOT RUN":
        raise ValueError("unexpected source evidence scope")
    base, revised = (data["variants"][variant]["elfs"] for variant in VARIANTS)
    if set(base) != set(ROLES) or set(revised) != set(ROLES) or base["body"] == revised["body"]:
        raise ValueError("unexpected release artifact identity")
    changed = [role for role in ROLES if base[role] != revised[role]]
    unchanged = [role for role in ROLES if base[role] == revised[role]]
    recipients = []
    for profile in profiles:
        old = _observe_variant(data, "baseline", profile)
        new = _observe_variant(data, "revised", profile)
        # Both variant runs are already in the verified envelope. These are
        # review computations, not additional native simulator executions.
        record = {
            "schema": "synthetic.native-recipient-review/1",
            "recipient_id": profile["recipient_id"],
            "configuration_id": profile["configuration_id"],
            "profile": profile,
            "profile_sha256": sha256_object(profile),
            "source_commit": expected_source_commit,
            "manifest_sha256": expected_digest,
            "scenario": data["scenario"],
            "baseline": old, "revised": new,
            "regression_detected": old["result"] == "PASS" and new["result"] == "FAIL",
            "review_required": new["result"] != "PASS",
            "recipient_decision": "NOT_RECORDED",
            "acceptance": "NOT RUN", "conformance": "C0",
        }
        recipients.append({"record": record, "record_sha256": sha256_object(record)})
    if sha256_file(profiles_path) != profiles_pin or sha256_file(bundle / "manifest.json") != expected_digest:
        raise ValueError("source identity changed during review")
    report = {
        "schema": "synthetic.native-vehicle-delivery/1",
        "source_commit": expected_source_commit, "manifest_sha256": expected_digest,
        "profile_file_sha256": profiles_pin,
        "scope": "VERIFIED_DEVELOPMENT_ENVELOPE_DECLARED_SIL",
        "source_authentication": "NOT VERIFIED",
        "native_execution_by_importer": "NOT RUN",
        "changed_image_roles": changed, "unchanged_image_hash_roles": unchanged,
        "impact": data["impact"],
        "reuse_authorized": False,
        "mandatory_native_tests_skipped": 0,
        "recipient_review_comparisons": len(recipients) * len(VARIANTS) * len(RUNS) * 3,
        "recipients": recipients,
        "cost_savings": "NOT MEASURED",
        "acceptance": "NOT RUN", "conformance": "C0",
        "limitations": [
            "The supplied envelope must originate from a real native workflow before describing its results as native execution.",
            "Three synthetic recipient contracts apply to the same isolated vehicle fixture; no three distinct vehicle executions are claimed.",
            "PWM is a command observation, not physical lamp intensity or power.",
            "All mandatory native tests remain required; matching ELF hashes alone do not authorize reuse.",
            "No independent recipient, industrial compatibility, or commercial savings is asserted.",
        ],
    }
    return {"record": report, "record_sha256": sha256_object(report)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--expected-digest", required=True)
    parser.add_argument("--expected-source-commit", required=True)
    parser.add_argument("--profiles", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        # Keep the verified evidence directory read-only.
        output = args.output.resolve()
        if output.is_relative_to(args.bundle.resolve()):
            raise ValueError("output must be outside source bundle")
        result = review_vehicle_delivery(args.bundle, args.expected_digest,
                                         args.profiles, args.expected_source_commit)
        with output.open("xb") as target:
            target.write(canonical_bytes(result) + b"\n")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"recipient assessment refused: {exc}\n")
    print(json.dumps({"record_sha256": result["record_sha256"], "acceptance": "NOT RUN"}))


if __name__ == "__main__":
    main()
