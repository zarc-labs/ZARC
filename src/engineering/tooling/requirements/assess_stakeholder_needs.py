"""Project technical assessment coverage onto stakeholder needs, not validation."""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
from collections import Counter
import csv
import json
from pathlib import Path


SCHEMA = "zarc.implementation-assessment-report/1"
# Permitted disposition per review state, mirroring the assessment generator
# (engineering.tooling.pipeline.assess_implementation). A value outside this
# table did not come from that pipeline, so it must not be counted as if it had.
DISPOSITIONS = {
    "RECORDED": {"IMPLEMENTED", "PARTIAL", "NOT_VERIFIED", "NOT_DEMONSTRATED",
                 "CONDITIONAL", "NOT_APPLICABLE", "PHYSICAL_GATE", "EXTERNAL_GATE"},
    "STALE": {"STALE_REVIEW"},
    "PENDING": {"NOT ASSESSED"},
    "REQUIRES_EVIDENCE": {"NOT_VERIFIED"},
}


def index(rows, key):
    result = {}
    for row in rows:
        identifier = row[key]
        if not identifier or identifier in result:
            raise ValueError(f"missing or duplicate identifier: {identifier}")
        result[identifier] = row
    return result


def assess_needs(needs, requirements, clauses, report, revision, manifest):
    """Keep structural linkage, technical review and stakeholder validation separate."""
    if (report.get("schema") != SCHEMA or report.get("source_commit") != revision
            or report.get("requirements_manifest_sha256") != manifest
            or report.get("acceptance") != "NOT RUN"):
        raise ValueError("assessment identity or acceptance mismatch")
    need_index = index(needs, "ID")
    req_index = index(requirements, "ID")
    clause_index = index(clauses, "Clause_ID")
    assessed = index(report["rows"], "requirement_id")
    if set(req_index) & set(clause_index) or set(assessed) != set(req_index) | set(clause_index):
        raise ValueError("assessment inventory differs from controlled rows")
    linked = {identifier: [] for identifier in need_index}
    children = {identifier: [] for identifier in req_index}
    for identifier, row in req_index.items():
        references = row["Stakeholder_needs"].split(";")
        if (row["Parent"] != references[0] or len(set(references)) != len(references)
                or not set(references) <= set(need_index)):
            raise ValueError(f"invalid need linkage: {identifier}")
        if assessed[identifier]["kind"] != "requirement" or assessed[identifier]["parent_id"] != "":
            raise ValueError(f"assessment allocation mismatch: {identifier}")
        for reference in references:
            linked[reference].append(identifier)
    for identifier, row in clause_index.items():
        parent = row["Parent_ID"]
        if (parent not in children or assessed[identifier]["kind"] != "clause"
                or assessed[identifier]["parent_id"] != parent):
            raise ValueError(f"invalid clause linkage: {identifier}")
        children[parent].append(identifier)
    if any(row.get("acceptance") != "NOT RUN" for row in assessed.values()):
        raise ValueError("technical assessment cannot grant acceptance")
    for identifier, row in assessed.items():
        state = row.get("review_status")
        if state not in DISPOSITIONS:
            raise ValueError(f"{identifier}: unrecognized review status {state!r}")
        if row.get("disposition") not in DISPOSITIONS[state]:
            raise ValueError(f"{identifier}: disposition {row.get('disposition')!r} is not "
                             f"permitted for review status {state}")

    def summarize(identifiers):
        records = [assessed[identifier] for identifier in identifiers]
        return {"ids": sorted(identifiers),
                "review_states": dict(sorted(Counter(r["review_status"] for r in records).items())),
                "recorded_dispositions": dict(sorted(Counter(r["disposition"] for r in records
                    if r["review_status"] == "RECORDED").items())),
                "pending_ids": sorted(r["requirement_id"] for r in records
                                      if r["review_status"] != "RECORDED")}

    rows = []
    for identifier, need in sorted(need_index.items()):
        parents = linked[identifier]
        scoped = [child for parent in parents for child in children[parent]]
        rows.append({"need_id": identifier, "need": need["Need"],
                     "linkage": "LINKED" if parents else "UNLINKED",
                     "requirements": summarize(parents), "clauses": summarize(scoped),
                     "stakeholder_validation": "NOT RUN"})
    return {"schema": "zarc.stakeholder-need-assessment/1", "source_commit": revision,
            "requirements_manifest_sha256": manifest, "rows": rows,
            "unlinked_need_ids": [r["need_id"] for r in rows if r["linkage"] == "UNLINKED"],
            "validation": "NOT RUN", "acceptance": "NOT RUN",
            "limitations": ["Shared requirements may appear under several needs; do not sum across needs.",
                            "Clause links are inherited from parents, not independently allocated.",
                            "Technical review does not establish stakeholder validation or acceptance.",
                            "Report identity checks do not authenticate the supplied assessment artifact."]}


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def main():
    from .generate_implementation_register import make
    from .record_unit_execution import checkout_identity

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assessment", required=True, type=Path)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    revision = checkout_identity(root)
    register = make(root)
    baseline = root / "docs/requirements/5.0.0"
    result = assess_needs(read_csv(baseline / "needs.csv"),
                          read_csv(baseline / "requirements.csv"),
                          read_csv(baseline / "clauses.csv"),
                          json.loads(args.assessment.read_text(encoding="utf-8")),
                          revision, register["requirements_manifest_sha256"])
    if register["source_commit"] != revision or checkout_identity(root) != revision:
        raise ValueError("checkout changed during need assessment")
    print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
