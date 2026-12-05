"""Offline review of a synthetic one-to-many recipient record.

Digest consistency and a separately supplied expected pin are not signatures.
No function in this module accepts supplier evidence on a recipient's behalf.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from .one_to_many import CHECKS, PROFILES, _profiles, verify_record
from .serialization import load_json, sha256_object, write_json

RECORD_KEYS = {
    "recipient_id", "configuration_id", "profile_sha256",
    "source_manifest_sha256", "profiles_file_sha256", "change_case_sha256",
    "engine_version", "baseline_revision", "active_revision", "checks",
    "recipient_decision", "acceptance", "conformance", "limitation",
}
CHECK_KEYS = {
    "check_id", "action", "baseline", "observation", "active_fact_id",
    "active_revision", "matches_full_reference",
}
OBS_KEYS = {
    "check_id", "configuration_id", "configuration_sha256", "dependency",
    "dependency_sha256", "fact_id", "revision", "observed", "unit",
    "limit", "comparison", "result", "evidence_class",
}


def _digest(value):
    return isinstance(value, str) and len(value) == 64 and all(
        c in "0123456789abcdef" for c in value
    )


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _inspect_observation(envelope, spec, profile):
    _require(verify_record(envelope), "observation digest mismatch")
    obs = envelope["record"]
    check, dependency, unit, field, direction = spec
    _require(set(obs) == OBS_KEYS, "unexpected observation fields")
    _require(obs["check_id"] == check and obs["dependency"] == dependency
             and obs["unit"] == unit and obs["comparison"] == direction
             and obs["configuration_id"] == profile["configuration_id"]
             and obs["configuration_sha256"] == sha256_object(profile)
             and obs["limit"] == profile[field]
             and obs["evidence_class"] == "SYNTHETIC_HOST"
             and _digest(obs["dependency_sha256"]), "observation scope mismatch")
    value = obs["observed"]
    if obs["result"] == "UNRESOLVED":
        _require(value is None, "unresolved observation must not assert a value")
    else:
        _require(type(value) in (int, float) and math.isfinite(value)
                 and value > 0 and (unit != "ratio" or value <= 1),
                 "invalid observed value")
        expected = "PASS" if (value <= profile[field] if direction == "max"
                              else value >= profile[field]) else "FAIL"
        _require(obs["result"] == expected, "observation verdict contradicts limit")
    return obs


def review_record(envelope: dict, profile: dict, expected_record_sha256: str,
                  expected_source_sha256: str) -> dict:
    """Check scope, shape, integrity and declared comparisons; no acceptance.

    Pins must be obtained independently of the delivered record. This importer
    cannot prove that the declared value was measured or that the source is
    authentic. Reference equivalence remains a producer claim.
    """
    _require(_digest(expected_record_sha256) and _digest(expected_source_sha256),
             "expected pins are required")
    _require(verify_record(envelope), "recipient record digest mismatch")
    _require(envelope["record_sha256"] == expected_record_sha256,
             "recipient record differs from expected pin")
    record = envelope["record"]
    _require(set(record) == RECORD_KEYS, "unexpected recipient record fields")
    _require(record["recipient_id"] == profile["recipient_id"]
             and record["configuration_id"] == profile["configuration_id"]
             and record["profile_sha256"] == sha256_object(profile)
             and record["source_manifest_sha256"] == expected_source_sha256,
             "recipient or source scope mismatch")
    _require(_digest(record["profiles_file_sha256"]) and _digest(record["change_case_sha256"]),
             "invalid provenance pin")
    _require(record["recipient_decision"] == "NOT_RECORDED"
             and record["acceptance"] == "NOT RUN" and record["conformance"] == "C0",
             "producer cannot record recipient acceptance")
    checks = record["checks"]
    _require(isinstance(checks, list) and len(checks) == len(CHECKS),
             "incorrect check inventory")
    findings = []
    for row, spec in zip(checks, CHECKS):
        _require(isinstance(row, dict) and set(row) == CHECK_KEYS
                 and row["check_id"] == spec[0], "unexpected check record")
        baseline = _inspect_observation(row["baseline"], spec, profile)
        active = _inspect_observation(row["observation"], spec, profile)
        _require(baseline["revision"] == record["baseline_revision"]
                 and row["active_revision"] == record["active_revision"],
                 "revision mismatch")
        if row["action"] == "RETAIN_SYNTHETIC_OBSERVATION":
            _require(row["baseline"] == row["observation"]
                     and baseline["result"] == "PASS",
                     "invalid retained observation")
        elif row["action"] == "REEXECUTE":
            _require(active["revision"] == record["active_revision"]
                     and active["fact_id"] == row["active_fact_id"],
                     "reexecuted observation revision mismatch")
        else:
            raise ValueError("unknown check action")
        findings.append({"check_id": spec[0], "declared_result": active["result"],
                         "action": row["action"]})
    return {
        "schema": "synthetic.one-to-many-recipient-review/1",
        "recipient_id": profile["recipient_id"],
        "configuration_id": profile["configuration_id"],
        "source_record_sha256": expected_record_sha256,
        "source_manifest_sha256": expected_source_sha256,
        "profile_sha256": sha256_object(profile),
        "review_checks": "PASS",
        "findings": findings,
        "review_required": any(f["declared_result"] != "PASS" for f in findings),
        "source_authentication": "NOT VERIFIED",
        "reference_equivalence": "NOT INDEPENDENTLY VERIFIED",
        "reuse_authorization": "NOT RECORDED",
        "recipient_decision": "NOT_RECORDED",
        "acceptance": "NOT RUN",
        "conformance": "C0",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path, required=True)
    parser.add_argument("--recipient", required=True)
    parser.add_argument("--expected-record-sha256", required=True)
    parser.add_argument("--expected-source-sha256", required=True)
    parser.add_argument("--profiles", type=Path, default=PROFILES)
    args = parser.parse_args()
    try:
        profiles = _profiles(load_json(args.profiles))
        profile = next((p for p in profiles if p["recipient_id"] == args.recipient), None)
        _require(profile is not None, "unknown recipient")
        result = review_record(load_json(args.record), profile,
                               args.expected_record_sha256, args.expected_source_sha256)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.exit(2, f"recipient review refused: {exc}\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
