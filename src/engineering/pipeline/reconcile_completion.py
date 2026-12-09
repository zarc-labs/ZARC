"""Exact-revision completion inventory; no acceptance inferred from test links."""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from .generate_implementation_register import make, make_test_trace
from .record_unit_execution import UNSUCCESSFUL, checkout_identity, join_outcomes


def development_verdict(execution, trace):
    """Recompute the verdict from recorded outcomes instead of carrying it forward."""
    states = execution["test_outcomes"].values()
    failed = any(state in UNSUCCESSFUL for state in states)
    incomplete = any(state == "INCOMPLETE" for state in states)
    unresolved = sum(trace["summary"].get(state, 0) for state in
                     ("MISSING EXECUTION", "LINKED UNIT TESTS NOT ALL PASSED"))
    return "FAIL" if failed or incomplete or unresolved else "PASS"


def reconcile(register, execution):
    revision = register["source_commit"]
    manifest = register["requirements_manifest_sha256"]
    if (execution["schema"] != "zarc.unit-execution/1"
            or execution["source_commit"] != revision
            or execution["requirements_manifest_sha256"] != manifest
            or execution["acceptance"] != "NOT RUN"):
        raise ValueError("execution identity or scope mismatch")
    trace = make_test_trace(register)
    outcomes = execution["test_outcomes"]
    if not isinstance(outcomes, dict):
        raise ValueError("invalid test outcomes")
    expected = join_outcomes(trace, outcomes, revision)
    if execution["trace"] != expected:
        raise ValueError("execution trace differs from recomputed outcomes")
    if execution["test_summary"] != dict(Counter(outcomes.values())):
        raise ValueError("execution summary differs from recorded outcomes")
    # A carried verdict that disagrees with the outcomes it summarises is not evidence.
    verdict = development_verdict(execution, expected)
    if execution["development_verdict"] != verdict:
        raise ValueError("development verdict contradicts recorded outcomes")
    if len(register["rows"]) != 426 or len({r["id"] for r in register["rows"]}) != 426:
        raise ValueError("incomplete or duplicate controlled inventory")
    counts = Counter(r["kind"] for r in register["rows"])
    if dict(counts) != {"requirement": 380, "clause": 46}:
        raise ValueError("parent and clause inventory mismatch")
    states = {row["requirement_id"]: row for row in expected["rows"]}
    rows = []
    for item in register["rows"]:
        row = states[item["id"]]
        if item["acceptance"] != "NOT RUN" or row["acceptance"] != "NOT RUN":
            raise ValueError("acceptance must remain distinct")
        candidate = item["candidate"]
        state = row["execution_state"]
        link = (candidate or {}).get("additional_links", {})
        workflow_refs = link.get("workflow_test_refs", [])
        actions = []
        if candidate is None:
            actions.append("IDENTIFY_IMPLEMENTATION_AND_VERIFICATION_SCOPE")
        elif row["test_execution"]:
            actions.append("REVIEW_FULL_ACCEPTANCE_CRITERIA_AND_OTHER_REQUIRED_EVIDENCE"
                           if state == "LINKED UNIT TESTS PASSED"
                           else "RESOLVE_MISSING_OR_NONPASSING_TEST_EXECUTION")
        else:
            actions.append("MAP_EXECUTABLE_TESTS_OR_OTHER_APPLICABLE_EVIDENCE")
        if workflow_refs:
            # Workflow evidence is never joined by this inventory, so it stays an
            # independent obligation even where the unit selectors already passed.
            actions.append("COLLECT_EXACT_WORKFLOW_TEST_EVIDENCE_AND_REVIEW_CRITERIA")
        rows.append({"requirement_id": item["id"], "parent_id": item["parent_id"],
                     "kind": item["kind"], "scope": item["scope"], "gate": item["gate"],
                     "requirement": item["requirement"], "acceptance_criteria": item["acceptance_criteria"],
                     "component": item["component"], "interfaces": item["interfaces"],
                     "verification_strategy": item["verification_strategy"],
                     "candidate_scope": row["candidate_scope"],
                     "candidate_sources": candidate["paths"] if candidate else [],
                     "test_execution": row["test_execution"], "execution_state": state,
                     "workflow": link.get("workflow"), "workflow_test_refs": workflow_refs,
                     "workflow_execution": "NOT JOINED" if workflow_refs else "NOT LINKED",
                     "next_action": actions, "semantic_review": "NOT REVIEWED",
                     "independent_review": "NOT RECORDED", "acceptance": "NOT RUN"})
    return {"schema": "zarc.completion-inventory/1", "source_commit": revision,
            "requirements_manifest_sha256": manifest, "rows": rows,
            "inventory_counts": dict(counts),
            "next_action_counts": dict(Counter(action for row in rows
                                               for action in row["next_action"])),
            "execution_state_counts": dict(Counter(r["execution_state"] for r in rows)),
            "development_verdict": verdict,
            "acceptance": "NOT RUN",
            "limitations": ["Complete structural inventory is not complete semantic assessment.",
                            "Execution report must come from a trusted exact-revision run.",
                            "Each obligation carries every independent next action, not one.",
                            "Workflow references are not joined to execution results by this unit inventory.",
                            "No parent-to-clause inference and no acceptance inferred from linked tests."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execution", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    out = args.out.resolve()
    if not out.is_relative_to(root / "build"):
        parser.error("output must be under build/")
    revision = checkout_identity(root)
    execution = json.loads(args.execution.read_text(encoding="utf-8"))
    report = reconcile(make(root), execution)
    if report["source_commit"] != revision or checkout_identity(root) != revision:
        raise ValueError("checkout changed during reconciliation")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, sort_keys=True, indent=2)
        handle.write("\n")
    print(f"{len(report['rows'])} controlled rows reconciled; semantic review and acceptance remain open")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
