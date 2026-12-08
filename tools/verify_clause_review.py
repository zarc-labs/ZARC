# SPDX-License-Identifier: MIT
"""Check candidate clause review inventory; never grant acceptance."""
import csv
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
A=ROOT/"docs/architecture/5.0.0"
def rows(path):
    with path.open(encoding="utf-8",newline="") as f:return list(csv.DictReader(f))
review=rows(A/"review/clause-review.csv")
frozen=rows(ROOT/"docs/requirements/5.0.0/clauses.csv")
trace={r["Clause_ID"]:r for r in rows(A/"traceability/clause-traceability.csv")}
components={r["Component_ID"] for r in rows(A/"components.csv")}
interfaces={r["Interface_ID"] for r in rows(A/"interfaces.csv")}
errors = []
if len(review) != 46:
    errors.append(f"expected 46 review records, got {len(review)}")
if len({r["Clause_ID"] for r in review}) != 46:
    errors.append("duplicate Clause_ID in review")
if {r["Clause_ID"] for r in review} != {r["Clause_ID"] for r in frozen}:
    errors.append("review Clause_ID set does not match frozen clauses")
for r in review:
    cid = r["Clause_ID"]
    if cid not in trace:
        errors.append(f"{cid}: missing clause trace record")
    elif r["Inherited_Primary"] != trace[cid]["Component_ID"]:
        errors.append(f"{cid}: Inherited_Primary mismatch")
    if not set(r["Proposed_Support"].split(";")) <= components:
        errors.append(f"{cid}: unknown component in Proposed_Support")
    if not set(r["Proposed_Interfaces"].split(";")) <= interfaces:
        errors.append(f"{cid}: unknown interface in Proposed_Interfaces")
    if not r["Candidate_Finding"].strip() or not r["Acceptance_Review_Focus"].strip():
        errors.append(f"{cid}: empty finding or review focus")
    if r["Review_Status"] != "AI_ASSISTED_CANDIDATE_REVIEW; OWNER_DISPOSITION_PENDING":
        errors.append(f"{cid}: unexpected Review_Status")
    if r["Acceptance"] != "NOT RUN":
        errors.append(f"{cid}: acceptance is not NOT RUN")
if errors:
    for e in errors:
        print(f"FAIL: {e}", file=sys.stderr)
    sys.exit(1)
print("46/46 separate candidate clause review records; no independent approval or acceptance.")
