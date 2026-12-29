"""Keep one durable, revision-bound execution record inside the repository.

The verifier writes an execution record under `build/execution/`, which CI retains
as a 90-day artifact and nothing else. That leaves the estate with no committed
execution evidence at all: every register row that could be answered from a record
still has to say `NOT RUN`, and the record itself disappears on a schedule.

This tool moves the *conclusion* of one record into a committed ledger. It is a
ledger, not a log: one entry per (commit, gate), derived mechanically from the
record, and `--check` re-derives the entry and compares it byte for byte, so an
edited entry is a failure rather than a claim.

Determinism rules, stated because they are the whole point of `--check`:
* an entry carries no timestamp, no run id and no ordering accident; it is the
  record's own identity fields plus what the record's arithmetic recomputes to,
* entries are sorted by (commit, gate) and serialised with sorted keys,
* regenerating the same entry from the same record yields the same bytes.

An entry never carries acceptance. A record that claims it is refused, and a
record whose declared development verdict contradicts its own outcomes is refused
by the reader this tool reuses, so the ledger cannot be fed a flattering record.

Run:  python -m engineering.tooling.evidence.execution_ledger --append \
        --record build/execution/unit-execution.json \
        --ledger docs/verification/execution-ledger.json
Run:  python -m engineering.tooling.evidence.execution_ledger --check \
        --record build/execution/unit-execution.json \
        --ledger docs/verification/execution-ledger.json
"""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

from engineering.tooling.evidence.execution_evidence import (
    FAILED_OUTCOMES,
    read_record,
    require,
)
from engineering.tooling.evidence.verdict_surface import surface

LEDGER_SCHEMA = "zarc.execution-ledger/1"
ENTRY_SCHEMA = "zarc.execution-ledger-entry/1"
#: The exact key set `entry()` plus the append path's `record_sha256` produce. Declared here because
#: `load_ledger` used to check every property of an entry except which keys it had: a row with a field
#: deleted, or with an invented one, validated clean. An appended entry that silently loses
#: `record_sha256` is the case that matters -- it is the only link back to the artifact the row
#: summarises, and the CLI never recomputes it from the ledger alone.
ENTRY_KEYS = frozenset({
    "schema", "gate", "commit", "outcome", "declared_verdict", "recomputed_verdict",
    "requirements_manifest_sha256", "record_sha256", "selectors_not_passing",
    "selectors_with_failing_outcome", "test_count_discovered", "test_count_run", "test_summary",
    "obligation_evidence_states", "host", "provenance", "acceptance",
})
DEFAULT_LEDGER = Path("docs/verification/execution-ledger.json")
GATE = "record-requirement-execution"


def canonical(document):
    """The one serialisation an entry is compared against, so --check is exact."""
    return json.dumps(document, indent=2, sort_keys=True) + "\n"


def render_ledger(entries):
    return canonical({"schema": LEDGER_SCHEMA, "acceptance": "NOT RUN",
                      "entries": sorted(entries, key=lambda e: (e["commit"], e["gate"]))})


def entry(record, rows, revision, provenance, gate=GATE):
    """Derive the ledger entry one record supports, and nothing else.

    The outcome is the surfaced verdict, which is the worse of the declared and the
    recomputed one; a record cannot talk its way into a better row here.
    """
    document = surface(record, rows, revision)
    host = record.get("host") or {}
    require(document["surfaced_verdict"] in ("PASS", "FAIL"), "verdict is not a measurement")
    return {
        "schema": ENTRY_SCHEMA,
        "gate": gate,
        "commit": revision,
        "outcome": document["surfaced_verdict"],
        "declared_verdict": document["declared_verdict"],
        "recomputed_verdict": document["recomputed_verdict"],
        "requirements_manifest_sha256": record.get("requirements_manifest_sha256"),
        "selectors_not_passing": document["selectors_not_passing"],
        "selectors_with_failing_outcome": document["selectors_with_failing_outcome"],
        "test_count_discovered": record.get("test_count_discovered"),
        "test_count_run": record.get("test_count_run"),
        "test_summary": record.get("test_summary"),
        "obligation_evidence_states": dict(Counter(row["execution_state"] for row in rows)),
        "host": {"system": host.get("system"), "machine": host.get("machine"),
                 "python_version": host.get("python_version")},
        "provenance": provenance,
        "acceptance": "NOT RUN",
    }


def load_ledger(path):
    """Load a committed ledger whose entries are self-consistent and unduplicated."""
    document = json.loads(path.read_text(encoding="utf-8"))
    require(document.get("schema") == LEDGER_SCHEMA, "unsupported ledger schema")
    require(document.get("acceptance") == "NOT RUN", "ledger claims acceptance")
    entries = document.get("entries")
    require(isinstance(entries, list), "ledger has no entry list")
    keys = [(row.get("commit"), row.get("gate")) for row in entries]
    require(all(isinstance(commit, str) and len(commit) == 40
                and all(character in "0123456789abcdef" for character in commit)
                for commit, _ in keys), "ledger entry is not bound to a full revision")
    require(len(set(keys)) == len(keys), "duplicate (commit, gate) ledger entry")
    require(entries == sorted(entries, key=lambda row: (row["commit"], row["gate"])),
            "ledger entries are not in canonical order")
    # The previous line here was `entries == [json.loads(canonical(row)) for row in entries]`, which is
    # identity by construction: canonical() is a JSON dump and json.loads parses it straight back, so the
    # comparison holds for every input and could never report anything. Serialisation is still checked --
    # by the byte comparison against render_ledger() below, which is the one that can fail. What was
    # missing entirely was the shape of an entry, so that is what this loop now requires.
    for row in entries:
        short = str(row.get("commit", "<no commit>"))[:12]
        require(row.get("schema") == ENTRY_SCHEMA, f"ledger entry {short} is not {ENTRY_SCHEMA}")
        missing = sorted(ENTRY_KEYS - set(row))
        extra = sorted(set(row) - ENTRY_KEYS)
        require(not missing, f"ledger entry {short} is missing derived fields: {missing}")
        require(not extra, f"ledger entry {short} carries fields the derivation does not produce: {extra}")
        digest = row["record_sha256"]
        require(isinstance(digest, str) and len(digest) == 64
                and all(character in "0123456789abcdef" for character in digest),
                f"ledger entry {short} does not bind a full sha256 record digest")
        require(isinstance(row["gate"], str) and row["gate"].strip(),
                f"ledger entry {short} has no gate name")
        require(isinstance(row["provenance"], str) and row["provenance"].strip(),
                f"ledger entry {short} does not say where it came from")
        require(isinstance(row["obligation_evidence_states"], dict)
                and isinstance(row["test_summary"], dict),
                f"ledger entry {short} lost the counters a verdict is derived from")
    require(path.read_text(encoding="utf-8") == render_ledger(entries),
            "ledger file is not the canonical serialisation of its entries")
    require(all(row.get("acceptance") == "NOT RUN" for row in entries),
            "ledger entry claims acceptance")
    for row in entries:
        if row.get("outcome") != "PASS":
            continue
        # A PASS row has to carry the arithmetic that a PASS implies; the verdict is
        # derived from evidence, so it cannot be asserted on its own.
        require(row.get("declared_verdict") == row.get("recomputed_verdict") == "PASS",
                "a PASS ledger entry does not recompute to PASS: " + str(row.get("commit")))
        require(row.get("selectors_not_passing") == 0 and
                row.get("selectors_with_failing_outcome") == [],
                "a PASS ledger entry still names selectors that did not pass: "
                + str(row.get("commit")))
        require(not FAILED_OUTCOMES.intersection(
                [state for state, count in (row.get("test_summary") or {}).items() if count]),
                "a PASS ledger entry carries a recorded failing outcome: "
                + str(row.get("commit")))
    return entries


def record_sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path, default=None,
                        help="the execution record to derive from; not needed for --validate")
    parser.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)
    parser.add_argument("--commit", default=None, help="revision the record must be bound to")
    parser.add_argument("--provenance", default="unspecified",
                        help="where the record came from, e.g. github-actions or local-agent")
    parser.add_argument("--gate", default=GATE)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--validate", action="store_true",
                      help="check the committed ledger's own invariants; needs no record")
    mode.add_argument("--append", action="store_true", help="add or confirm this record's entry")
    mode.add_argument("--check", action="store_true",
                      help="re-derive the entry and require the committed ledger to match it")
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[4]
    ledger_path = root / args.ledger
    if args.validate:
        # No record needed: the committed ledger must stand on its own terms.
        try:
            entries = load_ledger(ledger_path)
        except (ValueError, OSError) as error:
            print(f"refused: {error}", file=sys.stderr)
            return 2
        outcomes = Counter(row["outcome"] for row in entries)
        print(f"validated: {len(entries)} ledger entries, "
              + ", ".join(f"{verdict} {count}" for verdict, count in sorted(outcomes.items()))
              + f", acceptance {entries[0]['acceptance'] if entries else 'no entries'}")
        return 0
    if args.record is None:
        print("refused: --record is required for --append and --check", file=sys.stderr)
        return 2
    record_path = root / args.record
    try:
        if not record_path.is_file():
            raise ValueError(f"no execution record at {args.record}; the recorder did not finish")
        record, rows = read_record(record_path)
        revision = args.commit or subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        if record["source_commit"] != revision:
            raise ValueError(f"record is bound to {record['source_commit']}, not {revision}")
        derived = entry(record, rows, revision, args.provenance, args.gate)
        derived["record_sha256"] = record_sha256(record_path)
    except ValueError as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2

    entries = load_ledger(ledger_path) if ledger_path.is_file() else []
    position = {(row["commit"], row["gate"]): index for index, row in enumerate(entries)}
    key = (derived["commit"], derived["gate"])
    body = canonical(derived)

    if args.check:
        if key not in position:
            print(f"missing: no committed ledger entry for {key[0]} / {key[1]}", file=sys.stderr)
            return 1
        committed = entries[position[key]]
        if canonical(committed) != body:
            print("mismatch: the committed ledger entry differs from the recomputed one",
                  file=sys.stderr)
            for line in diff(canonical(committed), body):
                print(line)
            return 1
        print(f"match: {key[0]} / {key[1]} outcome {derived['outcome']} "
              f"record sha256 {derived['record_sha256']}")
        return 0

    if key in position:
        if canonical(entries[position[key]]) == body:
            print(f"unchanged: {key[0]} / {key[1]} is already recorded as "
                  f"{derived['outcome']}")
            return 0
        # A committed entry is evidence; replacing it with a friendlier one is the
        # exact rot this ledger exists to prevent.
        print(f"refused: an entry for {key[0]} / {key[1]} already exists and differs; "
              f"it is not rewritten", file=sys.stderr)
        return 1
    entries.append(derived)
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    ledger_path.write_text(render_ledger(entries), encoding="utf-8")
    print(f"appended: {key[0]} / {key[1]} outcome {derived['outcome']} -> {args.ledger}")
    return 0


def diff(left, right):
    """A readable difference for --check, without importing a tool at report time."""
    import difflib
    return list(difflib.unified_diff(left.splitlines(), right.splitlines(),
                                     fromfile="committed", tofile="recomputed", lineterm=""))


if __name__ == "__main__":
    raise SystemExit(main())
