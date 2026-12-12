"""Measure supplied revision-bound test records without claiming assurance."""
# SPDX-License-Identifier: MIT
from collections import Counter
import argparse
import ast
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess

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


def controlled_inventory(revision, manifest_digest, *, root=None):
    """Read the report's own Git revision, without executing historical source."""
    require(hex_id(revision, 40) and hex_id(manifest_digest, 64), "invalid controlled inventory identity")

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root)

    require(git("rev-parse", "--verify", revision + "^{commit}").decode().strip() == revision,
            "inventory revision must identify an exact commit")
    directory = "docs/requirements/5.0.0/"
    raw = git("show", revision + ":" + directory + "manifest.json")
    require(hashlib.sha256(raw).hexdigest() == manifest_digest, "controlled requirements manifest mismatch")
    manifest = json.loads(raw)
    obligations = []
    for name, field, count_key in (("requirements.csv", "ID", "requirements"),
                                   ("clauses.csv", "Clause_ID", "clauses")):
        path = directory + name
        blob = git("rev-parse", revision + ":" + path).decode().strip()
        require(blob == manifest["controlled_file_git_blobs"][path], "controlled register blob mismatch: " + name)
        rows = csv.DictReader(git("cat-file", "blob", blob).decode("utf-8-sig").splitlines(keepends=True))
        ids = [row[field] for row in rows]
        require(len(ids) == manifest["counts"][count_key], "controlled register count mismatch: " + name)
        obligations.extend(ids)
    require(obligations and all(value and value == value.strip() for value in obligations)
            and len(obligations) == len(set(obligations)), "invalid controlled obligation identities")

    source = git("show", revision + ":src/engineering/tooling/verification/aggregate_verification.py")
    assignments = [node for node in ast.parse(source).body
                   if isinstance(node, ast.Assign) and len(node.targets) == 1
                   and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "EXPECTED"]
    require(len(assignments) == 1, "missing or ambiguous controlled workflow inventory")
    gates = ast.literal_eval(assignments[0].value)
    require(isinstance(gates, (tuple, list)) and gates
            and all(isinstance(name, str) and name and name == name.strip() for name in gates)
            and len(gates) == len(set(gates)), "invalid controlled workflow inventory")
    return set(obligations), set(gates)


def snapshot(unit, aggregate, *, inventory=None):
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
    obligations, gates = inventory if inventory is not None else (set(selectors), set(workflows))
    require(obligations and gates, "empty measurement denominator")
    traced = {key for key, ids in selectors.items() if ids and key in obligations}
    linked_pass = sum(all(outcomes.get(test) == "PASS" for test in selectors[key]) for key in traced)
    gate_states = {name: workflows.get(name, "MISSING") for name in gates}
    report = {"revision": revision, "manifest": manifest, "test_ids": sorted(outcomes),
              "selectors": selectors, "workflow_names": sorted(workflows),
              "metrics": {"unit_pass": metric(counts.get("PASS", 0), len(outcomes)),
                          "explicit_trace": metric(len(traced), len(obligations)),
                          "linked_unit_pass": metric(linked_pass, len(obligations)),
                          "workflow_pass": metric(sum(x == "PASS" for x in gate_states.values()), len(gates))},
              "unit_states": counts, "workflow_states": dict(Counter(gate_states.values())),
              "unavailable": ["structural coverage", "defect density", "review effectiveness",
                              "requirement volatility", "NFR measurements"], "acceptance": "NOT RUN"}
    if inventory is not None:
        host = unit.get("host")
        if not (isinstance(host, dict) and all(isinstance(host.get(key), str) and host[key].strip()
                                               for key in ("system", "machine", "python_version"))):
            host = None
        report.update(obligation_ids=sorted(obligations), expected_workflow_names=sorted(gates),
                      recorded_unit_host=host, reconciliation={
                          "obligations_without_trace": sorted(obligations - selectors.keys()),
                          "trace_rows_outside_register": sorted(selectors.keys() - obligations),
                          "workflows_without_result_row": sorted(gates - workflows.keys()),
                          "workflow_rows_outside_inventory": sorted(workflows.keys() - gates),
                      })
    return report


def compare(previous, current):
    reasons = [key for key in ("manifest", "test_ids", "selectors", "workflow_names")
               if previous[key] != current[key]]
    if "obligation_ids" in previous or "obligation_ids" in current:
        reasons.extend(key for key in ("obligation_ids", "expected_workflow_names", "recorded_unit_host")
                       if previous.get(key) != current.get(key))
        if not previous.get("recorded_unit_host") or not current.get("recorded_unit_host"):
            reasons.append("unit host identity missing")
    if previous["revision"] == current["revision"]:
        reasons.append("same revision")
    return {"previous_revision": previous["revision"], "current_revision": current["revision"],
            "comparable": not reasons, "reasons": reasons,
            "fraction_delta": {} if reasons else {key: current["metrics"][key]["fraction"] - value["fraction"]
                                                    for key, value in previous["metrics"].items()}}


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON field: " + key)
        result[key] = value
    return result


def load(path):
    raw = Path(path).read_bytes()
    return json.loads(raw, object_pairs_hook=unique_fields), hashlib.sha256(raw).hexdigest()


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
    def measured_pair(unit, aggregate):
        inventory = controlled_inventory(unit.get("source_commit"), unit.get("requirements_manifest_sha256"))
        return snapshot(unit, aggregate, inventory=inventory)

    current = measured_pair(records[0][0], records[1][0])
    report = {"schema": "zarc.quality-measurements/2", "current": current,
              "input_sha256": [x[1] for x in records], "trend": None}
    if args.previous_unit:
        report["trend"] = compare(measured_pair(records[2][0], records[3][0]), current)
    with Path(args.output).open("x", encoding="utf-8") as target:
        json.dump(report, target, indent=2, sort_keys=True)
        target.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
