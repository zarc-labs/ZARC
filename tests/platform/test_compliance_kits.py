# SPDX-License-Identifier: Apache-2.0
"""Compliance kit refusals: five regions, owned gaps, no legal compliance claim."""
import json
from pathlib import Path
import unittest

from engineering.platform.compliance_kits import (
    CATEGORIES,
    JURISDICTIONS,
    MAX_TEXT,
    category_of,
    kit_of,
    validate_kit,
    validate_portfolio,
    validate_portfolio_records,
    validate_record,
)

ROOT = Path(__file__).resolve().parents[2]
KIT_DIR = ROOT / "docs" / "compliance" / "jurisdictional"
SOURCE = {
    "authorship": "Internally authored ZARC candidate draft; not legal advice",
    "basis_commit": "a" * 40,
    "requirement": "ZARC-GOV-003",
    "external_legal_sources": [],
    "clause_naming": "Clause areas are ZARC-local labels; no statute number is implied",
}
LIMITS = ["Candidate index only; no reviewed mapping and no compliance position."]


def row(area, ordinal=1, **changes):
    entry = {
        "clause_area": area,
        "ordinal": ordinal,
        "topic": "Purpose-bounded telemetry",
        "applicable_requirement_ids": ["ZARC-ADOPT-029"],
        "status": "NOT VERIFIED",
        "owner_role": "Compliance owner to assign",
        "evidence": "Not yet reconciled to reviewed legal input",
    }
    entry.update(changes)
    return entry


def kit(code="EU", rows=None, **changes):
    record = {
        "schema": "zarc.jurisdictional-kit/1",
        "jurisdiction": code,
        "release": "ZARC-requirements-3.0.0",
        "scope": "Declared engineering portfolio material for the named region.",
        "rows": rows if rows is not None else [
            row("%s: an obligation area" % category, ordinal)
            for ordinal, category in enumerate(CATEGORIES, 1)],
    }
    record.update(changes)
    return record


def record(**changes):
    """An authored kit file shape: the validated envelope plus provenance and bounds."""
    entry = dict(kit(), source=dict(SOURCE), limitations=list(LIMITS), acceptance="NOT RUN")
    entry.update(changes)
    return entry


def portfolio():
    return [kit(code) for code in JURISDICTIONS]


class ComplianceKitTests(unittest.TestCase):
    def test_all_five_authored_kits_validate_as_a_portfolio(self):
        paths = sorted(KIT_DIR.glob("*-regional-compliance-kit-candidate.json"))
        self.assertEqual(sorted(path.name[:2] for path in paths),
                         sorted(code.lower() for code in JURISDICTIONS))
        self.assertEqual(len(paths), len(JURISDICTIONS))
        records = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
        report = validate_portfolio_records(records)
        self.assertEqual(report["kit_count"], 5)
        self.assertEqual(report["jurisdictions"], list(JURISDICTIONS))
        self.assertTrue(report["all_named_categories_present"])
        self.assertTrue(report["kits_identify_release_and_scope"])
        # A complete portfolio of unreconciled rows is still not a review or a claim.
        self.assertEqual(report["declared_reviewed_rows"], 0)
        self.assertEqual(report["unreviewed_rows"], report["row_count"])
        self.assertEqual(report["clause_applicability"], "NOT VERIFIED")
        self.assertEqual(report["legal_compliance_claim"], "NOT MADE")
        self.assertEqual(report["acceptance"], "NOT RUN")
        for path, entry in zip(paths, records):
            # No candidate may cite an external legal instrument it did not read.
            self.assertEqual(entry["source"]["external_legal_sources"], [], path)
            self.assertTrue(entry["limitations"], path)
            for area in {item["clause_area"] for item in entry["rows"]}:
                self.assertIsNotNone(category_of(area), path)

    def test_portfolio_reports_each_named_jurisdiction_exactly_once(self):
        report = validate_portfolio(portfolio())
        self.assertEqual([verdict["jurisdiction"] for verdict in report["verdicts"]],
                         list(JURISDICTIONS))
        self.assertEqual(validate_kit(kit())["row_count"], len(CATEGORIES))
        self.assertEqual(validate_kit(kit())["kit_identifies_release_and_scope"], True)

    def test_missing_and_duplicate_jurisdiction_refused(self):
        with self.assertRaises(ValueError) as ctx:
            validate_portfolio(portfolio()[:-1])
        self.assertIn("omits a jurisdiction", str(ctx.exception))
        self.assertIn("JP", str(ctx.exception))
        with self.assertRaises(ValueError) as ctx:
            validate_portfolio(portfolio() + [kit("EU")])
        self.assertIn("duplicates a jurisdiction", str(ctx.exception))
        with self.assertRaises(ValueError):
            validate_portfolio(portfolio()[:-1] + [kit("UK")])
        with self.assertRaises(ValueError):
            validate_portfolio([])

    def test_compliance_asserting_status_refused_by_name(self):
        # The acceptance criterion forbids a legal compliance claim beyond the reviewed
        # scope, so such a claim may not enter through the row vocabulary either.
        for token in ("COMPLIANT", "CERTIFIED", "CLEARED", "CONFORMS", "APPROVED", "compliant"):
            with self.subTest(status=token):
                with self.assertRaises(ValueError) as ctx:
                    validate_kit(kit(rows=[row("PRIVACY: an obligation area", status=token)]))
                self.assertIn("asserts a legal compliance claim", str(ctx.exception))

    def test_declared_reviewed_row_still_claims_nothing(self):
        verdict = validate_kit(kit(rows=[row("PRIVACY: an obligation area", status="REVIEWED")]))
        self.assertEqual(verdict["declared_reviewed_rows"], 1)
        self.assertEqual(verdict["unreviewed_rows"], 0)
        self.assertEqual(verdict["legal_compliance_claim"], "NOT MADE")
        self.assertEqual(verdict["independent_legal_review"], "NOT RUN")
        self.assertEqual(verdict["acceptance"], "NOT RUN")

    def test_ownerless_and_malformed_rows_refused(self):
        for blank in ("", "   ", None, 7):
            with self.subTest(owner_role=blank):
                with self.assertRaises(ValueError) as ctx:
                    validate_kit(kit(rows=[row("PRIVACY: an obligation area", owner_role=blank)]))
                self.assertIn("accountable owner_role", str(ctx.exception))
        missing = row("PRIVACY: an obligation area")
        del missing["owner_role"]
        with self.assertRaises(ValueError):
            validate_kit(kit(rows=[missing]))
        for bad in (row("PRIVACY: an obligation area", applicable_requirement_ids=[]),
                    row("PRIVACY: an obligation area", applicable_requirement_ids=["ZARC-GOV-003",
                                                                                  "ZARC-GOV-003"]),
                    row("TRADE: an obligation area"),
                    row("PRIVACY: an obligation area", ordinal=0),
                    row("PRIVACY: an obligation area", ordinal="1"),
                    row("PRIVACY: an obligation area", evidence=""),
                    row("PRIVACY: an obligation area", status="NOT RUN")):
            with self.subTest(row=sorted(bad)):
                with self.assertRaises(ValueError):
                    validate_kit(kit(rows=[bad]))
        with self.assertRaises(ValueError):
            validate_kit(kit(rows=[row("PRIVACY: an obligation area"),
                                   row("PRIVACY: an obligation area")]))
        with self.assertRaises(ValueError):
            validate_kit(kit(rows=[]))
        widened = kit()
        widened["reviewed_by"] = "Legal"
        with self.assertRaises(ValueError):
            validate_kit(widened)
        with self.assertRaises(ValueError):
            validate_kit({"schema": "zarc.jurisdictional-kit/1"})

    def test_kit_without_release_or_scope_flagged(self):
        for changes in ({"release": ""}, {"release": "not an id!!"}, {"release": None},
                       {"scope": ""}, {"scope": None}, {"scope": "stated\nthen quoted"}):
            with self.subTest(**changes):
                with self.assertRaises(ValueError) as ctx:
                    validate_kit(kit(**changes))
                self.assertIn("release" if "release" in changes else "scope", str(ctx.exception))

    def test_label_bounds_admit_one_character_and_exactly_max_text(self):
        """`label` is inclusive at both ends: 1 character and MAX_TEXT characters.

        Every other fixture here carries multi-hundred-character prose, so the
        minimum was only ever exercised from below ("" refused) and the maximum
        from above. Tightening `1 <= len(value)` to `1 < len(value)` — which
        refuses a single-character owner role, topic or evidence statement —
        left this suite green, and so did loosening the upper bound.
        """
        tight = kit(rows=[row("PRIVACY: an obligation area", topic="x",
                              owner_role="y", evidence="z" * MAX_TEXT)])
        verdict = validate_kit(tight)
        self.assertEqual(verdict["row_count"], 1)
        self.assertEqual(verdict["jurisdiction"], "EU")
        for changes, reason in (({"evidence": "z" * (MAX_TEXT + 1)}, "evidence statement malformed"),
                                ({"topic": ""}, "topic unlabeled"),
                                ({"clause_area": "PRIVACY: x" + " " * 0 + "  "}, "clause area")):
            bad = kit(rows=[row("PRIVACY: an obligation area", **changes)])
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(ValueError, reason):
                    validate_kit(bad)

    def test_record_envelope_must_declare_provenance_and_bounds(self):
        self.assertEqual(sorted(kit_of(record())), sorted(kit()))
        self.assertEqual(validate_record(record())["jurisdiction"], "EU")
        for bad in ({"source": None}, {"limitations": []}, {"limitations": ["  "]},
                    {"acceptance": "REVIEWED"}, {"acceptance": "NOT VERIFIED"},
                    {"source": dict(SOURCE, external_legal_sources=["some statute"])},
                    {"source": {key: value for key, value in SOURCE.items() if key != "authorship"}}):
            with self.subTest(field=tuple(bad)[0]):
                with self.assertRaises(ValueError):
                    kit_of(record(**bad))


if __name__ == "__main__":
    unittest.main()
