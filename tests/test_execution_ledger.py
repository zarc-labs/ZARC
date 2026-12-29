# SPDX-License-Identifier: Apache-2.0
"""The execution ledger must refuse an entry that lost a field, not just one that lies about acceptance.

`docs/verification/execution-ledger.json` is the durable half of the unit-execution story: one entry per
(commit, gate), derived from a `record_unit_execution` artifact by
`engineering.tooling.evidence.execution_ledger`. `verify-offline-review-gates.yml` runs that module with
`--validate`, so the rules below are what a red gate is made of -- and until 2026-12-29 none of them was
covered by a test, only by the CLI in one leg.

Two measured defects in `load_ledger` are closed here rather than narrated:

  * It required `entries == [json.loads(canonical(row)) for row in entries]`. `canonical` is a JSON dump
    and `json.loads` parses it straight back, so that comparison holds for every possible input: the rule
    could not report anything. Real serialisation is still enforced, by the byte comparison against
    `render_ledger`, which this file proves can fail.
  * It checked every property of an entry except which properties it had. An entry with
    `record_sha256` deleted -- the only link from a row back to the artifact it summarises -- validated
    clean, because the CLI never recomputes that digest from the ledger alone.
"""
import json
import pathlib
import tempfile
import unittest

from engineering.tooling.evidence import execution_ledger as ledger

ROOT = pathlib.Path(__file__).resolve().parents[1]
COMMITTED = ROOT / "docs/verification/execution-ledger.json"


class LedgerReaderTests(unittest.TestCase):
    """Load the committed ledger and the shapes it must refuse."""

    def setUp(self):
        self.document = json.loads(COMMITTED.read_text(encoding="utf-8"))

    def write(self, entries, text=None):
        path = pathlib.Path(tempfile.mkdtemp()) / "execution-ledger.json"
        path.write_text(text if text is not None else ledger.render_ledger(entries), encoding="utf-8")
        return path

    def refused(self, path):
        """Return the message load_ledger rejects with, or None when it accepts the file."""
        try:
            ledger.load_ledger(path)
        except ValueError as error:
            return str(error)
        return None

    # ---- positive controls: the reader accepts the real artifact -------------------------------
    def test_the_committed_ledger_loads(self):
        entries = ledger.load_ledger(COMMITTED)
        self.assertEqual(entries, self.document["entries"],
                         "the reader is not returning the file's own entries")
        self.assertTrue(entries, "an empty ledger cannot be a positive control for the refusals below")
        for row in entries:
            self.assertEqual(row["gate"], ledger.GATE)
            self.assertIn(row["outcome"], ("PASS", "FAIL"),
                          "a ledger row is a measurement, so it must carry one of the two verdicts")
            self.assertEqual(row["acceptance"], "NOT RUN",
                             "the tracked ledger claims acceptance, which no agent may record")

    def test_the_committed_entry_is_the_derived_shape(self):
        for row in self.document["entries"]:
            self.assertEqual(sorted(set(row)), sorted(ledger.ENTRY_KEYS),
                             "the tracked ledger no longer matches the key set load_ledger requires, "
                             "so one of the two needs re-measuring in the same change")

    # ---- the vacuous-check regression ----------------------------------------------------------
    def test_a_non_canonical_file_is_refused_by_the_serialisation_check(self):
        """The byte comparison is the serialisation rule. Prove it bites, not that it is present."""
        pretty = json.dumps(self.document, indent=4, sort_keys=True) + "\n"
        message = self.refused(self.write(self.document["entries"], text=pretty))
        self.assertIsNotNone(message, "canonical serialisation is unenforced: a reformat could pass")
        self.assertIn("canonical", message)

    # ---- entry shape ---------------------------------------------------------------------------
    def test_dropping_a_derived_field_is_refused(self):
        for field in ("record_sha256", "provenance", "obligation_evidence_states", "test_summary",
                      "selectors_with_failing_outcome", "host"):
            with self.subTest(field=field):
                rows = json.loads(json.dumps(self.document["entries"]))
                del rows[0][field]
                message = self.refused(self.write(rows))
                self.assertIsNotNone(message, f"an entry without {field} still validated")
                self.assertIn(field, message)

    def test_adding_an_invented_field_is_refused(self):
        rows = json.loads(json.dumps(self.document["entries"]))
        rows[0]["release_authorization"] = "GRANTED"
        message = self.refused(self.write(rows))
        self.assertIsNotNone(message, "a row could carry fields the derivation never produces")
        self.assertIn("release_authorization", message)

    def test_a_truncated_record_digest_is_refused(self):
        rows = json.loads(json.dumps(self.document["entries"]))
        rows[0]["record_sha256"] = rows[0]["record_sha256"][:16]
        message = self.refused(self.write(rows))
        self.assertIsNotNone(message, "a short digest read as a full one")
        self.assertIn("sha256", message)

    def test_an_entry_schema_mismatch_is_refused(self):
        rows = json.loads(json.dumps(self.document["entries"]))
        rows[0]["schema"] = "zarc.execution-ledger-entry/0"
        self.assertIn(ledger.ENTRY_SCHEMA, str(self.refused(self.write(rows))))

    # ---- the rules that were already there, now covered ----------------------------------------
    def test_claimed_acceptance_is_refused_in_either_place(self):
        for where in ("document", "entry"):
            with self.subTest(where=where):
                document = json.loads(COMMITTED.read_text(encoding="utf-8"))
                if where == "document":
                    document["acceptance"] = "GRANTED"
                else:
                    document["entries"][0]["acceptance"] = "GRANTED"
                message = self.refused(self.write(document["entries"],
                                                  text=ledger.canonical(document)))
                self.assertIsNotNone(message, f"acceptance claim at {where} was accepted")
                self.assertIn("acceptance", message)

    def test_a_duplicate_commit_and_gate_is_refused(self):
        rows = json.loads(json.dumps(self.document["entries"]))
        rows.append(dict(rows[0]))
        message = self.refused(self.write(rows))
        self.assertIsNotNone(message, "the ledger could hold two verdicts for one (commit, gate)")
        self.assertIn("duplicate", message)

    def test_a_short_commit_is_refused_rather_than_read_as_absent_history(self):
        rows = json.loads(json.dumps(self.document["entries"]))
        rows[0]["commit"] = rows[0]["commit"][:12]
        self.assertIn("full revision", str(self.refused(self.write(rows))))

    def test_a_pass_row_without_corroborating_counters_is_refused(self):
        """A PASS must be earned by its own arithmetic; the shape rule alone must not licence it."""
        rows = json.loads(json.dumps(self.document["entries"]))
        rows[0]["outcome"] = "PASS"
        message = self.refused(self.write(rows))
        self.assertIsNotNone(message, "a PASS was asserted rather than recomputed")
        self.assertIn("PASS", message)


if __name__ == "__main__":
    unittest.main()
