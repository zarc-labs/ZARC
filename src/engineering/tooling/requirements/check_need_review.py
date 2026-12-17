"""Validate candidate need reviews without granting stakeholder acceptance."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path
import sys

from engineering.local_exchange.serialization import git_blob_sha1_file

STATUSES = {"ADDRESSED_IN_REQUIREMENTS", "PARTIAL", "GAP"}
FIELDS = {"need_id", "need", "linked_requirement_ids", "status", "rationale", "remaining_evidence"}


def reconcile(validation, review, source_blobs):
    if not isinstance(review, dict) or set(review) != {"schema_version", "source_blobs", "reviews"}:
        raise ValueError("invalid review envelope")
    if type(review["schema_version"]) is not int or review["schema_version"] != 1:
        raise ValueError("unsupported review schema")
    if review["source_blobs"] != source_blobs:
        raise ValueError("stale controlled source blobs")
    if not isinstance(review["reviews"], list):
        raise ValueError("reviews must be a list")
    expected = {row["need_id"]: row for row in validation}
    if len(expected) != len(validation):
        raise ValueError("duplicate validation need")
    reviewed = {}
    for row in review["reviews"]:
        if not isinstance(row, dict) or set(row) != FIELDS:
            raise ValueError("invalid review fields")
        nid = row["need_id"]
        if not isinstance(nid, str) or nid not in expected or nid in reviewed:
            raise ValueError("unknown or duplicate reviewed need")
        source = expected[nid]
        links = source["linked_requirement_ids"].split(";") if source["linked_requirement_ids"] else []
        if row["need"] != source["need"] or row["linked_requirement_ids"] != links:
            raise ValueError(f"{nid}: stale controlled need or links")
        if not isinstance(row["status"], str) or row["status"] not in STATUSES:
            raise ValueError(f"{nid}: invalid candidate status")
        if not links and row["status"] != "GAP":
            raise ValueError(f"{nid}: unlinked need cannot be addressed")
        for field in ("rationale", "remaining_evidence"):
            if not isinstance(row[field], str) or not row[field].strip():
                raise ValueError(f"{nid}: missing {field}")
        reviewed[nid] = row
    return {
        "source_blobs": source_blobs,
        "needs": len(expected),
        "reviewed": len(reviewed),
        "unassessed_need_ids": [nid for nid in expected if nid not in reviewed],
        "reviews": [reviewed[nid] for nid in expected if nid in reviewed],
        "stakeholder_confirmation": "NOT RECORDED",
        "validation": "NOT RUN",
    }


def git_blob(path):
    """Controlled-file identity through the single canonical blob helper (MD-D2A-18)."""
    return git_blob_sha1_file(path)


def exit_status(report, require_complete):
    """Withhold success while a controlled need has no candidate review."""
    return 1 if require_complete and report["unassessed_need_ids"] else 0


def main():
    from engineering.tooling.requirements.generate_validation_plan import REQ, ROOT, build

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review", type=Path)
    parser.add_argument("--require-complete", action="store_true",
                        help="fail when any controlled need has no candidate review")
    args = parser.parse_args()
    paths = ("needs.csv", "requirements.csv")
    pins = {name: git_blob(ROOT / REQ / name) for name in paths}
    validation, _ = build(ROOT)
    if pins != {name: git_blob(ROOT / REQ / name) for name in paths}:
        raise ValueError("controlled inputs changed during review")
    report = reconcile(validation, json.loads(args.review.read_text(encoding="utf-8")), pins)
    print(json.dumps(report, indent=2))
    if report["unassessed_need_ids"] and args.require_complete:
        print(f"INCOMPLETE: {len(report['unassessed_need_ids'])} controlled needs have no "
              "candidate review", file=sys.stderr)
    return exit_status(report, args.require_complete)


if __name__ == "__main__":
    raise SystemExit(main())
