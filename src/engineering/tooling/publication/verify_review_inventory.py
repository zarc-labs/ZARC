"""Validate exact-revision repository review inventory; never grant semantic approval."""
# SPDX-License-Identifier: MIT
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from engineering.tooling.publication.check_terminology import ROOT, scan, tracked_paths


def checkout_identity_errors(root, expected_commit):
    """Reject tracked changes before claiming a review of a Git revision."""
    errors = []
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    if expected_commit != commit:
        errors.append("inventory is not for the current commit")
    status = subprocess.check_output(
        ["git", "status", "--porcelain=v1", "--untracked-files=no", "--ignore-submodules=none"],
        cwd=root, text=True,
    )
    if status:
        errors.append("tracked working tree or index differs from HEAD")
    return errors


def validate(root, report):
    errors = checkout_identity_errors(root, report["commit"])
    paths = tracked_paths(root)
    records = {row["path"]: row for row in report["files"]}
    if len(records) != len(report["files"]) or set(records) != set(paths):
        errors.append("incomplete or duplicate file inventory")
    for path in paths:
        if path not in records:
            continue
        row = records[path]
        if hashlib.sha256((root / path).read_bytes()).hexdigest() != row["sha256"]:
            errors.append(f"{path}: inventory digest mismatch")
    expected_dirs = sorted({str(parent).replace("\\", "/") for rel in paths
                            for parent in Path(rel).parents if str(parent) != "."})
    dirs = {row["path"]: row for row in report["directory_records"]}
    if len(dirs) != len(report["directory_records"]) or set(dirs) != set(expected_dirs):
        errors.append("incomplete or duplicate directory inventory")
    for path, row in dirs.items():
        members = [(name, records[name]["sha256"]) for name in paths
                   if name.startswith(path + "/") and name in records]
        digest = hashlib.sha256(json.dumps(members, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()
        if row["sha256"] != digest or row["member_count"] != len(members):
            errors.append(f"{path}: directory inventory digest mismatch")
    for finding in report["findings"]:
        if finding["action"] != "context-review":
            continue
        path = finding["path"]
        if path not in records or finding.get("file_sha256") != records[path]["sha256"]:
            errors.append(f"{path}: contextual finding is not bound to the file digest")
        if hashlib.sha256(finding["text"].encode("utf-8")).hexdigest() != finding["text_sha256"]:
            errors.append(f"{path}: contextual line digest mismatch")
        if finding.get("disposition") != "UNRESOLVED":
            errors.append(f"{path}: generated inventory cannot assert a review decision")
    if report.get("semantic_review_complete") is not False:
        errors.append("generated inventory cannot assert semantic completion")
    if report["errors"]:
        errors.append("incomplete extraction")
    return errors


def compare_scan(report, expected):
    """Check completeness against a fresh automated scan of the same tree."""
    keys = (
        "schema", "commit", "tracked_files", "tracked_directories",
        "directory_records", "scanned_files", "scanned_lines", "files",
        "findings", "counts", "errors", "context_counts",
        "semantic_review_complete", "limitations",
    )
    return [f"{key}: inventory differs from fresh scan" for key in keys
            if key not in report or report[key] != expected[key]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    errors = validate(ROOT, report)
    errors.extend(compare_scan(report, scan(ROOT)))
    errors.extend(checkout_identity_errors(ROOT, report["commit"]))
    for error in errors:
        print(error)
    if errors:
        return 1
    print("PASS: exact revision, file and directory digests, complete scan and contextual finding identity; review remains unresolved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
