#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Gate the cross-repository exact-blob duplication surface against the reviewed baseline.

Reads a zarc.duplication-review/1 report produced by
engineering.tooling.verification.duplication_review and the accounted baseline
docs/governance/prog-e/duplication-cross-repo-baseline.json. The gate fails when
a scan produces a cross-repository exact group whose ZARC-side path is not
listed in the baseline; resolving (removing) baseline entries never fails.
Function-level duplication candidates remain under semantic review and are not
gated by this baseline.

Exit codes: 0 = within baseline; 1 = new unaccounted cross-repository exact
groups; 2 = usage, parse, or schema error.
"""
import argparse
import json
from pathlib import Path

BASELINE_SCHEMA = "zarc.duplication-cross-repo-baseline/1"
REPORT_SCHEMA = "zarc.duplication-review/1"
ZARC_PREFIX = "ZARC/"


class GateError(Exception):
    """Unreadable or structurally invalid report/baseline input."""


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise GateError(f"cannot read JSON {path}: {exc}") from exc


def zarc_side_paths(group):
    """Paths in an exact group that belong to the ZARC checkout."""
    return sorted(path[len(ZARC_PREFIX):] for path in group
                  if path.startswith(ZARC_PREFIX))


def new_cross_repo_groups(report, baseline):
    """Sorted ZARC-side paths in cross-repo exact groups missing from the baseline."""
    if not isinstance(report, dict) or report.get("schema") != REPORT_SCHEMA:
        raise GateError(f"report schema must be {REPORT_SCHEMA}")
    if not isinstance(report.get("parse_errors"), list):
        raise GateError("report parse_errors must be a list")
    if report["parse_errors"]:
        raise GateError("duplication report carries parse errors: "
                        + ", ".join(str(row.get("path")) for row in report["parse_errors"]))
    groups = report.get("cross_repository_exact_groups")
    if not isinstance(groups, list) or not all(isinstance(g, list) for g in groups):
        raise GateError("report cross_repository_exact_groups must be a list of groups")
    if not isinstance(baseline, dict) or baseline.get("schema") != BASELINE_SCHEMA:
        raise GateError(f"baseline schema must be {BASELINE_SCHEMA}")
    accounted = baseline.get("zarc_paths")
    if not isinstance(accounted, list) or not all(isinstance(p, str) for p in accounted):
        raise GateError("baseline zarc_paths must be a list of strings")
    known = set(accounted)
    offenders = {path for group in groups for path in zarc_side_paths(group)
                 if path not in known}
    return sorted(offenders)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True,
                        help="JSON report from duplication_review")
    parser.add_argument("--baseline", type=Path, required=True,
                        help="docs/governance/prog-e/duplication-cross-repo-baseline.json")
    args = parser.parse_args(argv)
    try:
        offenders = new_cross_repo_groups(load_json(args.report), load_json(args.baseline))
    except GateError as exc:
        print(f"::error::duplication baseline gate input invalid: {exc}")
        return 2
    if offenders:
        print("::error::new cross-repository exact duplication outside the reviewed "
              "baseline (resolve, de-duplicate, or review and record in "
              "docs/governance/prog-e/duplication-cross-repo-baseline.json):")
        for path in offenders:
            print(f"  {path}")
        return 1
    print("cross-repo duplication baseline gate: within reviewed baseline")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
