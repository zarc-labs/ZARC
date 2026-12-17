"""Report the per-obligation unit evidence one recorded execution holds.

`pipeline record-unit-execution` writes an execution record; nothing read it
back, so the register could only say that evidence was `NOT RUN`. This tool is
the reading half of that route: it validates the record's own arithmetic, binds
it to one revision and reports which obligations carry passing unit evidence,
which carry only partial evidence and which carry no selector at all.

The exit status separates a recorded result from a broken one: 0 when the
record is bound to the requested revision and its development verdict is `PASS`,
1 when the record is sound but some linked selector did not pass, and 2 when the
record is refused (wrong schema, edited arithmetic, a development verdict that
contradicts its recorded outcomes, a foreign revision, a claim of acceptance).
A caller may report a 1 and must not report a 2.

Acceptance, independent review, native execution and physical evidence are
outside a unit record and stay `NOT RUN`.

Run:  python -m engineering evidence execution-evidence --record build/execution/unit-execution.json
"""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

RECORD_SCHEMA = "zarc.unit-execution/1"
TRACE_SCHEMA = "zarc.requirement-unit-execution/1"
PASSING = "LINKED UNIT TESTS PASSED"
# Terminal outcomes and linked states that make a development verdict FAIL.
# These mirror engineering.pipeline.record_unit_execution.development_verdict;
# the derivation is kept local so reading evidence back adds no new
# tooling->pipeline import edge to the declared package-layering model.
FAILED_OUTCOMES = {"FAIL", "ERROR", "UNEXPECTED_SUCCESS", "INCOMPLETE"}
FAILED_LINK_STATES = ("MISSING EXECUTION", "LINKED UNIT TESTS NOT ALL PASSED")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def recomputed_verdict(record, summary):
    """Derive the development verdict from the recorded outcomes and linked states."""
    if FAILED_OUTCOMES.intersection(record["test_outcomes"].values()) or any(
            summary.get(state) for state in FAILED_LINK_STATES):
        return "FAIL"
    return "PASS"


def read_record(path):
    """Load a record whose identity fields and trace arithmetic agree with themselves."""
    record = json.loads(Path(path).read_text(encoding="utf-8"))
    require(record.get("schema") == RECORD_SCHEMA, "unsupported execution record: " + str(path))
    trace = record.get("trace")
    require(isinstance(trace, dict) and trace.get("schema") == TRACE_SCHEMA,
            "unsupported requirement trace")
    for key in ("source_commit", "requirements_manifest_sha256"):
        require(trace.get(key) == record.get(key), "trace identity mismatch: " + key)
    rows = trace.get("rows")
    require(isinstance(rows, list) and rows, "empty requirement trace")
    identities = [row.get("requirement_id") for row in rows]
    require(all(isinstance(identity, str) and identity.strip() for identity in identities),
            "invalid requirement identity")
    require(len(set(identities)) == len(identities), "duplicate requirement identity")
    # The summary is recomputed rather than trusted: an edited row must not leave a
    # flattering total behind.
    require(trace.get("summary") == dict(Counter(row.get("execution_state") for row in rows)),
            "recorded trace summary does not match its rows")
    # A unit record may never carry acceptance, so nothing here can be read as one.
    require(record.get("acceptance") == "NOT RUN" and trace.get("acceptance") == "NOT RUN",
            "record claims acceptance")
    require(all(row.get("acceptance") == "NOT RUN" for row in rows), "row claims acceptance")
    require(isinstance(record.get("test_outcomes"), dict), "invalid test outcome inventory")
    # The declared development verdict is recomputed rather than trusted, the same
    # way the sibling gates re-derive it: a stale or flattering verdict must not
    # carry the gate, so a contradiction is a refusal, never a silent pass.
    declared = record.get("development_verdict")
    verdict = recomputed_verdict(record, trace["summary"])
    require(declared == verdict,
            f"recorded development verdict {declared!r} contradicts its recorded "
            f"outcomes, which recompute to {verdict}")
    return record, rows


def blocked(rows, outcomes):
    """Selectors that did not pass, with the obligations that depend on each."""
    result = {}
    for row in rows:
        for item in row["test_execution"]:
            if item["execution"] != "PASS":
                entry = result.setdefault(item["test_id"], {"outcome": outcomes.get(item["test_id"], "NOT RUN"),
                                                            "obligations": set()})
                entry["obligations"].add(row["requirement_id"])
    return {case: {"outcome": entry["outcome"], "obligations": sorted(entry["obligations"])}
            for case, entry in sorted(result.items())}


def share(count, total):
    return f"{count / total * 100:.1f}%"


def render(record, rows, outcomes, revision):
    """Markdown report: what this record measures, and what it leaves unmeasured."""
    host = record.get("host") or {}
    parts = [host.get("system"), host.get("machine")]
    parts += ["Python " + host["python_version"]] if host.get("python_version") else []
    described = " ".join(part for part in parts if part)
    states = Counter(row["execution_state"] for row in rows)
    total = len(rows)
    lines = ["# Unit execution evidence", "",
             f"Revision: `{revision}`",
             f"Manifest: `{record['requirements_manifest_sha256']}`",
             "Host: " + (described or "not recorded in this record"),
             f"Selectors discovered: {record.get('test_count_discovered')}, run: {record.get('test_count_run')}",
             f"Development verdict: **{record.get('development_verdict')}**",
             f"Acceptance: {record.get('acceptance')}", "",
             "## Obligation evidence", "",
             "| Evidence state | Obligations | Share |", "| --- | --- | --- |"]
    lines += [f"| {state} | {count} | {share(count, total)} |" for state, count in sorted(states.items())]
    lines += ["", f"Obligations carrying a passing linked unit result: {states.get(PASSING, 0)} of {total}.",
              "", "## Selectors that did not pass", ""]
    failures = blocked(rows, outcomes)
    if failures:
        lines += ["| Selector | Outcome | Obligations |", "| --- | --- | --- |"]
        lines += [f"| `{case}` | {entry['outcome']} | {', '.join(entry['obligations'])} |"
                  for case, entry in failures.items()]
    else:
        lines.append("Every linked selector recorded a passing result.")
    lines += ["", "## Reading", "",
              "- A passing selector measures the linked unit tests at one revision. It is not",
              "  acceptance, independent review, native execution or physical evidence.",
              "- A skipped selector records no result: it is listed above rather than counted",
              "  as passing, and the host that skipped it is named at the top.",
              "- An obligation with no explicit selector has no unit route; linking a design",
              "  or a source file to it proves nothing about execution.",
              "- The controlled register keeps its recorded verification state; this report",
              "  observes the evidence and never promotes it.", ""]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path, required=True)
    parser.add_argument("--commit", default=None, help="revision the record must be bound to")
    parser.add_argument("--summary", type=Path, default=None, help="write the Markdown report here")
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
    except ValueError as error:
        # A refused record is not a measurement: make it distinct from a failing one.
        print(f"refused: {error}", file=sys.stderr)
        return 2
    report = render(record, rows, record["test_outcomes"], revision)
    print(report)
    if args.summary:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text(report, encoding="utf-8")
    # The exit status follows the recomputed verdict; read_record has already
    # refused any record whose declared verdict contradicts it.
    return 0 if recomputed_verdict(record, record["trace"]["summary"]) == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
