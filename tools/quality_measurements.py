"""Measure supplied revision-bound test records without claiming assurance."""
# SPDX-License-Identifier: MIT
from collections import Counter
import argparse
import hashlib
import json
from pathlib import Path
import re

STATES = {"PASS", "FAIL", "ERROR", "SKIPPED", "PARTIAL", "EXPECTED_FAILURE",
          "UNEXPECTED_SUCCESS", "INCOMPLETE"}
WF_STATES = {"PASS", "FAIL", "MISSING", "RUNNING", "INCOMPLETE"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def hex_id(value, size):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{" + str(size) + "}", value) is not None


def metric(count, total):
    return {"count": count, "total": total, "fraction": count / total if total else None}


def snapshot(unit, aggregate):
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
    linked_pass = 0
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
        linked_pass += bool(ids) and all(outcomes.get(test) == "PASS" for test in ids)
    workflows = {}
    for row in aggregate["workflows"]:
        name, state = row["name"], row["state"]
        require(isinstance(name, str) and name.strip() and name not in workflows
                and isinstance(state, str) and state in WF_STATES, "invalid workflow row")
        workflows[name] = state
    require(workflows, "empty workflow inventory")
    return {"revision": revision, "manifest": manifest, "test_ids": sorted(outcomes),
            "selectors": selectors, "workflow_names": sorted(workflows),
            "metrics": {"unit_pass": metric(counts.get("PASS", 0), len(outcomes)),
                        "explicit_trace": metric(sum(bool(x) for x in selectors.values()), len(selectors)),
                        "linked_unit_pass": metric(linked_pass, len(selectors)),
                        "workflow_pass": metric(sum(x == "PASS" for x in workflows.values()), len(workflows))},
            "unit_states": counts, "workflow_states": dict(Counter(workflows.values())),
            "unavailable": ["structural coverage", "defect density", "review effectiveness",
                            "requirement volatility", "NFR measurements"], "acceptance": "NOT RUN"}


def compare(previous, current):
    reasons = [key for key in ("manifest", "test_ids", "selectors", "workflow_names")
               if previous[key] != current[key]]
    if previous["revision"] == current["revision"]:
        reasons.append("same revision")
    return {"previous_revision": previous["revision"], "current_revision": current["revision"],
            "comparable": not reasons, "reasons": reasons,
            "fraction_delta": {} if reasons else {key: current["metrics"][key]["fraction"] - value["fraction"]
                                                    for key, value in previous["metrics"].items()}}


def load(path):
    raw = Path(path).read_bytes()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("unit", "aggregate", "output"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--previous-unit")
    parser.add_argument("--previous-aggregate")
    args = parser.parse_args()
    require(bool(args.previous_unit) == bool(args.previous_aggregate), "both prior records required")
    inputs = [args.unit, args.aggregate] + ([args.previous_unit, args.previous_aggregate] if args.previous_unit else [])
    require(Path(args.output).resolve() not in {Path(p).resolve() for p in inputs}, "output overlaps input")
    records = [load(p) for p in inputs]
    current = snapshot(records[0][0], records[1][0])
    report = {"schema": "zarc.quality-measurements/1", "current": current,
              "input_sha256": [x[1] for x in records], "trend": None}
    if args.previous_unit:
        report["trend"] = compare(snapshot(records[2][0], records[3][0]), current)
    with Path(args.output).open("x", encoding="utf-8") as target:
        json.dump(report, target, indent=2, sort_keys=True)
        target.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
