# SPDX-License-Identifier: Apache-2.0
"""Check candidate clause review inventory; never grant acceptance.

`check()` returns every error; importing this module verifies nothing. A review
record carries a digest of the clause text and acceptance criterion it was
written against, so a changed clause invalidates the review instead of leaving a
stale record that still looks structurally valid.
"""
import csv
import hashlib
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
A = ROOT / "docs/architecture/5.0.0"
FROZEN = ROOT / "docs/requirements/5.0.0/clauses.csv"
HEADER = ("Clause_ID", "Inherited_Primary", "Proposed_Support", "Proposed_Interfaces",
          "Candidate_Finding", "Acceptance_Review_Focus", "Reviewed_Basis",
          "Review_Status", "Acceptance")
BOUND_FIELDS = ("Scope", "Requirement", "Acceptance")
# Owner dispositions recorded under the 2026-12-17 delegation (provenance anchor:
# docs/governance/owner-delegation-2026-12-17.md). The provenance token is mandatory:
# it discloses delegated owner-delegated / agent-executed review and forbids implying a
# named-human personal review. Undispositioned or promoted statuses are refused.
DELEGATED_DISPOSITIONS = ("OWNER_ACCEPTED; DELEGATED_AGENT_EXECUTED_2026-12-17",
                          "OWNER_ACCEPTED_WITH_NOTE; DELEGATED_AGENT_EXECUTED_2026-12-17",
                          "OWNER_REJECTED; DELEGATED_AGENT_EXECUTED_2026-12-17")


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        return list(reader), tuple(reader.fieldnames or ())


def basis(row):
    """The exact normative clause text a review must have been written against."""
    return hashlib.sha256("\0".join(row.get(name, "") for name in BOUND_FIELDS).encode("utf-8")).hexdigest()


def references(value):
    return value.split(";")


def check():
    errors = []
    review, header = rows(A / "review/clause-review.csv")
    frozen, _ = rows(FROZEN)
    trace_rows, _ = rows(A / "traceability/clause-traceability.csv")
    components = {r["Component_ID"] for r in rows(A / "components.csv")[0]}
    interfaces = {r["Interface_ID"] for r in rows(A / "interfaces.csv")[0]}
    if header != HEADER:
        errors.append(f"clause-review.csv: header {header} does not bind reviews to the reviewed text")
    # A repeated trace identity would let a later row replace an earlier one.
    for identifier, count in sorted(Counter(r["Clause_ID"] for r in trace_rows).items()):
        if count > 1:
            errors.append(f"{identifier}: {count} clause trace records")
    trace = {r["Clause_ID"]: r for r in trace_rows}
    if len(frozen) != 46 or len({r["Clause_ID"] for r in frozen}) != 46:
        errors.append("controlled clause inventory must contain 46 unique identities")
    if len(trace_rows) != 46 or set(trace) != {r["Clause_ID"] for r in frozen}:
        errors.append("clause trace inventory does not match controlled clauses")
    if len(review) != 46:
        errors.append(f"expected 46 review records, got {len(review)}")
    for identifier, count in sorted(Counter(r["Clause_ID"] for r in review).items()):
        if count > 1:
            errors.append(f"{identifier}: {count} review records")
    frozen_by_id = {r["Clause_ID"]: r for r in frozen}
    if {r["Clause_ID"] for r in review} != set(frozen_by_id):
        errors.append("review Clause_ID set does not match frozen clauses")
    for r in review:
        cid = r["Clause_ID"]
        if cid not in trace:
            errors.append(f"{cid}: missing clause trace record")
        elif r["Inherited_Primary"] != trace[cid]["Component_ID"]:
            errors.append(f"{cid}: Inherited_Primary mismatch")
        support = references(r["Proposed_Support"])
        if not all(support) or len(set(support)) != len(support):
            errors.append(f"{cid}: empty or repeated supporting component")
        elif not set(support) <= components:
            errors.append(f"{cid}: unknown component in Proposed_Support")
        linked = references(r["Proposed_Interfaces"])
        if not all(linked) or len(set(linked)) != len(linked):
            errors.append(f"{cid}: empty or repeated proposed interface")
        elif not set(linked) <= interfaces:
            errors.append(f"{cid}: unknown interface in Proposed_Interfaces")
        if not r["Candidate_Finding"].strip() or not r["Acceptance_Review_Focus"].strip():
            errors.append(f"{cid}: empty finding or review focus")
        if cid in frozen_by_id and r.get("Reviewed_Basis") != basis(frozen_by_id[cid]):
            errors.append(f"{cid}: review is not bound to the current clause text and acceptance criterion")
        if r["Review_Status"] not in DELEGATED_DISPOSITIONS:
            errors.append(f"{cid}: review status is not a recorded delegated-owner disposition")
        if r["Acceptance"] != "NOT RUN":
            errors.append(f"{cid}: acceptance is not NOT RUN")
    return errors


def main():
    errors = check()
    if errors:
        for message in errors:
            print(f"FAIL: {message}", file=sys.stderr)
        return 1
    trace_rows, _ = rows(A / "traceability/clause-traceability.csv")
    blanket = sorted(r["Clause_ID"] for r in trace_rows
                     if r.get("Allocation_Basis") == "BLANKET_DEFAULT")
    print(f"46/46 separate clause review records bound to the reviewed clause text; owner "
          f"dispositions recorded under delegated authority (2026-12-17); "
          f"no independent acceptance.")
    print(f"{len(blanket)}/46 clause rows are blanket-allocated by a keyword-free rule. "
          "Their records above bind clause text only, not the winning rule or allocation "
          "basis, so they carry no rule-bound blanket allocation review; they are declared "
          "out of the requirement-keyed obligation set in "
          "verify_allocation_review.CLAUSE_BLANKET_OUT_OF_SCOPE, where the population is "
          "recomputed and machine-checked. Independent review of them remains OPEN.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
