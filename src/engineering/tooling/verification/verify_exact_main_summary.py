"""Validate an exact-main aggregate verification summary; never authorize a product release.

`docs/verification/dependency-exact-main-closure.md` tells a human to "confirm commit, verdict
PASS, terminal true, and every expected workflow row PASS" for the selected main SHA. Until this
module, that confirmation had no executable form: the summary is JSON a person can paste, edit or
regenerate against a different revision, and the file was dropped by the nine-parent octopus merge
9bad39406 (2026-12-16) and never re-homed, so the closure procedure's step 2 was prose.

WHAT THIS CHECKS, and why each item exists:

* the summary's `commit` equals the SHA it was assembled for, so a green record cannot be
  re-attached to a later revision;
* `verdict` PASS, `terminal` true, `acceptance` "NOT RUN", and no `api_error` -- an incomplete or
  API-degraded aggregate is refused rather than rounded up;
* exactly one row per name in `aggregate_verification.EXPECTED`, with no extras and no duplicates,
  so a summary cannot read complete while an admitted gate was silently dropped from it;
* every row `state` PASS with `conclusion` "success", a positive integer `run_id` and `attempt`, and
  a `workflow_file` that still matches the current `GATE_WORKFLOWS` mapping -- which is what refuses
  a summary assembled against another revision's gate wiring;
* a PASS verdict is internally consistent with its rows, because the producer derives one from the
  other and a hand-edit that breaks that relation is exactly the forgery this gate is for.

WHAT THIS DOES NOT DO. It makes no release, acceptance, qualification or legal claim; it reads
committed JSON and refuses. Product acceptance is NOT RUN and stays NOT RUN here. It does not fetch
from GitHub, so it cannot tell you whether a run id is real -- it attests only that a summary is
self-consistent, complete against today's admitted inventory, and bound to the SHA named.
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from engineering.tooling.verification.aggregate_verification import EXPECTED, GATE_WORKFLOWS

_SHA = re.compile(r"[0-9a-f]{40}")
# The producer's own row vocabulary (aggregate_verification): a row may carry only these states,
# and only PASS is success. `STALE` and `SKIPPED` are deliberately absent: they are not produced, and
# admitting either would let a future producer quietly redefine success.
_STATES = {"PASS", "FAIL", "RUNNING", "MISSING", "INCOMPLETE"}


def _positive_int(value):
    # `type(...) is int` rather than isinstance: bool is an int subclass, and `attempt: True` must
    # not read as attempt 1.
    return type(value) is int and value > 0


def validate(data, commit):
    """Raise ValueError on the first reason this summary may not be treated as exact-main evidence."""
    if not isinstance(commit, str) or not _SHA.fullmatch(commit):
        raise ValueError("the selected commit must be a full 40-hex SHA, not an abbreviation")
    if not isinstance(data, dict):
        raise ValueError("the summary is not a JSON object")
    if data.get("commit") != commit:
        raise ValueError(f"exact commit mismatch: summary says {data.get('commit')!r}, "
                         f"the selected revision is {commit}")
    if data.get("verdict") != "PASS" or data.get("terminal") is not True:
        raise ValueError("exact-main verification is incomplete: "
                         f"verdict={data.get('verdict')!r} terminal={data.get('terminal')!r}")
    if data.get("acceptance") != "NOT RUN":
        raise ValueError(f"the summary states acceptance as {data.get('acceptance')!r}; this gate "
                         "admits development verification only and requires NOT RUN")
    if data.get("api_error"):
        raise ValueError(f"the summary records an API failure: {data['api_error']}")
    rows = data.get("workflows")
    if not isinstance(rows, list):
        raise ValueError("the summary has no workflow list")
    if len(rows) != len(EXPECTED):
        raise ValueError(f"incomplete workflow inventory: {len(rows)} rows against "
                         f"{len(EXPECTED)} admitted gates")
    names = [row.get("name") if isinstance(row, dict) else None for row in rows]
    if set(names) != set(EXPECTED):
        missing = sorted(set(EXPECTED) - set(names))
        extra = sorted(set(names) - set(EXPECTED))
        raise ValueError(f"unexpected workflow inventory: missing={missing} unexpected={extra}")
    if len(set(names)) != len(names):
        raise ValueError("a gate appears in more than one row")
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError(f"a workflow entry is not an object: {row!r}")
        if row.get("state") not in _STATES:
            raise ValueError(f"{row.get('name')}: unrecognised state {row.get('state')!r}")
        if (row.get("state") != "PASS" or row.get("conclusion") != "success"
                or not _positive_int(row.get("run_id")) or not _positive_int(row.get("attempt"))):
            raise ValueError(f"{row.get('name')}: invalid workflow success evidence "
                             f"(state={row.get('state')!r} conclusion={row.get('conclusion')!r} "
                             f"run_id={row.get('run_id')!r} attempt={row.get('attempt')!r})")
        expected_file = GATE_WORKFLOWS.get(row["name"])
        if expected_file is None:
            raise ValueError(f"{row['name']}: no gate in the current inventory carries this name")
        if row.get("workflow_file") != expected_file:
            raise ValueError(f"{row['name']}: workflow_file={row.get('workflow_file')!r} does not "
                             f"match the current mapping {expected_file!r}; the summary was "
                             "assembled against a different revision's gate wiring")
    if len({row["run_id"] for row in rows}) != len(rows):
        raise ValueError("duplicate workflow run ID")
    return len(rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("summary", type=Path, help="the aggregate verification summary JSON")
    parser.add_argument("--commit", required=True, help="the exact main SHA the summary claims")
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.summary.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"exact-main summary unreadable: {error}", file=sys.stderr)
        return 1
    try:
        rows = validate(data, args.commit)
    except ValueError as error:
        print(f"exact-main verification evidence refused: {error}", file=sys.stderr)
        return 1
    print(f"Exact-main development verification evidence present: "
          f"{hashlib.sha256(args.summary.read_bytes()).hexdigest()}")
    print(f"Rows admitted against the current inventory: {rows}")
    print("Product acceptance NOT RUN")
    return 0


if __name__ == "__main__":
    sys.exit(main())
