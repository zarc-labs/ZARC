"""Synthetic one-to-many compatibility demonstrator, built on H0.

No recipient acceptance, physical validation, or production reuse is inferred.
The two executable checks compare declared engineering facts with synthetic
recipient limits; they are not ECU simulation or battery safety tests.
"""
from __future__ import annotations

import argparse
import json
import math
from dataclasses import replace
from pathlib import Path
from time import perf_counter_ns

from . import __version__
from .change_impact import assess_impact
from .model import compare_snapshots, fact_key, load_workspace, take_snapshot
from .offline import network_blocked
from .permissions import build_view
from .serialization import load_json, sha256_file, sha256_object, write_json
from .validate import validate_workspace
from engineering.output_policy import checkout_root

ROOT = checkout_root(__file__)
FIXTURES = ROOT / "tests" / "fixtures" / "local-engineering"
PROFILES = FIXTURES / "one-to-many-profiles.json"
CHECKS = (
    ("CHECK-CHARGE", "ITM-BAT-001.max_charge_current", "A", "max_charge_current_a", "max"),
    ("CHECK-EFFICIENCY", "ITM-INV-001.peak_efficiency", "ratio", "min_efficiency", "min"),
)
LIMITATION = "Synthetic declaration checks only; no physical, SIL, HIL or independent acceptance evidence."


def _profiles(document: dict) -> list[dict]:
    if set(document) != {"schema", "profiles"} or document["schema"] != "synthetic.one-to-many-profiles/1":
        raise ValueError("unsupported synthetic profile format")
    profiles = document["profiles"]
    expected = {"recipient_id", "configuration_id", "max_charge_current_a", "min_efficiency"}
    if not isinstance(profiles, list) or len(profiles) != 3:
        raise ValueError("exactly three synthetic profiles required")
    recipients, configurations = set(), set()
    for profile in profiles:
        if not isinstance(profile, dict) or set(profile) != expected:
            raise ValueError("invalid synthetic profile fields")
        for field in ("recipient_id", "configuration_id"):
            value = profile[field]
            if not isinstance(value, str) or not value or not all(c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-" for c in value):
                raise ValueError("invalid synthetic identifier")
        if profile["recipient_id"] in recipients or profile["configuration_id"] in configurations:
            raise ValueError("duplicate synthetic profile identity")
        recipients.add(profile["recipient_id"])
        configurations.add(profile["configuration_id"])
        current, efficiency = profile["max_charge_current_a"], profile["min_efficiency"]
        if (type(current) not in (int, float) or not math.isfinite(current) or current <= 0
                or type(efficiency) not in (int, float) or not math.isfinite(efficiency)
                or not 0 < efficiency <= 1):
            raise ValueError("invalid synthetic profile limit")
    return sorted(profiles, key=lambda p: p["recipient_id"])


def _facts(workspace, revision: str) -> dict:
    # Reuse the H0 disclosure processor for both revisions. The shallow copy
    # changes only the in-memory view selection, never the source manifest.
    selected = replace(workspace, manifest={**workspace.manifest, "active_revision": revision})
    view, _ = build_view(selected, "supplier-export")
    permitted = {key for _, key, _, _, _ in CHECKS}
    return {fact_key(f): f for f in view["facts"] if fact_key(f) in permitted}


def _dependency(fact: dict | None) -> dict | None:
    if fact is None:
        return None
    # The checks consume only source declarations, not derived or unknown facts.
    return {key: fact.get(key) for key in (
        "subject_id", "attribute", "value", "unit", "value_type",
        "authority", "authority_kind", "optional_status", "sensitivity"
    )}


def _observe(spec: tuple, facts: dict, profile: dict, revision: str) -> dict:
    check, key, unit, field, direction = spec
    fact = facts.get(key)
    dependency = _dependency(fact)
    value = fact.get("value") if fact else None
    limit = profile[field]
    result = "UNRESOLVED"
    if (fact and fact.get("authority_kind") == "source"
            and fact.get("optional_status", "verified") == "verified"
            and fact.get("unit") == unit and fact.get("value_type") in {"number", "integer"}
            and type(value) in (int, float) and math.isfinite(value)
            and ((unit == "A" and value > 0) or (unit == "ratio" and 0 < value <= 1))):
        result = "PASS" if (value <= limit if direction == "max" else value >= limit) else "FAIL"
    return {
        "check_id": check,
        "configuration_id": profile["configuration_id"],
        "configuration_sha256": sha256_object(profile),
        "dependency": key,
        "dependency_sha256": sha256_object(dependency),
        "fact_id": fact.get("fact_id") if fact else None,
        "revision": revision,
        "observed": value if result != "UNRESOLVED" else None,
        "unit": unit,
        "limit": limit,
        "comparison": direction,
        "result": result,
        "evidence_class": "SYNTHETIC_HOST",
    }


def _outcome(observation: dict) -> tuple:
    return tuple(observation[k] for k in (
        "check_id", "configuration_sha256", "dependency_sha256", "observed",
        "unit", "limit", "comparison", "result"
    ))


def _seal(record: dict) -> dict:
    return {"record": record, "record_sha256": sha256_object(record)}


def verify_record(envelope: dict) -> bool:
    """Check internal digest consistency only, not signer identity or acceptance."""
    return (isinstance(envelope, dict)
            and set(envelope) == {"record", "record_sha256"}
            and isinstance(envelope["record"], dict)
            and sha256_object(envelope["record"]) == envelope["record_sha256"])


def run_demo(workspace_root: Path, profiles_path: Path, case_path: Path) -> dict:
    workspace_root = Path(workspace_root).resolve()
    profiles_path, case_path = Path(profiles_path).resolve(), Path(case_path).resolve()
    before = take_snapshot(workspace_root)
    profile_pin, case_pin = sha256_file(profiles_path), sha256_file(case_path)
    profiles = _profiles(load_json(profiles_path))
    case = load_json(case_path)
    records = []
    baseline_count = native_count = selected_count = reused_count = 0
    baseline_ns = native_ns = selected_ns = 0

    with network_blocked() as network:
        workspace = load_workspace(workspace_root)
        if validate_workspace(workspace).verdict != "PASS":
            raise ValueError("H0 source validation failed")
        impact = assess_impact(workspace, case)
        if impact["verdict"] != "PASS" or impact["oracle_match"] is not True:
            raise ValueError("H0 change-impact oracle failed")
        baseline_revision = workspace.manifest["baseline_revision"]
        active_revision = workspace.manifest["active_revision"]
        baseline_facts = _facts(workspace, baseline_revision)
        active_facts = _facts(workspace, active_revision)
        changed = set(impact["changed_attributes"])
        source_pin = sha256_file(workspace_root / "workspace.json")
        for profile in profiles:
            # Matched synthetic reference: execute every selected declaration
            # check again, irrespective of its dependency's change status.
            start = perf_counter_ns()
            baseline = {spec[0]: _observe(spec, baseline_facts, profile, baseline_revision)
                        for spec in CHECKS}
            baseline_ns += perf_counter_ns() - start
            baseline_count += len(baseline)
            start = perf_counter_ns()
            reference = {spec[0]: _observe(spec, active_facts, profile, active_revision)
                         for spec in CHECKS}
            native_ns += perf_counter_ns() - start
            native_count += len(reference)
            start = perf_counter_ns()
            selected = []
            for spec in CHECKS:
                check, key, *_ = spec
                old = baseline[check]
                can_reuse = (key not in changed
                             and old["result"] == "PASS"
                             and _dependency(baseline_facts.get(key)) == _dependency(active_facts.get(key))
                             and old["configuration_sha256"] == sha256_object(profile))
                if can_reuse:
                    # Reuse this run's own synthetic observation only. Do not
                    # transfer H0 supplier evidence to a different configuration.
                    current = old
                    action = "RETAIN_SYNTHETIC_OBSERVATION"
                    reused_count += 1
                else:
                    current = _observe(spec, active_facts, profile, active_revision)
                    action = "REEXECUTE"
                    selected_count += 1
                selected.append({
                    "check_id": check, "action": action,
                    "baseline": _seal(old),
                    "observation": _seal(current),
                    "active_fact_id": active_facts.get(key, {}).get("fact_id"),
                    "active_revision": active_revision,
                    "matches_full_reference": _outcome(current) == _outcome(reference[check]),
                })
            selected_ns += perf_counter_ns() - start
            records.append(_seal({
                "recipient_id": profile["recipient_id"],
                "configuration_id": profile["configuration_id"],
                "profile_sha256": sha256_object(profile),
                "source_manifest_sha256": source_pin,
                "profiles_file_sha256": profile_pin,
                "change_case_sha256": case_pin,
                "engine_version": __version__,
                "baseline_revision": baseline_revision,
                "active_revision": active_revision,
                "checks": selected,
                "recipient_decision": "NOT_RECORDED",
                "acceptance": "NOT RUN",
                "conformance": "C0",
                "limitation": LIMITATION,
            }))
    if (compare_snapshots(before, take_snapshot(workspace_root))
            or sha256_file(profiles_path) != profile_pin
            or sha256_file(case_path) != case_pin or network["network_attempts"]):
        raise ValueError("source changed or network activity detected")
    equivalent = all(check["matches_full_reference"]
                     for item in records for check in item["record"]["checks"])
    # These are deterministic H0 impact classifications in the original H0
    # configuration, not permissions to reuse supplier evidence across OEMs.
    summary = {
        "schema": "synthetic.one-to-many-result/1",
        "evidence_class": "SYNTHETIC_HOST",
        "source_manifest_sha256": source_pin,
        "change_case_sha256": case_pin,
        "profiles_file_sha256": profile_pin,
        "engine_version": __version__,
        "source_unchanged": True,
        "network_attempts": network["network_attempts"],
        "h0_impact": {key: impact[key] for key in (
            "affected_requirements", "unaffected_requirements", "unresolved_requirements",
            "invalidated_evidence", "preserved_evidence", "held_evidence"
        )},
        "h0_evidence_scope": workspace.configuration_id,
        "supplier_evidence_cross_configuration_reuse_authorized": False,
        "recipient_records": records,
        "equivalent_to_full_reference": equivalent,
        "executed_checks": {"baseline": baseline_count, "full_recheck": native_count,
                            "selected_recheck": selected_count, "retained": reused_count},
        "acceptance": "NOT RUN",
        "conformance": "C0",
        "limitation": LIMITATION,
    }
    return {
        "evidence": _seal(summary),
        "benchmark": {
            "scope": "Synthetic Python declaration checks, not an incumbent tool or industrial labor benchmark.",
            "baseline_observation_ns": baseline_ns,
            "full_recheck_ns": native_ns,
            "selected_recheck_ns": selected_ns,
            "elapsed_scope": "In-memory checks and selection only; excludes input validation, export and human effort.",
            "cost_savings": "NOT MEASURED",
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "one-to-many")
    args = parser.parse_args()
    output = args.out.resolve()
    # Do not permit a user-selected output directory to write into source
    # fixtures or arbitrary tracked directories.
    build = (ROOT / "build").resolve()
    if not output.is_relative_to(build) or output == build:
        parser.error("--out must be a subdirectory of build/")
    try:
        result = run_demo(FIXTURES / "supplier-workspace", PROFILES, FIXTURES / "cases" / "H0-03.json")
        write_json(output / "summary.json", result["evidence"])
        write_json(output / "benchmark.json", result["benchmark"])
        for item in result["evidence"]["record"]["recipient_records"]:
            write_json(output / (item["record"]["recipient_id"] + ".json"), item)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(2, f"demonstrator refused: {exc}\n")
    summary = result["evidence"]["record"]
    print(json.dumps({"equivalent_to_full_reference": summary["equivalent_to_full_reference"],
                      "executed_checks": summary["executed_checks"],
                      "acceptance": "NOT RUN"}, indent=2))
    return 0 if summary["equivalent_to_full_reference"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
