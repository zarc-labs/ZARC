"""Reconcile explicit contextual review decisions without granting approval."""
# SPDX-License-Identifier: MIT
import argparse
from collections import Counter
from datetime import date
import hashlib
import json
from pathlib import Path


IDENTITY = ("path", "line", "term", "file_sha256", "text_sha256")
STATES = {"RETAIN", "REVISE", "UNRESOLVED"}


def identity(row):
    return tuple(row[key] for key in IDENTITY)


def reconcile(scan, decisions):
    if (scan.get("schema") != 1 or scan.get("errors") != []
            or scan.get("semantic_review_complete") is not False):
        raise ValueError("invalid or incomplete scan")
    if decisions.get("schema") != 1 or decisions.get("commit") != scan["commit"]:
        raise ValueError("review revision mismatch")
    files = {row["path"]: row["sha256"] for row in scan["files"]}
    if len(files) != len(scan["files"]):
        raise ValueError("duplicate file inventory")
    findings = {}
    for row in scan["findings"]:
        if row["action"] != "context-review":
            continue
        key = identity(row)
        if (key in findings or files.get(row["path"]) != row["file_sha256"]
                or hashlib.sha256(row["text"].encode()).hexdigest() != row["text_sha256"]
                or row.get("disposition") != "UNRESOLVED"):
            raise ValueError("invalid contextual finding")
        findings[key] = row
    if scan["counts"]["context-review"] != len(findings):
        raise ValueError("contextual inventory count mismatch")
    recorded = {}
    for row in decisions["records"]:
        key = identity(row)
        if key not in findings or key in recorded:
            raise ValueError("stale, unknown or duplicate review decision")
        if set(row) != set(IDENTITY) | {"disposition", "rationale", "reviewer", "review_date", "method"}:
            raise ValueError("unexpected review decision fields")
        if row["disposition"] not in STATES:
            raise ValueError("invalid disposition")
        if any(not isinstance(row[k], str) or not row[k].strip()
               for k in ("rationale", "reviewer", "method", "review_date")):
            raise ValueError("missing reviewer, method, rationale or date")
        if date.fromisoformat(row["review_date"]).isoformat() != row["review_date"]:
            raise ValueError("review date must use YYYY-MM-DD")
        recorded[key] = row
    result = []
    for key, row in sorted(findings.items()):
        decision = recorded.get(key)
        result.append({**dict(zip(IDENTITY, key)), "text": row["text"],
                       "disposition": decision["disposition"] if decision else "UNREVIEWED",
                       "decision": decision})
    counts = dict(sorted(Counter(row["disposition"] for row in result).items()))
    return {"schema": 1, "commit": scan["commit"], "rows": result, "counts": counts,
            "open_count": sum(row["disposition"] != "RETAIN" for row in result),
            "noncontextual_findings": sum(row["action"] != "context-review" for row in scan["findings"]),
            "independent_approval": "NOT RECORDED", "acceptance": "NOT RUN",
            "limitations": ["Decision identities do not authenticate reviewers.",
                            "Retained findings do not establish whole-file or visual review.",
                            "Revisions require a new scan and review of changed inputs."]}


def main():
    from engineering.tooling.publication.check_terminology import ROOT, scan
    from engineering.tooling.publication.verify_review_inventory import checkout_identity_errors

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("decisions", type=Path)
    args = parser.parse_args()
    decisions = json.loads(args.decisions.read_text(encoding="utf-8"))
    if checkout_identity_errors(ROOT, decisions["commit"]):
        raise ValueError("checkout is not the reviewed revision")
    result = reconcile(scan(ROOT), decisions)
    if checkout_identity_errors(ROOT, decisions["commit"]):
        raise ValueError("checkout changed during review")
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return int(bool(result["open_count"] or result["noncontextual_findings"]))


if __name__ == "__main__":
    raise SystemExit(main())
