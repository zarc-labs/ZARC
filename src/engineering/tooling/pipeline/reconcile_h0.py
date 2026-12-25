"""Reconcile candidate H0 reviews against the exact controlled inventory."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import subprocess

from engineering.pipeline.generate_implementation_register import make, make_test_trace
from engineering.output_policy import (Refusal, add_read_only_option, dry_run_notice, is_checkout,
                                       resolve_report_path)
from engineering.local_exchange.serialization import git_blob_sha1_file
from engineering.pipeline.record_unit_execution import join_outcomes

BASE = Path("docs/requirements")
NOTES = Path("docs/design/local-engineering/h0-candidate-review.json")


def git_blob(path):
    """Controlled-file identity through the single canonical blob helper (MD-D2A-18)."""
    return git_blob_sha1_file(path)


def read_rows(path, key):
    with path.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    indexed = {row[key]: row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError("duplicate controlled identity")
    return indexed


def reconcile(requirements, clauses, notes, trace, execution=None):
    if notes["schema"] != "zarc.h0-candidate-review/1" or notes["review_kind"] != "AI_ASSISTED_CANDIDATE_REVIEW":
        raise ValueError("unsupported candidate review")
    parents = {key: row for key, row in requirements.items() if row["Scope"] == "H0"}
    children = {key: row for key, row in clauses.items()
                if row["Parent_ID"] in parents or row["Scope"] == "H0"}
    expected = {**parents, **children}
    review = {row["requirement_id"]: row for row in notes["rows"]}
    if len(review) != len(notes["rows"]) or set(review) != set(expected):
        raise ValueError("incomplete or duplicate H0 review inventory")
    traced = {row["requirement_id"]: row for row in trace["rows"]}
    if len(traced) != len(trace["rows"]) or not set(expected) <= set(traced):
        raise ValueError("missing trace rows")
    observed = {}
    if execution is not None:
        if (execution["source_commit"] != trace["source_commit"]
                or execution["requirements_manifest_sha256"] != trace["requirements_manifest_sha256"]
                or execution["schema"] != "zarc.unit-execution/1"):
            raise ValueError("execution identity mismatch")
        if (execution["trace"]["source_commit"] != trace["source_commit"]
                or execution["trace"]["requirements_manifest_sha256"] != trace["requirements_manifest_sha256"]):
            raise ValueError("execution trace identity mismatch")
        if execution["trace"] != join_outcomes(trace, execution["test_outcomes"], trace["source_commit"]):
            raise ValueError("execution trace differs from recomputed outcomes")
        observed = {r["requirement_id"]: r for r in execution["trace"]["rows"]}
        if len(observed) != len(execution["trace"]["rows"]) or set(observed) != set(traced):
            raise ValueError("execution trace inventory mismatch")
    rows = []
    for key, source in expected.items():
        note, link = review[key], traced[key]
        scope = source["Scope"]
        expected_disposition = "CANDIDATE_PARTIAL" if scope == "H0" else "LATER_SCOPE_OPEN"
        if (note["scope"] != scope or link["scope"] != scope
                or note["disposition"] != expected_disposition
                or note["acceptance"] != "NOT RUN" or not note["assessment"] or not note["remaining"]):
            raise ValueError("review scope or disposition mismatch: " + key)
        if key in observed:
            supplied = observed[key]
            if [r["test_id"] for r in supplied["test_execution"]] != link["unit_test_ids"]:
                raise ValueError("execution selector mismatch: " + key)
            execution_state = supplied["execution_state"]
        else:
            execution_state = "NOT SUPPLIED"
        rows.append({"requirement_id": key, "parent_id": source.get("Parent_ID", ""),
                     "scope": scope, "requirement": source["Requirement"],
                     "acceptance_criteria": source["Acceptance"], "candidate_assessment": note["assessment"],
                     "remaining": note["remaining"], "disposition": expected_disposition,
                     "candidate_sources": link["source_paths"], "test_reference": link["test_reference"],
                     "unit_test_ids": link["unit_test_ids"], "execution_state": execution_state,
                     "independent_review": "NOT RECORDED", "acceptance": "NOT RUN"})
    return {"schema": "zarc.h0-reconciliation/1", "source_commit": trace["source_commit"],
            "requirements_manifest_sha256": trace["requirements_manifest_sha256"],
            "requirements_blob": notes["requirements_blob"], "clauses_blob": notes["clauses_blob"],
            "h0_parents": len(parents), "related_clauses": len(children),
            "rows": rows, "review_kind": notes["review_kind"], "acceptance": "NOT RUN",
            "limitations": ["Structural join and candidate semantic notes only; no independent verdict.",
                            "Execution report, if supplied, must be obtained from a trusted exact-revision run.",
                            "Linked unit checks do not satisfy the full normative acceptance criteria."]}


def build(root, execution=None):
    root = Path(root).resolve()
    if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"],
                               cwd=root, text=True):
        raise ValueError("tracked checkout changes")
    notes = json.loads((root / NOTES).read_text(encoding="utf-8"))
    for filename, pin in (("requirements.csv", "requirements_blob"), ("clauses.csv", "clauses_blob")):
        if git_blob(root / BASE / filename) != notes[pin]:
            raise ValueError("controlled input changed; review notes must be reassessed")
    report = reconcile(read_rows(root / BASE / "requirements.csv", "ID"),
                       read_rows(root / BASE / "clauses.csv", "Clause_ID"),
                       notes, make_test_trace(make(root)), execution)
    # No hard-coded scope count: reconcile() already requires the review notes to cover
    # exactly the H0 parents and related clauses in the controlled register, and the
    # observed counts are reported instead of compared to a baseline that may change.
    if (subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
            != report["source_commit"] or subprocess.check_output(
                ["git", "status", "--porcelain", "--untracked-files=no"], cwd=root, text=True)):
        raise ValueError("checkout changed during review")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    add_read_only_option(parser)
    parser.add_argument("--execution", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[4]
    if not is_checkout(root):
        raise Refusal("docs/requirements", "the H0 reconciliation reads the controlled requirements "
                      "register and review notes out of the repository, which the installed wheel "
                      "does not ship",
                      expected="a run from a source checkout holding docs/requirements and "
                               "docs/design/local-engineering, or "
                               "engineering.output_policy.CHECKOUT_ROOT set to one")
    out = resolve_report_path(args.out, root, usage=parser.error)
    execution = json.loads(args.execution.read_text(encoding="utf-8")) if args.execution else None
    report = build(root, execution)
    if not dry_run_notice(out, dry_run=args.dry_run):
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("x", encoding="utf-8") as target:
            json.dump(report, target, indent=2, sort_keys=True)
            target.write("\n")
    print(f"H0 review inventory reconciled: {report['h0_parents']} H0 parents and "
          f"{report['related_clauses']} related clauses from the controlled register; acceptance NOT RUN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
