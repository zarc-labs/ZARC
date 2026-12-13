"""Exact-tree licensing review inputs; observations never establish ownership."""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re

from .source_quality import git, identity, inventory, load_json

VENDOR_PREFIXES = ("website/vendor/",)
CONTROLLED_PREFIXES = ("docs/requirements/5.0.0/", "docs/architecture/5.0.0/")
DISPOSITIONS = {"FIRST_PARTY_AUTHORIZED", "THIRD_PARTY_RETAIN", "EXCLUDE"}


def observations(path, raw):
    """Classify review queues, not rights. Inspect a bounded text header."""
    try:
        text = raw[:65536].decode("utf-8", errors="replace")
        if b"\x00" in raw or "\ufffd" in text:
            text = ""
    except UnicodeError:
        text = ""
    header = "\n".join(text.splitlines()[:80])
    identifiers = sorted(set(re.findall(
        r"SPDX-License-Identifier:\s*([^\r\n]+)", header)))
    copyright_lines = sorted(set(line.strip()[:300] for line in header.splitlines()
                                 if re.search(r"copyright|SPDX-FileCopyrightText", line, re.I)))
    if path.startswith(VENDOR_PREFIXES):
        queue = "THIRD_PARTY_REVIEW"
    elif path.startswith(CONTROLLED_PREFIXES):
        queue = "CONTROLLED_ARTIFACT_REVIEW"
    elif path == "LICENSE" or path.startswith("LICENSES/"):
        queue = "LICENSE_TEXT_REVIEW"
    elif not text:
        queue = "BINARY_OR_EMPTY_REVIEW"
    elif identifiers:
        queue = "DECLARED_LICENSE_REVIEW"
    else:
        queue = "UNDECLARED_OR_AGGREGATE_REVIEW"
    return {"queue": queue, "spdx_header": identifiers,
            "copyright_header": copyright_lines}


def build(root, review=None):
    revision, files = inventory(root)
    if review is None:
        review = {"source_commit": revision, "files": []}
    if not isinstance(review, dict) or set(review) != {"source_commit", "files"}:
        raise ValueError("invalid review envelope")
    if review["source_commit"] != revision:
        raise ValueError("review source commit does not match exact tree")
    if not isinstance(review["files"], list):
        raise ValueError("review files must be an array")
    rows = []
    known = {row["path"]: row["blob"] for row in files}
    supplied = {}
    for entry in review["files"]:
        if (not isinstance(entry, dict)
                or set(entry) != {"path", "blob", "disposition", "reviewer", "basis"}
                or not isinstance(entry["path"], str)
                or not isinstance(entry["blob"], str)):
            raise ValueError("invalid review record fields")
        path = entry["path"]
        if path not in known or path in supplied or known[path] != entry["blob"]:
            raise ValueError(f"duplicate, unknown or stale review identity: {path}")
        if (not isinstance(entry.get("disposition"), str)
                or entry["disposition"] not in DISPOSITIONS
                or not isinstance(entry.get("reviewer"), str)
                or not entry["reviewer"].strip()
                or not isinstance(entry.get("basis"), str)
                or not entry["basis"].strip()):
            raise ValueError(f"invalid review record: {path}")
        if (path.startswith(VENDOR_PREFIXES)
                and entry["disposition"] == "FIRST_PARTY_AUTHORIZED"):
            raise ValueError(f"vendor material cannot be classified first-party: {path}")
        supplied[path] = entry
    for row in files:
        path, blob = row["path"], row["blob"]
        raw = git(root, "cat-file", "blob", blob)
        rows.append({"path": path, "blob": blob, "bytes": len(raw),
                     **observations(path, raw),
                     "review": supplied.get(path),
                     "status": "REVIEW_RECORD_PRESENT" if path in supplied else "NOT_REVIEWED"})
    if identity(root) != revision:
        raise ValueError("checkout changed during licensing inventory")
    return {"schema": "zarc.licensing-review-inventory/1",
            "source_commit": revision, "file_count": len(rows),
            "queues": dict(sorted(Counter(row["queue"] for row in rows).items())),
            "review_records_present": len(supplied),
            "unreviewed": len(rows) - len(supplied),
            "authority": "Observations and supplied review records only; no authentication, legal clearance, relicensing or release approval.",
            "files": rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--review", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--require-complete", action="store_true",
                        help="fail if any file lacks an exact-blob review record")
    args = parser.parse_args(argv)
    review = load_json(args.review) if args.review else None
    report = build(args.root.resolve(), review)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
    print(f"{report['file_count']} files; {report['unreviewed']} without review records")
    return int(args.require_complete and report["unreviewed"] != 0)


if __name__ == "__main__":
    raise SystemExit(main())
