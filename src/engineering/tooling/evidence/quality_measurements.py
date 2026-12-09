"""Measure supplied revision-bound test records without claiming assurance.

Every denominator is reconciled against a controlled register: requirement coverage
against the controlled obligation register, workflow coverage against the expected
verification gates. A metric whose population was merely supplied by the caller would
report the coverage of whatever the caller happened to include.
"""
# SPDX-License-Identifier: MIT
from collections import Counter
import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
import re

STATES = {"PASS", "FAIL", "ERROR", "SKIPPED", "PARTIAL", "EXPECTED_FAILURE",
          "UNEXPECTED_SUCCESS", "INCOMPLETE"}
WF_STATES = {"PASS", "FAIL", "MISSING", "RUNNING", "INCOMPLETE"}
ENVIRONMENT_FIELDS = ("python", "implementation", "platform", "compiler",
                      "verification_requirements_sha256")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def hex_id(value, size):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{" + str(size) + "}", value) is not None


def metric(count, total):
    return {"count": count, "total": total, "fraction": count / total if total else None}


# The parts of the reconciliation that define scope. Population changes that are the
# measurement result (gates without a result) do not make two runs incomparable.
SCOPE_FIELDS = ("obligations_total", "trace_rows_outside_register",
                "obligations_without_trace_row", "expected_gates_total", "gates_outside_expected")


def scope(measurement):
    return {key: measurement["reconciliation"][key] for key in SCOPE_FIELDS}


def snapshot(unit, aggregate, obligations, expected_gates, environment):
    """Measure one revision against the controlled registers that define coverage."""
    revision = unit.get("source_commit")
    manifest = unit.get("requirements_manifest_sha256")
    require(unit.get("schema") == "zarc.unit-execution/1" and hex_id(revision, 40)
            and hex_id(manifest, 64), "invalid unit record identity")
    require(aggregate.get("commit") == revision, "workflow revision mismatch")
    outcomes = unit["test_outcomes"]
    require(isinstance(outcomes, dict) and outcomes and all(isinstance(k, str) and k.strip()
            and isinstance(v, str) and v in STATES for k, v in outcomes.items()), "invalid test outcomes")
    counts = dict(Counter(outcomes.values()))
    require(unit.get("test_summary") == counts, "unit summary mismatch")
    trace = unit["trace"]
    require(trace.get("schema") == "zarc.requirement-unit-execution/1"
            and trace.get("source_commit") == revision
            and trace.get("requirements_manifest_sha256") == manifest, "trace identity mismatch")
    rows = trace["rows"]
    require(isinstance(rows, list) and rows, "missing trace rows")
    selectors = {}
    for row in rows:
        key = row["requirement_id"]
        require(isinstance(key, str) and key.strip() and key not in selectors, "duplicate or invalid trace identity")
        links = row["test_execution"]
        require(isinstance(links, list), "invalid trace links")
        ids = []
        for link in links:
            test = link["test_id"]
            require(isinstance(test, str) and test.strip() and test not in ids, "invalid or duplicate selector")
            require(link["execution"] == outcomes.get(test, "NOT RUN"), "trace execution mismatch")
            ids.append(test)
        selectors[key] = sorted(ids)
    workflows = {}
    for row in aggregate["workflows"]:
        name, state = row["name"], row["state"]
        require(isinstance(name, str) and name.strip() and name not in workflows
                and isinstance(state, str) and state in WF_STATES, "invalid workflow row")
        workflows[name] = state
    require(workflows, "empty workflow inventory")
    controlled = set(obligations)
    gates = set(expected_gates)
    require(controlled, "empty controlled obligation register")
    require(gates, "empty expected gate inventory")
    require(isinstance(environment, dict) and set(environment) == set(ENVIRONMENT_FIELDS)
            and all(str(value).strip() for value in environment.values()),
            "incomplete execution environment identity")
    traced = {key for key, ids in selectors.items() if ids and key in controlled}
    linked_pass = sum(1 for key in traced if all(outcomes.get(test) == "PASS" for test in selectors[key]))
    gate_states = {name: workflows[name] for name in gates if name in workflows}
    return {"revision": revision, "manifest": manifest, "test_ids": sorted(outcomes),
            "selectors": selectors, "workflow_names": sorted(workflows),
            "environment": dict(environment),
            "reconciliation": {
                "obligations_total": len(controlled),
                "trace_rows": len(selectors),
                "trace_rows_outside_register": sorted(set(selectors) - controlled),
                "obligations_without_trace_row": sorted(controlled - set(selectors)),
                "expected_gates_total": len(gates),
                "gates_without_result": sorted(gates - set(workflows)),
                "gates_outside_expected": sorted(set(workflows) - gates)},
            "metrics": {"unit_pass": metric(counts.get("PASS", 0), len(outcomes)),
                        "explicit_trace": metric(len(traced), len(controlled)),
                        "linked_unit_pass": metric(linked_pass, len(controlled)),
                        "workflow_pass": metric(sum(x == "PASS" for x in gate_states.values()), len(gates))},
            "unit_states": counts, "workflow_states": dict(Counter(gate_states.values())),
            "unavailable": ["structural coverage", "defect density", "review effectiveness",
                            "requirement volatility", "NFR measurements"], "acceptance": "NOT RUN"}


def compare(previous, current):
    """A trend is comparable only when scope and execution environment are identical."""
    reasons = [key for key in ("manifest", "test_ids", "selectors", "workflow_names", "environment")
               if previous[key] != current[key]]
    if scope(previous) != scope(current):
        reasons.append("reconciliation scope")
    if previous["revision"] == current["revision"]:
        reasons.append("same revision")
    return {"previous_revision": previous["revision"], "current_revision": current["revision"],
            "comparable": not reasons, "reasons": reasons,
            "fraction_delta": {} if reasons else {key: current["metrics"][key]["fraction"] - value["fraction"]
                                                    for key, value in previous["metrics"].items()}}


def strict_object(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError("duplicate JSON field: " + key)
        seen[key] = value
    return seen


def load(path):
    raw = Path(path).read_bytes()
    return json.loads(raw, object_pairs_hook=strict_object), hashlib.sha256(raw).hexdigest()


def environment_identity(root: Path) -> dict:
    """The execution environment a measurement is only comparable within."""
    pins = root / "tools" / "verification-requirements.txt"
    return {"python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "platform": platform.platform(),
            "compiler": os.environ.get("CC") or os.environ.get("ZARC_HOST_CC") or "NOT RECORDED",
            "verification_requirements_sha256": (hashlib.sha256(pins.read_bytes()).hexdigest()
                                                 if pins.is_file() else "NOT RECORDED")}


def controlled_inputs(root: Path):
    """The controlled registers that define the denominators of the metrics."""
    from engineering.tooling.pipeline.reconcile_assessment_pins import register_ids
    from engineering.tooling.verification.aggregate_verification import EXPECTED
    return register_ids(root), set(EXPECTED)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("unit", "aggregate", "output"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--previous-unit")
    parser.add_argument("--previous-aggregate")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[4])
    args = parser.parse_args()
    require(bool(args.previous_unit) == bool(args.previous_aggregate), "both prior records required")
    inputs = [args.unit, args.aggregate] + ([args.previous_unit, args.previous_aggregate] if args.previous_unit else [])
    require(Path(args.output).resolve() not in {Path(p).resolve() for p in inputs}, "output overlaps input")
    obligations, gates = controlled_inputs(args.root)
    environment = environment_identity(args.root)
    records = [load(p) for p in inputs]
    current = snapshot(records[0][0], records[1][0], obligations, gates, environment)
    report = {"schema": "zarc.quality-measurements/2", "current": current,
              "input_sha256": [x[1] for x in records], "trend": None}
    if args.previous_unit:
        report["trend"] = compare(snapshot(records[2][0], records[3][0], obligations, gates, environment),
                                  current)
    with Path(args.output).open("x", encoding="utf-8") as target:
        json.dump(report, target, indent=2, sort_keys=True)
        target.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
