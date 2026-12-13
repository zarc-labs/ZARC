# SPDX-License-Identifier: MIT
"""Regression tests for allocation provenance and the blanket review gate."""
import csv
from pathlib import Path
import shutil
import tempfile
import unittest

from engineering.tooling.architecture import gen_architecture_traceability as gen
from engineering.tooling.architecture import verify_allocation_review as gate

ROOT = Path(__file__).resolve().parents[1]

REQ_FIELDS = list(gen.INPUT_HEADERS["requirements.csv"])
RULE_FIELDS = list(gen.INPUT_HEADERS["allocation-rules.csv"])


def write(path: Path, fields, records) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def requirement(rid, text, profile="Core"):
    row = dict.fromkeys(REQ_FIELDS, "-")
    row.update(ID=rid, Scope="H0", Gate="G1", Profile=profile, Requirement=text,
               Acceptance="Inspection confirms it.", Verification_method="Inspection",
               Status="Draft", Evidence="NOT RUN")
    return row


def rule(rid, priority, family, keyword, component="CMP-001", note="documented default"):
    row = dict.fromkeys(RULE_FIELDS, "-")
    row.update(Rule_ID=rid, Priority=str(priority), Family=family, Any_Keyword=keyword,
               Capability_ID="CAP-01", Subsystem="SYS-ENG", Component_ID=component,
               Interfaces="INT-001", ADRs="ADR-0001", Disposition="COMPONENT", Note=note)
    return row


class Fixture(unittest.TestCase):
    """One keyword-bearing rule and one keyword-free rule over two requirements."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        self.reqs = [
            requirement("ZARC-TST-001", "provide a read-only workspace view."),
            requirement("ZARC-TST-002", "three paid pilots with budget and a named owner."),
        ]
        self.rules = [
            rule("R-K", 90, "ZARC-TST", "read-only workspace"),
            rule("R-B", 10, "ZARC-TST", "", component="CMP-002"),
        ]
        self.grammar = self.root / "docs/architecture/5.0.0/traceability"
        write(self.root / "docs/requirements/5.0.0/requirements.csv", REQ_FIELDS, self.reqs)
        write(self.grammar / "allocation-rules.csv", RULE_FIELDS, self.rules)
        self.winners = {r["ID"]: gen.choose_rule(self.rules, r) for r in self.reqs}
        self.artefact = [gen.allocate(r, self.winners[r["ID"]]) for r in self.reqs]
        write(gate.trace_path(self.root), gen.TRACE_HEADER, self.artefact)
        self.seed()

    def seed(self):
        records = gate.seed_plan(self.root)
        gate.write_review_records(self.root, records)
        return records

    def review_rows(self):
        with gate.review_path(self.root).open(encoding="utf-8", newline="") as stream:
            return {row["Requirement_ID"]: row for row in csv.DictReader(stream)}

    def rewrite_review(self, rid, **changes):
        rows = [dict(row) for row in self.review_rows().values()]
        for row in rows:
            if row["Requirement_ID"] == rid:
                row.update(changes)
        write(gate.review_path(self.root), gen.REVIEW_HEADER, rows)

    def rewrite_artefact(self, rid, **changes):
        rows = [dict(row) for row in self.artefact]
        for row in rows:
            if row["Requirement_ID"] == rid:
                row.update(changes)
        write(gate.trace_path(self.root), gen.TRACE_HEADER, rows)

    def sign_off(self, rid, **changes):
        defaults = dict(Review_Disposition="CONFIRMED_BY_SEMANTIC_REVIEW",
                        Reviewer="A. Reviewer", Review_Date="2026-12-13",
                        Reviewed_Basis=gate.review_basis(self.reqs[1], self.rules[1]))
        self.rewrite_review(rid, **{**defaults, **changes})


class ProvenanceTests(Fixture):
    def test_keyword_free_rule_is_classified_from_its_empty_column(self):
        self.assertFalse(gen.is_blanket(self.rules[0]))
        self.assertTrue(gen.is_blanket(self.rules[1]))
        self.assertEqual(gen.match_basis(self.rules[1]), gen.BLANKET_DEFAULT)
        self.assertEqual(gen.match_basis(self.rules[0]), gen.SEMANTIC_KEYWORD)

    def test_basis_is_not_inferred_from_the_rule_note(self):
        # Mutation: a catch-all that argues for itself in the Note stays a catch-all.
        lying = dict(self.rules[1], Note="semantic keyword match, reviewed individually")
        self.assertEqual(gen.match_basis(lying), gen.BLANKET_DEFAULT)
        self.assertEqual(gen.keyword_matches(lying, self.reqs[1]), [])

    def test_attribution_columns_record_rule_and_basis_per_requirement(self):
        semantic, blanket = self.artefact
        self.assertEqual((semantic["Allocation_Rule_ID"], semantic["Allocation_Basis"]),
                         ("R-K", gen.SEMANTIC_KEYWORD))
        self.assertEqual((blanket["Allocation_Rule_ID"], blanket["Allocation_Basis"]),
                         ("R-B", gen.BLANKET_DEFAULT))
        self.assertEqual(gen.keyword_matches(self.rules[0], self.reqs[0]), ["read-only workspace"])

    def test_attribution_changes_no_allocation_verdict(self):
        published = {
            "Capability_ID": "Capability_ID", "Subsystem": "Subsystem",
            "Component_ID": "Component_ID", "Interfaces": "Interface_IDs",
            "ADRs": "ADR_IDs", "Disposition": "Disposition",
        }
        for row in self.artefact:
            winner = self.winners[row["Requirement_ID"]]
            for rule_field, row_field in published.items():
                self.assertEqual(row[row_field], winner[rule_field])
            self.assertEqual(row["Component_ID"], winner["Component_ID"])
        self.assertEqual([r["Component_ID"] for r in self.artefact], ["CMP-001", "CMP-002"])
        self.assertEqual([r["Disposition"] for r in self.artefact], ["COMPONENT", "COMPONENT"])

    def test_identity_default_is_separated_from_family_default(self):
        wide = rule("R-W", 10, "ZARC-TST", "", component="CMP-003")
        exact = rule("R-E", 10, "ZARC-TST-002", "", component="CMP-003")
        self.assertEqual(gen.blanket_kind(wide, "ZARC-TST-002"), gen.FAMILY_DEFAULT)
        self.assertEqual(gen.blanket_kind(exact, "ZARC-TST-002"), gen.IDENTITY_DEFAULT)

    def test_seed_writes_only_unreviewed_rows_for_the_blanket_set(self):
        rows = self.review_rows()
        self.assertEqual(list(rows), ["ZARC-TST-002"])
        self.assertEqual(rows["ZARC-TST-002"]["Review_Disposition"], gen.UNREVIEWED)
        self.assertEqual(rows["ZARC-TST-002"]["Winning_Rule_ID"], "R-B")
        self.assertEqual(rows["ZARC-TST-002"]["Blanket_Kind"], gen.FAMILY_DEFAULT)
        self.assertEqual(rows["ZARC-TST-002"]["Reviewer"], "")

    def test_review_records_are_lf_only(self):
        self.seed()
        self.assertNotIn(b"\r", gate.review_path(self.root).read_bytes())


class GateTests(Fixture):
    def test_unreviewed_blanket_allocation_fails_the_gate(self):
        errors, counts = gate.check(self.root)
        self.assertEqual(counts["unreviewed"], 1)
        self.assertIn("ZARC-TST-002: blanket allocation by R-B has no "
                      "recorded review disposition (UNREVIEWED)", errors)

    def test_reviewed_row_clears_the_gate(self):
        self.sign_off("ZARC-TST-002")
        errors, counts = gate.check(self.root)
        self.assertEqual(errors, [])
        self.assertEqual(counts["unreviewed"], 0)
        self.assertEqual(counts["blanket"], 1)

    def test_missing_review_record_fails_the_gate(self):
        # Mutation: deleting the awkward row instead of reviewing it.
        write(gate.review_path(self.root), gen.REVIEW_HEADER, [])
        errors, _ = gate.check(self.root)
        self.assertIn("ZARC-TST-002: blanket allocation by R-B has no review record", errors)

    def test_absent_review_file_reports_the_whole_debt(self):
        gate.review_path(self.root).unlink()
        errors, counts = gate.check(self.root)
        self.assertEqual(len(errors), 1)
        self.assertIn("blanket-allocated requirements need a review record", errors[0])
        self.assertEqual(counts["blanket"], 1)

    def test_artefact_claiming_semantic_for_a_blanket_winner_is_detected(self):
        # Mutation: publish a catch-all as though a keyword had matched.
        self.rewrite_artefact("ZARC-TST-002", Allocation_Basis=gen.SEMANTIC_KEYWORD)
        errors, _ = gate.check(self.root)
        self.assertIn("ZARC-TST-002: artefact claims SEMANTIC_KEYWORD, "
                      "winning rule R-B is BLANKET_DEFAULT", errors)

    def test_review_record_claiming_semantic_for_a_blanket_winner_is_detected(self):
        self.rewrite_review("ZARC-TST-002", Allocation_Basis=gen.SEMANTIC_KEYWORD)
        errors, _ = gate.check(self.root)
        self.assertIn("ZARC-TST-002: record claims SEMANTIC_KEYWORD but winning rule R-B "
                      "carries no Any_Keyword (BLANKET_DEFAULT)", errors)

    def test_review_record_renaming_the_winning_rule_is_detected(self):
        self.rewrite_review("ZARC-TST-002", Winning_Rule_ID="R-K")
        errors, _ = gate.check(self.root)
        self.assertIn("ZARC-TST-002: review record names rule R-K, current winning "
                      "rule is R-B", errors)

    def test_stale_artefact_rule_is_detected(self):
        self.rewrite_artefact("ZARC-TST-002", Allocation_Rule_ID="R-K")
        errors, _ = gate.check(self.root)
        self.assertIn("ZARC-TST-002: artefact records rule R-K, rules file decides R-B", errors)

    def test_sign_off_is_invalidated_when_the_allocation_moves(self):
        self.sign_off("ZARC-TST-002")
        # Mutation: the family default now allocates a different component.
        write(self.grammar / "allocation-rules.csv", RULE_FIELDS,
              [self.rules[0], dict(self.rules[1], Component_ID="CMP-009")])
        errors, _ = gate.check(self.root)
        self.assertIn("ZARC-TST-002: sign-off is not bound to the current requirement "
                      "text and allocation; it must be re-reviewed", errors)

    def test_sign_off_requires_a_named_reviewer_and_iso_date(self):
        self.sign_off("ZARC-TST-002", Reviewer="", Review_Date="12/2026")
        errors, _ = gate.check(self.root)
        self.assertIn("ZARC-TST-002: CONFIRMED_BY_SEMANTIC_REVIEW requires a named Reviewer", errors)
        self.assertIn("ZARC-TST-002: CONFIRMED_BY_SEMANTIC_REVIEW requires an ISO Review_Date", errors)

    def test_deferral_requires_a_change_request_reference(self):
        self.sign_off("ZARC-TST-002", Review_Disposition="DEFERRED_CHANGE_REQUEST")
        errors, _ = gate.check(self.root)
        self.assertIn("ZARC-TST-002: DEFERRED_CHANGE_REQUEST requires a "
                      "Change_Request reference", errors)

    def test_unknown_disposition_is_rejected(self):
        self.sign_off("ZARC-TST-002", Review_Disposition="LOOKS_FINE")
        errors, _ = gate.check(self.root)
        self.assertIn("ZARC-TST-002: unknown Review_Disposition 'LOOKS_FINE'", errors)

    def test_record_for_a_semantic_row_is_rejected(self):
        # Mutation: padding the inventory must not read as coverage.
        rows = list(self.review_rows().values())
        write(gate.review_path(self.root), gen.REVIEW_HEADER,
              rows + [dict(rows[0], Requirement_ID="ZARC-TST-001")])
        errors, _ = gate.check(self.root)
        self.assertIn("ZARC-TST-001: review record for a requirement that is not "
                      "blanket-allocated; remove it or fix the rule", errors)

    def test_duplicate_records_are_rejected(self):
        rows = list(self.review_rows().values())
        write(gate.review_path(self.root), gen.REVIEW_HEADER, rows + rows[:1])
        errors, _ = gate.check(self.root)
        self.assertIn("ZARC-TST-002: 2 allocation review records", errors)

    def test_reseed_preserves_recorded_human_dispositions(self):
        self.sign_off("ZARC-TST-002", Change_Request="CR-010")
        self.seed()
        row = self.review_rows()["ZARC-TST-002"]
        self.assertEqual(row["Review_Disposition"], "CONFIRMED_BY_SEMANTIC_REVIEW")
        self.assertEqual(row["Reviewer"], "A. Reviewer")
        self.assertEqual(row["Change_Request"], "CR-010")
        self.assertEqual(gate.check(self.root)[0], [])

    def test_main_exit_code_and_red_banner(self):
        import contextlib
        import io
        out, err = io.StringIO(), io.StringIO()
        original = gate.ROOT
        gate.ROOT = self.root
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = gate.main([])
        finally:
            gate.ROOT = original
        self.assertEqual(code, 1)
        self.assertIn("GATE RED BY DESIGN: 1 of 1", out.getvalue() + err.getvalue())
        self.assertIn("SEMANTIC_KEYWORD (a keyword matched): 1", out.getvalue())

    def test_main_exit_code_is_zero_once_reviewed(self):
        import contextlib
        import io
        self.sign_off("ZARC-TST-002")
        out, err = io.StringIO(), io.StringIO()
        original = gate.ROOT
        gate.ROOT = self.root
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = gate.main([])
        finally:
            gate.ROOT = original
        self.assertEqual(code, 0)
        self.assertIn("PASS: every blanket-allocated requirement carries a bound "
                      "review disposition.", out.getvalue())
        self.assertIn("not acceptance", out.getvalue())


class RealCheckoutTests(unittest.TestCase):
    """Counts reconcile with the controlled rules file; the debt is on the books."""

    @classmethod
    def setUpClass(cls):
        cls.errors, cls.counts = gate.check(ROOT)
        cls.records = gate.seed_plan(ROOT)
        cls.rules = gen.read_csv(gen.RULES)
        cls.reqs = gen.read_csv(gen.REQ)
        cls.winners = {r["ID"]: gen.choose_rule(cls.rules, r) for r in cls.reqs}
        cls.blanket = sorted(rid for rid, won in cls.winners.items() if gen.is_blanket(won))

    def test_counts_reconcile_with_the_rules_file(self):
        self.assertEqual(self.counts["requirements"], len(self.reqs))
        self.assertEqual(self.counts["rules"], len(self.rules))
        self.assertEqual(self.counts["keyword_free_rules"],
                         sum(1 for r in self.rules if gen.is_blanket(r)))
        self.assertEqual(self.counts["blanket"], len(self.blanket))
        self.assertEqual(self.counts["semantic"] + self.counts["blanket"],
                         self.counts["allocated"])
        self.assertEqual(self.counts["blanket_family"] + self.counts["blanket_identity"],
                         self.counts["blanket"])
        self.assertEqual(self.counts["blanket_component"],
                         sum(1 for rid in self.blanket
                             if self.winners[rid]["Disposition"] == "COMPONENT"))

    def test_review_inventory_covers_the_blanket_set_exactly_once(self):
        rows = gate.read_rows(gate.review_path(ROOT))
        ids = [row["Requirement_ID"] for row in rows]
        self.assertEqual(sorted(ids), self.blanket)
        self.assertEqual(len(ids), self.counts["records"])

    def test_no_row_is_pre_marked_as_reviewed(self):
        rows = gate.read_rows(gate.review_path(ROOT))
        self.assertTrue(rows)
        for row in rows:
            self.assertEqual(row["Review_Disposition"], gen.UNREVIEWED)
            self.assertEqual(row["Reviewer"], "")
            self.assertEqual(row["Review_Date"], "")
        self.assertEqual(self.counts["unreviewed"], len(rows))

    def test_gate_is_red_today_and_names_every_outstanding_row(self):
        self.assertGreater(self.counts["unreviewed"], 0)
        self.assertEqual(sum(1 for e in self.errors
                             if "no recorded review disposition" in e),
                         self.counts["unreviewed"])

    def test_no_provenance_drift_between_artefact_and_rules(self):
        self.assertEqual([e for e in self.errors if "artefact" in e], [])

    def test_controlled_requirement_register_is_byte_untouched(self):
        self.assertEqual(csv_status(["docs/requirements/5.0.0"]), [],
                         "requirement register must not be modified")

    def test_seed_plan_is_idempotent_and_matches_the_published_inventory(self):
        again = gate.seed_plan(ROOT)
        self.assertEqual([r["Requirement_ID"] for r in again], self.blanket)
        self.assertEqual(again, [
            {k: row[k] for k in gen.REVIEW_HEADER}
            for row in gate.read_rows(gate.review_path(ROOT))])

    def test_headline_example_is_attributed_to_a_keyword_free_rule(self):
        won = self.winners.get("ZARC-ADP-001")
        self.assertIsNotNone(won)
        self.assertTrue(gen.is_blanket(won), "expected a keyword-free winner")
        self.assertEqual(gen.match_basis(won), gen.BLANKET_DEFAULT)


def csv_status(paths):
    import subprocess
    result = subprocess.run(["git", "status", "--porcelain", "--", *paths],
                            cwd=ROOT, capture_output=True, text=True)
    return [line for line in result.stdout.splitlines() if line.strip()]


class ReportTests(unittest.TestCase):
    def test_report_separates_semantic_and_blanket_counts(self):
        rows, cl_rows, stats = gen.build()
        text = gen.render_report(stats)
        self.assertIn("## Allocation provenance", text)
        self.assertIn(f"| SEMANTIC_KEYWORD | {stats['rows'] - stats['blanket_rows']} |", text)
        self.assertIn(f"| BLANKET_DEFAULT | {stats['blanket_rows']} |", text)
        self.assertIn("row is **not** evidence that the allocation matches", text)
        self.assertEqual(stats["blanket_rows"],
                         sum(1 for r in rows if r["Allocation_Basis"] == gen.BLANKET_DEFAULT))
        self.assertIn("Catch-all rules that decided an allocation", text)
        self.assertIn("| R-206 | ZARC-ADP | 1 |", text)

    def test_basis_summary_line_reports_both_classes(self):
        _, _, stats = gen.build()
        line = gen.render_basis_summary(stats)
        self.assertIn(f"semantic {stats['rows'] - stats['blanket_rows']}", line)
        self.assertIn(f"blanket catch-all {stats['blanket_rows']}", line)


if __name__ == "__main__":
    unittest.main()
