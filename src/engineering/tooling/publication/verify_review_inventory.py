"""Validate exact-revision repository review inventory; never grant semantic approval."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path
import subprocess

from engineering.tooling.publication.check_terminology import ROOT, SUMMARY_KEYS, scan, strict_object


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


def compare_scan(report, expected):
    """Compare every field, including the complete extracted file and finding inventory."""
    errors = summary_shape_errors(report)
    for key in SUMMARY_KEYS:
        if key in report and (key not in expected or report[key] != expected[key]):
            errors.append(f"{key}: inventory differs from fresh scan")
    return errors


def validate(root, report):
    if not isinstance(report, dict):
        return ["inventory must be a JSON object"]
    errors = summary_shape_errors(report)
    if errors:
        return errors
    errors.extend(checkout_identity_errors(root, report["commit"]))
    if errors:
        return errors
    try:
        expected = scan(root, report["commit"])
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        return [f"cannot reproduce inventory: {error}"]
    errors.extend(compare_scan(report, expected))
    if expected["errors"]:
        errors.append("incomplete extraction")
    errors.extend(checkout_identity_errors(root, report["commit"]))
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"), object_pairs_hook=strict_object)
    errors = validate(ROOT, report)
    for error in dict.fromkeys(errors):
        print(error)
    if errors:
        return 1
    print("PASS: exact committed inventory reproduced; semantic and independent review remain unresolved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
