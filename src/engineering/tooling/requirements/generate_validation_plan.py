"""Generate revision-bound stakeholder linkage and qualification planning records."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import csv
import json
from pathlib import Path
import subprocess

from engineering.services.qualification_review import INHERITED_BASIS, RECORDED_BASIS

ROOT = Path(__file__).resolve().parents[4]
REQ = Path("docs/requirements/5.0.0")
TRACE = Path("docs/architecture/5.0.0/traceability")


def read(root, rel, key):
    with (root / rel).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        if key not in fields or len(fields) != len(set(fields)):
            raise ValueError(f"{rel}: invalid header for {key}")
        data = {}
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"{rel}: malformed row")
            identifier = row[key]
            if not identifier or identifier != identifier.strip():
                raise ValueError(f"{rel}: invalid {key}")
            if identifier in data:
                raise ValueError(f"{rel}: duplicate {key}")
            data[identifier] = row
    if not data:
        raise ValueError(f"{rel}: empty register")
    return data


def build(root):
    needs = read(root, REQ / "needs.csv", "ID")
    requirements = read(root, REQ / "requirements.csv", "ID")
    clauses = read(root, REQ / "clauses.csv", "Clause_ID")
    allocations = read(root, TRACE / "requirements-traceability.csv", "Requirement_ID")
    clause_allocations = read(root, TRACE / "clause-traceability.csv", "Clause_ID")
    if set(requirements) != set(allocations) or set(clauses) != set(clause_allocations):
        raise ValueError("incomplete verification allocation")
    need_links = {nid: [] for nid in needs}
    verification = []
    for rid, row in requirements.items():
        ids = row["Stakeholder_needs"].split(";")
        if not ids or len(ids) != len(set(ids)) or not set(ids) <= set(needs):
            raise ValueError(f"{rid}: missing, duplicate or unknown need")
        if row["Parent"] != ids[0]:
            raise ValueError(f"{rid}: primary need differs from ordered links")
        for nid in ids:
            need_links[nid].append(rid)
        alloc = allocations[rid]
        if alloc["Scope"] != row["Scope"] or alloc["Gate"] != row["Gate"]:
            raise ValueError(f"{rid}: inconsistent scope")
        verification.append({"id": rid, "parent_id": "", "scope": row["Scope"],
                             "gate": row["Gate"], "profile": row["Profile"],
                             "planning_basis": RECORDED_BASIS,
                             "component": alloc["Component_ID"], "interfaces": alloc["Interface_IDs"],
                             "method": row["Verification_method"], "acceptance_criterion": row["Acceptance"],
                             "execution": "NOT RUN", "approval": "NOT RECORDED"})
    for cid, row in clauses.items():
        parent = row["Parent_ID"]
        alloc = clause_allocations[cid]
        if parent not in requirements or alloc["Scope"] != row["Scope"] or alloc["Parent_ID"] != parent:
            raise ValueError(f"{cid}: invalid clause allocation")
        verification.append({"id": cid, "parent_id": parent, "scope": row["Scope"],
                             "gate": requirements[parent]["Gate"], "profile": requirements[parent]["Profile"],
                             "planning_basis": INHERITED_BASIS,
                             "component": alloc["Component_ID"], "interfaces": alloc["Interface_IDs"],
                             "method": alloc["Verification_Strategy"], "acceptance_criterion": row["Acceptance"],
                             "execution": "NOT RUN", "approval": "NOT RECORDED"})
    validation = [{"need_id": nid, "need": row["Need"],
                   "linked_requirement_ids": ";".join(need_links[nid]),
                   "linked_count": len(need_links[nid]),
                   "linkage": "LINKED" if need_links[nid] else "UNADDRESSED",
                   "semantic_coverage": "NOT ASSESSED", "stakeholder_confirmation": "NOT RECORDED",
                   "validation": "NOT RUN"} for nid, row in needs.items()]
    return validation, verification


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def clean_checkout_commit(root):
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    changes = subprocess.check_output(
        ["git", "status", "--porcelain=v1", "--untracked-files=no", "--ignore-submodules=none"],
        cwd=root, text=True,
    )
    if changes:
        raise ValueError("tracked working tree or index differs from HEAD")
    return commit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    commit = clean_checkout_commit(ROOT)
    validation, verification = build(ROOT)
    if clean_checkout_commit(ROOT) != commit:
        raise ValueError("checkout changed during validation plan generation")
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "need-validation.csv", validation)
    write_csv(args.out / "qualification-plan.csv", verification)
    summary = {"commit": commit,
               "needs": len(validation), "linked_needs": sum(r["linked_count"] > 0 for r in validation),
               "qualification_records": len(verification),
               "inherited_clause_records": sum(bool(r["parent_id"]) for r in verification),
               "independently_accepted": 0,
               "limitations": "Structural links and planned criteria only; no stakeholder confirmation or qualification execution."}
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
