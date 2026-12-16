"""Standalone candidate engineering-exchange verifier; standard library only."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import re

SCHEMA = "synthetic.one-to-many-delivery/1"
CAPABILITIES = ["declared-limit-check", "sha256-pin", "scoped-synthetic-observation"]
LIMITATION = "Synthetic declaration checks only; no physical, SIL, HIL or independent acceptance evidence."
CHECKS = (
    ("CHECK-CHARGE", "ITM-BAT-001.max_charge_current", "A", "max_charge_current_a", "max"),
    ("CHECK-EFFICIENCY", "ITM-INV-001.peak_efficiency", "ratio", "min_efficiency", "min"),
)
MAX_BYTES = 2 * 1024 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False, allow_nan=False).encode("utf-8")).hexdigest()


def is_digest(value):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value) is not None


def numeric(value):
    return type(value) in (int, float) and math.isfinite(value)


def exact_fields(value, fields):
    require(isinstance(value, dict) and set(value) == set(fields.split()), "unexpected or missing fields")


def checked_envelope(envelope):
    exact_fields(envelope, "record record_sha256")
    require(isinstance(envelope["record"], dict)
            and is_digest(envelope["record_sha256"])
            and digest(envelope["record"]) == envelope["record_sha256"], "record digest mismatch")
    return envelope["record"]


def profile_check(profile):
    exact_fields(profile, "recipient_id configuration_id max_charge_current_a min_efficiency")
    require(identifier(profile["recipient_id"]) and identifier(profile["configuration_id"]),
            "invalid recipient profile identity")
    current, efficiency = profile["max_charge_current_a"], profile["min_efficiency"]
    require(numeric(current) and current > 0 and numeric(efficiency) and 0 < efficiency <= 1,
            "invalid recipient limits")


def check_observation(envelope, spec, profile):
    obs = checked_envelope(envelope)
    exact_fields(obs, "check_id configuration_id configuration_sha256 dependency dependency_sha256 "
                 "fact_id revision observed unit limit comparison result evidence_class")
    check, dependency, unit, field, direction = spec
    require(obs["check_id"] == check and obs["dependency"] == dependency
            and obs["configuration_id"] == profile["configuration_id"]
            and obs["configuration_sha256"] == digest(profile)
            and obs["unit"] == unit and obs["comparison"] == direction
            and numeric(obs["limit"]) and obs["limit"] == profile[field]
            and obs["evidence_class"] == "SYNTHETIC_HOST"
            and is_digest(obs["dependency_sha256"]) and identifier(obs["revision"])
            and (obs["fact_id"] is None or identifier(obs["fact_id"])), "observation scope mismatch")
    value = obs["observed"]
    if obs["result"] == "UNRESOLVED":
        require(value is None, "unresolved observation asserts a value")
    else:
        require(obs["fact_id"] is not None and numeric(value) and value > 0
                and (unit != "ratio" or value <= 1), "invalid observation value")
        passes = value <= profile[field] if direction == "max" else value >= profile[field]
        require(obs["result"] == ("PASS" if passes else "FAIL"), "declared comparison inconsistent")
    return obs


def verify_delivery(delivery, profile, expected_delivery_sha256, expected_source_sha256):
    """Check declared comparisons and externally supplied pins; not authenticity or acceptance."""
    require(is_digest(expected_delivery_sha256) and is_digest(expected_source_sha256),
            "expected pins required")
    exact_fields(delivery, "schema required_capabilities record_envelope")
    require(delivery["schema"] == SCHEMA, "unsupported contract version")
    require(delivery["required_capabilities"] == CAPABILITIES, "unsupported capability set")
    require(digest(delivery) == expected_delivery_sha256, "delivery differs from expected pin")
    profile_check(profile)
    envelope = delivery["record_envelope"]
    record = checked_envelope(envelope)
    exact_fields(record, "recipient_id configuration_id profile_sha256 source_manifest_sha256 "
                 "profiles_file_sha256 change_case_sha256 engine_version baseline_revision "
                 "active_revision checks recipient_decision acceptance conformance limitation")
    require(record["recipient_id"] == profile["recipient_id"]
            and record["configuration_id"] == profile["configuration_id"]
            and record["profile_sha256"] == digest(profile)
            and record["source_manifest_sha256"] == expected_source_sha256
            and is_digest(record["profiles_file_sha256"]) and is_digest(record["change_case_sha256"]),
            "recipient or provenance scope mismatch")
    require(record["recipient_decision"] == "NOT_RECORDED" and record["acceptance"] == "NOT RUN"
            and record["conformance"] == "C0" and record["limitation"] == LIMITATION,
            "producer authority or scope mismatch")
    require(identifier(record["baseline_revision"]) and identifier(record["active_revision"])
            and record["baseline_revision"] != record["active_revision"]
            and isinstance(record["engine_version"], str)
            and re.fullmatch(r"[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}", record["engine_version"]) is not None,
            "invalid version identity")
    require(isinstance(record["checks"], list) and len(record["checks"]) == len(CHECKS),
            "check inventory mismatch")
    results = []
    for row, spec in zip(record["checks"], CHECKS):
        exact_fields(row, "check_id action baseline observation active_fact_id active_revision matches_full_reference")
        require(row["check_id"] == spec[0] and row["active_revision"] == record["active_revision"]
                and (row["active_fact_id"] is None or identifier(row["active_fact_id"]))
                and type(row["matches_full_reference"]) is bool, "check scope mismatch")
        old, current = (check_observation(row[key], spec, profile) for key in ("baseline", "observation"))
        require(old["revision"] == record["baseline_revision"], "baseline identity mismatch")
        if row["action"] == "RETAIN_SYNTHETIC_OBSERVATION":
            require(row["baseline"] == row["observation"] and old["result"] == "PASS"
                    and row["active_fact_id"] is not None, "invalid retention")
        elif row["action"] == "REEXECUTE":
            require(current["revision"] == record["active_revision"]
                    and current["fact_id"] == row["active_fact_id"], "active identity mismatch")
        else:
            raise ValueError("unsupported check action")
        results.append({"check_id": spec[0], "result": current["result"], "action": row["action"]})
    return {"schema": "synthetic.standalone-delivery-review/1",
            "delivery_sha256": expected_delivery_sha256, "source_manifest_sha256": expected_source_sha256,
            "recipient_id": profile["recipient_id"], "configuration_id": profile["configuration_id"],
            "declared_record_checks": "PASS", "results": results,
            "review_required": any(r["result"] != "PASS" for r in results)
                or not all(row["matches_full_reference"] for row in record["checks"]),
            "source_authentication": "NOT VERIFIED", "reference_equivalence": "NOT INDEPENDENTLY VERIFIED",
            "reuse_authorized": False, "recipient_decision": "NOT_RECORDED",
            "acceptance": "NOT RUN", "conformance": "C0"}


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def refuse_constant(value):
    raise ValueError("nonfinite JSON value")


def read_json(path):
    with Path(path).open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    require(len(raw) <= MAX_BYTES, "input exceeds declared size limit")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_pairs, parse_constant=refuse_constant)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--delivery", type=Path, required=True)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--expected-delivery-sha256", required=True)
    parser.add_argument("--expected-source-sha256", required=True)
    args = parser.parse_args()
    try:
        result = verify_delivery(read_json(args.delivery), read_json(args.profile),
                                 args.expected_delivery_sha256, args.expected_source_sha256)
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError) as exc:
        parser.exit(2, f"delivery refused: {exc}\n")
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
