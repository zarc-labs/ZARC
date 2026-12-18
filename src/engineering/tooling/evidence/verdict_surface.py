"""Publish the recorded development verdict so a green run cannot hide a FAIL.

`pipeline record-unit-execution` runs with `continue-on-error: true` and the
reporting step reports a sound-but-failing record (exit 1) without failing the
job: "some selectors did not pass" is a recorded result, not a broken run. That
policy is deliberate and stays. Its consequence is that the workflow conclusion
and the recorded verdict are different facts, so the verdict has to reach the
reader by a route that does not depend on the conclusion.

This tool is that route. It reads one execution record and emits:

* a machine-readable verdict document (`--output`), retained with the record,
* a step-summary block (`--summary`) naming the surfaced verdict,
* workflow annotations (`--annotations`) that mark a FAIL at job level.

The surfaced verdict is the worse of the declared and the recomputed one, so no
caller, flag or edited record can turn a recorded FAIL into a reported PASS.
A refused record (missing, malformed, foreign, or self-contradicting) exits 2:
nothing was measured. A sound record always exits 0, whatever it says, because
this step must not become the blocking half of a deliberately non-blocking
recorder.

Run:  python -m engineering.tooling.evidence.verdict_surface \
        --record build/execution/unit-execution.json \
        --output build/execution/development-verdict.json
"""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from engineering.tooling.evidence.execution_evidence import (
    FAILED_OUTCOMES,
    blocked,
    read_record,
    recomputed_verdict,
)

SURFACE_SCHEMA = "zarc.development-verdict/1"
WORSE_FIRST = ("FAIL", "PASS")


def _worse(a, b):
    """The less flattering of two verdicts; unknown values never improve a record."""
    if a not in WORSE_FIRST or b not in WORSE_FIRST:
        return "FAIL"
    return WORSE_FIRST[min(WORSE_FIRST.index(a), WORSE_FIRST.index(b))]


def surface(record, rows, revision):
    """Derive the verdict document for one sound record, bound to one revision.

    Nothing here reads a caller-supplied verdict: it comes from the recorded
    outcomes and states, and from the declared field, whichever is worse.
    """
    recomputed = recomputed_verdict(record, record["trace"]["summary"])
    declared = record.get("development_verdict")
    surfaced = _worse(declared, recomputed)
    failures = blocked(rows, record["test_outcomes"])
    failing_outcomes = sorted(case for case, outcome in record["test_outcomes"].items()
                              if outcome in FAILED_OUTCOMES)
    return {
        "schema": SURFACE_SCHEMA,
        "source_commit": revision,
        "requirements_manifest_sha256": record.get("requirements_manifest_sha256"),
        "declared_verdict": declared,
        "recomputed_verdict": recomputed,
        "surfaced_verdict": surfaced,
        "workflow_conclusion_may_be_green": True,
        "selectors_not_passing": len(failures),
        "selectors_with_failing_outcome": failing_outcomes,
        "acceptance": record.get("acceptance"),
    }


def annotations(surface_document):
    """Job-level annotations. A surfaced FAIL is an error, never a notice."""
    commit = surface_document["source_commit"]
    verdict = surface_document["surfaced_verdict"]
    if verdict != "FAIL":
        return [f"::notice::development_verdict=PASS at {commit}; "
                f"acceptance {surface_document['acceptance']}"]
    return [
        f"::error::development_verdict=FAIL at {commit}: the run may be green and this "
        f"record is still a FAIL ({surface_document['selectors_not_passing']} linked "
        f"selector(s) did not pass; {len(surface_document['selectors_with_failing_outcome'])} "
        f"recorded failing outcome(s))",
        f"::error::declared_verdict={surface_document['declared_verdict']} "
        f"recomputed_verdict={surface_document['recomputed_verdict']} at {commit}",
    ]


def summary_block(surface_document):
    """Markdown for $GITHUB_STEP_SUMMARY: the verdict, stated plainly."""
    verdict = surface_document["surfaced_verdict"]
    return "\n".join([
        "## Recorded development verdict",
        "",
        f"- Surfaced development verdict: **{verdict}**",
        f"- Declared in the record: `{surface_document['declared_verdict']}`",
        f"- Recomputed from the recorded outcomes: `{surface_document['recomputed_verdict']}`",
        f"- Bound to revision: `{surface_document['source_commit']}`",
        f"- Linked selectors that did not pass: {surface_document['selectors_not_passing']}",
        f"- Recorded failing outcomes: {len(surface_document['selectors_with_failing_outcome'])}",
        f"- Acceptance: {surface_document['acceptance']}",
        "",
        "The job conclusion is not this verdict: the recorder stays non-blocking by",
        "policy, so a green run can coexist with a recorded FAIL. This block and the",
        "machine-readable `development-verdict.json` are the surfaced fact.",
        "",
    ])


def render_json(surface_document):
    return json.dumps(surface_document, indent=2, sort_keys=True) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path, required=True)
    parser.add_argument("--commit", default=None, help="revision the record must be bound to")
    parser.add_argument("--output", type=Path, default=None,
                        help="write the machine-readable verdict document here")
    parser.add_argument("--summary", type=Path, default=None,
                        help="append the verdict block to this Markdown file")
    parser.add_argument("--annotations", action="store_true",
                        help="print workflow annotations for the surfaced verdict")
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[4]
    try:
        if not (root / args.record).is_file():
            raise ValueError(f"no execution record at {args.record}; the recorder did not finish")
        record, rows = read_record(root / args.record)
        revision = args.commit or subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        if record["source_commit"] != revision:
            raise ValueError(f"record is bound to {record['source_commit']}, not {revision}")
        document = surface(record, rows, revision)
    except ValueError as error:
        # A refused record is not a measurement; the reporting step owns that failure.
        print(f"refused: {error}", file=sys.stderr)
        return 2
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(render_json(document), encoding="utf-8")
    if args.summary:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        with args.summary.open("a", encoding="utf-8") as handle:
            handle.write(summary_block(document))
    if args.annotations:
        for line in annotations(document):
            print(line)
    print(render_json(document), end="")
    # A sound record is reported, whatever it says: the surfacing step is a
    # messenger, and the messenger must not become the blocker.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
