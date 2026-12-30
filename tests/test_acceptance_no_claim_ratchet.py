"""Pin the derivation of "nothing claims acceptance", not the string, per record.

The existing acceptance guarantee is written as several hundred hand-transcribed
assertions of the form ``assertEqual(record["acceptance"], "NOT RUN")`` spread across
`tests/`. Measured at this revision:

  $ grep -rn "assert" tests/ --include=*.py | grep "NOT RUN" | grep -ci acceptance
  294

Each of those pins one author's copy of one field of one record. The set only grows
when someone remembers to add a line, and a renamed or new record is silently
uncovered: the ratchet can rot while still passing.

This module pins the derivation instead. It scans every tracked JSON document the
repository carries, collects every `acceptance` field at any nesting depth whose
value is a verdict token (an all-caps label such as NOT RUN), and requires each to
say NOT RUN. Prose fields named `acceptance` -- acceptance *criteria* text in the
design records -- are not verdicts and are deliberately not constrained.

New records are covered by construction: writing a verdict claim into any tracked
JSON makes this test fail without anyone editing a test. The floor assertion is the
other half -- a scan that found nothing would pass the forall, so the test also
requires the discovered verdict population to reach `KNOWN_FLOOR`, a count and not a
list of names, which only moves up as records are added.

The second class covers the machines that must refuse: a unit execution record that
claims acceptance, and a ledger entry that claims acceptance or reports a PASS it
does not recompute to.
"""
# SPDX-License-Identifier: Apache-2.0
import contextlib
import hashlib
import io
import json
import re
import subprocess
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from engineering.tooling.evidence.execution_evidence import main as evidence_main
from engineering.tooling.evidence.execution_evidence import read_record
from engineering.tooling.evidence.execution_ledger import (
    DEFAULT_LEDGER,
    canonical,
    entry,
    load_ledger,
    main as ledger_main,
    record_sha256,
    render_ledger,
)
from engineering.tooling.evidence.verdict_surface import surface

from tests.test_execution_evidence import REVISION, passing_record, record

ROOT = Path(__file__).resolve().parents[1]
SCANNED_DOMAINS = ("docs", "src")
ACCEPTANCE_VALUE = "NOT RUN"
# A verdict token, not prose: "NOT RUN", "ACCEPTED", "NOT ASSESSED". Free-text
# acceptance criteria in the design records do not match and are not verdicts.
VERDICT_TOKEN = re.compile(r"^[A-Z][A-Z ]{0,31}$")
# A count of acceptance verdict fields present when this ratchet was written; it is a
# floor, never a ceiling, and it is what stops an empty scan from passing by accident.
KNOWN_FLOOR = 200


def tracked_json(domain):
    out = subprocess.run(["git", "ls-files", "-z", "--", domain], cwd=ROOT,
                         capture_output=True, check=True).stdout
    return [ROOT / name.decode() for name in out.split(b"\0")
            if name and name.decode().endswith(".json")]


def acceptance_fields(document, trail="$"):
    """Every acceptance field at any depth, with the path it was found at."""
    found = []
    if isinstance(document, dict):
        for key, value in document.items():
            if key == "acceptance":
                found.append((trail + ".acceptance", value))
            found += acceptance_fields(value, trail + "." + str(key))
    elif isinstance(document, list):
        for index, item in enumerate(document):
            found += acceptance_fields(item, trail + "[" + str(index) + "]")
    return found


def scan(paths):
    """(file, path-in-file, value) for every acceptance verdict field the JSON holds."""
    rows = []
    for path in paths:
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError, OSError):
            continue
        for trail, value in acceptance_fields(document):
            if isinstance(value, str) and VERDICT_TOKEN.match(value):
                try:
                    shown = path.relative_to(ROOT).as_posix()
                except ValueError:
                    shown = path.as_posix()
                rows.append((shown, trail, value))
    return rows


def population():
    return scan([path for domain in SCANNED_DOMAINS for path in tracked_json(domain)])


class AcceptanceDerivationTests(unittest.TestCase):
    def test_the_derivation_sees_a_substantial_population(self):
        self.assertGreaterEqual(len(population()), KNOWN_FLOOR)

    def test_no_tracked_record_claims_acceptance_anywhere(self):
        claims = [row for row in population() if row[2] != ACCEPTANCE_VALUE]
        self.assertEqual(claims, [], "records that claim acceptance: " + str(claims[:3]))

    def test_the_population_is_self_updating_from_the_data(self):
        # A new claim in a tracked JSON is caught without editing any test: the scan
        # enumerates the files, so the covered set cannot silently lag the data.
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        staged = Path(directory.name) / "new.json"
        staged.write_text(json.dumps({"gate": {"acceptance": "ACCEPTED"}}), encoding="utf-8")
        claims = [row for row in scan(tracked_json("docs") + [staged])
                  if row[2] != ACCEPTANCE_VALUE]
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0][1], "$.gate.acceptance")
        self.assertEqual(claims[0][2], "ACCEPTED")

    def test_a_record_claiming_acceptance_is_refused_by_the_reader(self):
        for mutate in (("acceptance", "ACCEPTED"), ("trace", "ACCEPTED"), ("row", "ACCEPTED")):
            with self.subTest(field=mutate[0]):
                content = passing_record("PASS")
                if mutate[0] == "acceptance":
                    content["acceptance"] = mutate[1]
                elif mutate[0] == "trace":
                    content["trace"]["acceptance"] = mutate[1]
                else:
                    content["trace"]["rows"][0]["acceptance"] = mutate[1]
                with self.assertRaises(ValueError):
                    read_record(self.staged(content))
        clean = passing_record("PASS")
        self.assertEqual(surface(clean, clean["trace"]["rows"], REVISION)["acceptance"],
                         ACCEPTANCE_VALUE)

    def test_a_refused_record_exits_two_from_the_reporting_cli(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        content = passing_record("PASS")
        content["acceptance"] = "ACCEPTED"
        path = Path(directory.name, "unit-execution.json")
        path.write_text(json.dumps(content), encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(evidence_main(["--record", str(path), "--commit", REVISION]), 2)
        self.assertNotIn("Development verdict", out.getvalue())

    def staged(self, content):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name, "unit-execution.json")
        path.write_text(json.dumps(content), encoding="utf-8")
        return path


class LedgerInvariantTests(unittest.TestCase):
    def derived(self, content, record_path=None):
        """A row in the shape `load_ledger` requires: `entry()` plus the record digest.

        `entry()` deliberately does not emit `record_sha256` -- the CLI's append path adds it
        from the record file (execution_ledger.py:211), which is why `ENTRY_KEYS` names "entry()
        plus the append path's record_sha256". A fixture built from `entry()` alone therefore
        fails the missing-field check before any invariant below is reached, and the refusal it
        appears to pin is a shape error rather than the one its name claims.
        """
        row = entry(content, content["trace"]["rows"], REVISION, "unittest")
        row["record_sha256"] = (record_sha256(record_path) if record_path is not None else
                                hashlib.sha256(canonical(content).encode("utf-8")).hexdigest())
        return row

    def bound(self, content, **overrides):
        """A row shaped the way the append path shapes one: `entry()` plus the digest half.

        `entry()` alone is not a committed ledger entry. `main()` adds
        `derived["record_sha256"] = record_sha256(record_path)` at execution_ledger.py:211, and the
        shape validation added by `1cdbbe9a9` refuses any row missing it at execution_ledger.py:129 --
        which runs BEFORE the acceptance law at :144, the PASS arithmetic at :151 and the
        duplicate/order laws at :116-118. A fixture built from `derived()` alone therefore reaches the
        wrong refusal: the test named for one law is satisfied by another, and the determinism test is
        simply an error. Each case below stages the record file and binds the row to its real digest so
        the refusal it asserts is the refusal it names.
        """
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name, "unit-execution.json")
        path.write_text(json.dumps(content), encoding="utf-8")
        row = self.derived(content)
        row["record_sha256"] = record_sha256(path)
        row.update(overrides)
        return row

    def ledger(self, entries):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name, "ledger.json")
        path.write_text(render_ledger(entries), encoding="utf-8")
        return path

    def test_a_derived_entry_never_claims_acceptance(self):
        for label, content in (("FAIL", record("FAIL")), ("PASS", passing_record("PASS"))):
            with self.subTest(verdict=label):
                self.assertEqual(self.derived(content)["acceptance"], ACCEPTANCE_VALUE)

    def test_an_entry_claiming_acceptance_is_refused(self):
        with self.assertRaises(ValueError) as raised:
            load_ledger(self.ledger([dict(self.derived(record("FAIL")),
                                          acceptance="ACCEPTED")]))
        # Named, not merely raised: before this fixture carried record_sha256 the refusal came
        # from the missing-field check and this assertion held for an unrelated reason.
        self.assertIn("claims acceptance", str(raised.exception))

    def test_an_entry_reporting_a_pass_it_does_not_recompute_to_is_refused(self):
        flattering = dict(self.derived(record("FAIL")), outcome="PASS",
                          declared_verdict="PASS", recomputed_verdict="FAIL")
        with self.assertRaises(ValueError) as raised:
            load_ledger(self.ledger([flattering]))
        self.assertIn("does not recompute to PASS", str(raised.exception))
        self.assertEqual(self.derived(record("FAIL"))["outcome"], "FAIL")

    def test_the_ledger_refuses_duplicate_and_disordered_entries(self):
        first = self.bound(record("FAIL"), commit="a" * 40)
        second = self.bound(record("FAIL"), commit="b" * 40)
        for label, rows, named in (("duplicated", [first, first], "duplicate"),
                                   ("disordered", [second, first, dict(first, gate="other")],
                                    "canonical order")):
            with self.subTest(case=label):
                directory = tempfile.TemporaryDirectory()
                self.addCleanup(directory.cleanup)
                path = Path(directory.name, "ledger.json")
                path.write_text(json.dumps({"schema": "zarc.execution-ledger/1",
                                            "acceptance": "NOT RUN", "entries": rows},
                                           indent=2, sort_keys=True) + chr(10), encoding="utf-8")
                with self.assertRaises(ValueError) as caught:
                    load_ledger(path)
                self.assertIn(named, str(caught.exception))

    def test_an_unbound_row_is_refused_by_shape_before_any_named_law(self):
        """The positive control for `derived`: without the digest half, no named law is reached.

        execution_ledger.py:129 refuses a row missing a derived field, and that runs before the
        acceptance law at :144. So a fixture that claims a law while omitting record_sha256 is
        satisfied by a shape error instead, and the suite would stay green with the real invariant
        deleted. `derived()` now supplies the digest the way the append path does, which is what the
        acceptance and recompute cases need; this case takes it back out to state the ordering.
        """
        row = self.derived(record("FAIL"))
        del row["record_sha256"]
        unbound = dict(row, acceptance="ACCEPTED")
        with self.assertRaises(ValueError) as caught:
            load_ledger(self.ledger([unbound]))
        self.assertIn("missing derived fields", str(caught.exception))

    def test_the_committed_ledger_is_canonical_and_free_of_acceptance_claims(self):
        path = ROOT / DEFAULT_LEDGER
        if not path.is_file():
            self.skipTest("no committed ledger yet: " + str(path))
        entries = load_ledger(path)
        self.assertEqual(path.read_text(encoding="utf-8"), render_ledger(entries))
        for row in entries:
            self.assertEqual(row["acceptance"], ACCEPTANCE_VALUE)
            self.assertRegex(row["commit"], r"^[0-9a-f]{40}$")
            self.assertIn(row["outcome"], ("PASS", "FAIL"))

    def test_rederiving_an_entry_reproduces_it_byte_for_byte(self):
        # The determinism contract: the same record yields the same serialised entry,
        # and a tampered committed row is a mismatch rather than a tracked fact.
        content = record("FAIL")
        self.assertEqual(canonical(self.derived(content)),
                         canonical(self.derived(deepcopy(content))))
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name, "unit-execution.json")
        path.write_text(json.dumps(content), encoding="utf-8")
        ledger = Path(directory.name, "ledger.json")
        # Bound to these exact bytes, so the tampered field below is the only thing that can differ.
        faithful = self.derived(content, path)
        tampered = dict(faithful, selectors_not_passing=0)
        self.assertNotEqual(canonical(faithful), canonical(tampered))
        command = ["--record", str(path), "--ledger", str(ledger), "--commit", REVISION,
                   "--provenance", "unittest", "--check"]
        ledger.write_text(render_ledger([faithful]), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            clean = ledger_main(command)
        self.assertEqual(clean, 0, "an untampered committed row must reproduce, or the "
                                   "mismatch below proves nothing about the tampering")
        ledger.write_text(render_ledger([tampered]), encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            status = ledger_main(command)
        self.assertEqual(status, 1)
        self.assertIn("mismatch", err.getvalue())


if __name__ == "__main__":
    unittest.main()
