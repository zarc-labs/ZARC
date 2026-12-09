"""Validate exact-revision repository review inventory; never grant semantic approval."""
# SPDX-License-Identifier: MIT
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from engineering.tooling.publication.check_terminology import (EXTRACTION_ERRORS, ROOT, SUMMARY_KEYS, Revision, extract,
                                     scan, strict_object, tracked_paths)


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


def summary_shape_errors(report):
    """Every summary field must be present and known.

    Omitting a field from the comparison let a wrong total pass; requiring an exact
    key set means a new summary field cannot be added without being compared.
    """
    errors = []
    missing = sorted(set(SUMMARY_KEYS) - set(report))
    if missing:
        errors.append("inventory omits summary fields: " + ", ".join(missing))
    unexpected = sorted(set(report) - set(SUMMARY_KEYS))
    if unexpected:
        errors.append("inventory has fields outside the comparison: " + ", ".join(unexpected))
    if report.get("schema") != 1:
        errors.append("unknown inventory schema")
    return errors


def validate(root, report):
    """Re-derive file digests, extracted line counts and directory digests from the commit.

    Coverage of the extracted lines is established here, from the scanned revision,
    rather than relying on a separate fresh scan to notice a short inventory.
    """
    errors = summary_shape_errors(report)
    errors.extend(checkout_identity_errors(root, report.get("commit")))
    # Without these fields there is nothing to re-derive; report the omission rather
    # than raising while iterating over an inventory that cannot describe a revision.
    required = {"files", "directory_records", "findings", "errors", "commit"}
    if not required <= set(report):
        return errors
    try:
        paths = tracked_paths(root, report["commit"])
    except (OSError, subprocess.CalledProcessError, ValueError):
        return errors + ["the recorded revision cannot be resolved in this repository"]
    records = {row["path"]: row for row in report["files"]}
    if len(records) != len(report["files"]) or set(records) != set(paths):
        errors.append("incomplete or duplicate file inventory")
    failed = set()
    with Revision(root, report["commit"]) as source:
        for path in paths:
            blob, data = source.read(path)
            row = records.get(path)
            if row is None:
                failed.add(path)
                continue
            if hashlib.sha256(data).hexdigest() != row["sha256"]:
                errors.append(f"{path}: inventory digest mismatch")
            if row.get("blob") != blob:
                errors.append(f"{path}: inventory blob identity mismatch")
            try:
                kind, lines, limits = extract(path, data)
            except EXTRACTION_ERRORS:
                errors.append(f"{path}: inventory claims extracted lines for a file that cannot be extracted")
                continue
            if row["content_kind"] != kind or row["lines_scanned"] != len(lines):
                errors.append(f"{path}: extracted line coverage differs from the recorded count")
            if row.get("extraction_limitations") != list(limits):
                errors.append(f"{path}: extraction limitations differ from the recorded limitation")
    if {row["path"] for row in report["errors"]} != failed or len(report["errors"]) != len(failed):
        errors.append("extraction error inventory differs from the scanned revision")
    if report["scanned_files"] != len(records) or report["scanned_lines"] != sum(
            row["lines_scanned"] for row in report["files"]):
        errors.append("scanned file or line totals do not match the inventory")
    if report.get("coverage", {}).get("complete") is not (not failed):
        errors.append("coverage summary does not match the extraction errors")
    expected_dirs = sorted({str(parent).replace("\\", "/") for rel in paths
                            for parent in Path(rel).parents if str(parent) != "."})
    dirs = {row["path"]: row for row in report["directory_records"]}
    if len(dirs) != len(report["directory_records"]) or set(dirs) != set(expected_dirs):
        errors.append("incomplete or duplicate directory inventory")
    for path, row in dirs.items():
        descendants = [name for name in paths if name.startswith(path + "/")]
        members = [(name, records[name]["sha256"]) for name in descendants if name in records]
        digest = hashlib.sha256(json.dumps(members, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()
        if row["sha256"] != digest or row["member_count"] != len(members):
            errors.append(f"{path}: directory inventory digest mismatch")
        if row.get("unrecorded_members") != sorted(set(descendants) - {name for name, _ in members}):
            errors.append(f"{path}: directory member coverage differs from the inventory")
    if report["directories_with_unrecorded_members"] != sum(1 for row in report["directory_records"]
                                                            if row["unrecorded_members"]):
        errors.append("directory coverage summary does not match the directory records")
    unresolved = 0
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
        unresolved += 1
    if report["unresolved_findings"] != unresolved:
        errors.append("unresolved finding total does not match the findings")
    if report.get("semantic_review_complete") is not False:
        errors.append("generated inventory cannot assert semantic completion")
    if report["review_status"] != "INCOMPLETE" and (unresolved or failed):
        errors.append("review status claims completion while candidates or errors remain")
    return errors


def compare_scan(report, expected):
    """Compare every summary field against a fresh automated scan of the same tree."""
    errors = summary_shape_errors(report)
    for key in SUMMARY_KEYS:
        if key in report and (key not in expected or report[key] != expected[key]):
            errors.append(f"{key}: inventory differs from fresh scan")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"), object_pairs_hook=strict_object)
    errors = validate(ROOT, report)
    errors.extend(compare_scan(report, scan(ROOT, report.get("commit"))))
    errors.extend(checkout_identity_errors(ROOT, report.get("commit")))
    for error in dict.fromkeys(errors):
        print(error)
    if errors:
        return 1
    print("PASS: exact revision, file and directory digests, extracted line coverage and "
          "contextual finding identity; review remains unresolved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
