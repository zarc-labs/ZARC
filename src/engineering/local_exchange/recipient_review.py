"""Offline review of a synthetic one-to-many recipient record.

Digest consistency and a separately supplied expected pin are not signatures.
No function in this module accepts supplier evidence on a recipient's behalf.
"""
from __future__ import annotations

import argparse
import json
import math
from dataclasses import replace
from pathlib import Path

from .one_to_many import CHECKS, PROFILES, _profiles, verify_record
from .model import compare_snapshots, fact_key, load_workspace, take_snapshot
from .offline import network_blocked
from .permissions import build_view
from .serialization import load_json, sha256_file, sha256_object
from .validate import validate_workspace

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
        _require(type(row["matches_full_reference"]) is bool, "invalid reference comparison flag")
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


def _allowed_facts(workspace, revision):
    selected = replace(workspace, manifest={**workspace.manifest, "active_revision": revision})
    view, _ = build_view(selected, "supplier-export")
    return {fact_key(fact): fact for fact in view["facts"]}


def _source_expectation(spec, fact, profile):
    """Independently recompute from the permitted source declaration."""
    _, _, unit, field, direction = spec
    projection = None if fact is None else {
        k: fact.get(k) for k in ("subject_id", "attribute", "value", "unit",
                                "value_type", "authority", "authority_kind",
                                "optional_status", "sensitivity")
    }
    value = None if fact is None else fact.get("value")
    valid = (
        fact is not None
        and fact.get("authority_kind") == "source"
        and fact.get("optional_status", "verified") == "verified"
        and fact.get("unit") == unit
        and fact.get("value_type") in {"integer", "number"}
        and type(value) in (int, float)
        and math.isfinite(value)
        and value > 0
        and (unit != "ratio" or value <= 1)
    )
    if not valid:
        value, verdict = None, "UNRESOLVED"
    elif direction == "max":
        verdict = "FAIL" if value > profile[field] else "PASS"
    else:
        verdict = "FAIL" if value < profile[field] else "PASS"
    return (sha256_object(projection), None if fact is None else fact.get("fact_id"),
            value, verdict)


def review_against_workspace(envelope, profile, expected_record_sha256,
                             expected_source_sha256, workspace_root):
    """Recheck permitted facts against an authorized, pinned synthetic workspace.

    This proves consistency with these local inputs, not measurement validity
    or independent organization participation.
    """
    result = review_record(envelope, profile, expected_record_sha256,
                           expected_source_sha256)
    root = Path(workspace_root).resolve()
    before = take_snapshot(root)
    with network_blocked() as network:
        _require(sha256_file(root / "workspace.json") == expected_source_sha256,
                 "local source manifest pin mismatch")
        workspace = load_workspace(root)
        _require(validate_workspace(workspace).verdict == "PASS",
                 "local source validation failed")
        record = envelope["record"]
        _require(record["baseline_revision"] == workspace.manifest["baseline_revision"]
                 and record["active_revision"] == workspace.manifest["active_revision"],
                 "local source revision mismatch")
        old_facts = _allowed_facts(workspace, record["baseline_revision"])
        new_facts = _allowed_facts(workspace, record["active_revision"])
        for row, spec in zip(record["checks"], CHECKS):
            key = spec[1]
            old = _source_expectation(spec, old_facts.get(key), profile)
            new = _source_expectation(spec, new_facts.get(key), profile)
            baseline = row["baseline"]["record"]
            observation = row["observation"]["record"]
            _require((baseline["dependency_sha256"], baseline["fact_id"],
                      baseline["observed"], baseline["result"]) == old,
                     "baseline observation differs from local source")
            _require(row["active_fact_id"] == new[1],
                     "active fact identity differs from local source")
            _require((observation["dependency_sha256"], observation["observed"],
                      observation["result"]) == (new[0], new[2], new[3]),
                     "active observation differs from local source")
            if row["action"] == "RETAIN_SYNTHETIC_OBSERVATION":
                _require(old[0] == new[0] and old[2:] == new[2:] and old[3] == "PASS",
                         "retained observation no longer valid for local source")
            _require(row["matches_full_reference"] is True,
                     "producer reported reference mismatch")
    _require(not compare_snapshots(before, take_snapshot(root))
             and network["network_attempts"] == 0,
             "local source changed or network activity detected")
    result["reference_equivalence"] = "MATCHED LOCAL SYNTHETIC SOURCE"
    result["source_unchanged"] = True
    result["network_attempts"] = 0
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path, required=True)
    parser.add_argument("--recipient", required=True)
    parser.add_argument("--expected-record-sha256", required=True)
    parser.add_argument("--expected-source-sha256", required=True)
    parser.add_argument("--profiles", type=Path, default=PROFILES)
    parser.add_argument("--workspace", type=Path, help="authorized synthetic source workspace for local recomputation")
    args = parser.parse_args()
    try:
        profiles = _profiles(load_json(args.profiles))
        profile = next((p for p in profiles if p["recipient_id"] == args.recipient), None)
        _require(profile is not None, "unknown recipient")
        envelope = load_json(args.record)
        if args.workspace is None:
            result = review_record(envelope, profile, args.expected_record_sha256,
                                   args.expected_source_sha256)
        else:
            result = review_against_workspace(envelope, profile, args.expected_record_sha256,
                                              args.expected_source_sha256, args.workspace)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.exit(2, f"recipient review refused: {exc}\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
