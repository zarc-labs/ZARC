# SPDX-License-Identifier: Apache-2.0
"""The Z-WP14 registers cannot rot silently, and they cannot quietly become a measurement.

`docs/governance/oaif6-performance-budget-register-2026-12-28.json` says which performance obligation
has a harness, which class of oracle backs it, whether a budget instance exists and whether a hosted
command runs it. `docs/governance/oaif6-numerical-quality-ledger-2026-12-28.json` grades every numeric
expectation in the repository by whether that expectation is independent of the code it checks. Both
records are worthless the moment they stop matching the checkout, and both are dangerous the moment
someone edits a token to make an obligation look met. So each half of this suite does a different job:

  * the binding half re-derives every claim from tracked source. Every `path:line` anchor must still
    resolve, and for a Python file it must still fall on a non-blank line that belongs to a parsed
    construct or a whole-line comment. That is an AST test, not a string match, and it is a *positional*
    guarantee: it catches the blank or comment-only scar a moved definition leaves behind, and — with the
    unparseable module folded in — it cannot be satisfied by a file that stopped being code. It does NOT
    prove the line still contains the construct the register's note describes; a rewrite that keeps code
    on the same line passes, and so does a docstring, because a docstring lies inside its statement's
    span. That limit is asserted below rather than glossed, and it is why every quoted hosted command is
    additionally required to sit ON its cited line, so a deleted or renumbered workflow step is a finding
    rather than a stale claim. Every summary count must reproduce from the rows it summarizes; the
    register author's arithmetic is not evidence.
  * the ceiling half proves the records fail closed. A row may not be raised to MEASURED, LIMIT_BOUND
    or QUALIFIED, an execution token may not become a result, an approval token may not become an
    owner approval, a budget instance may not be claimed, a self-consistency oracle may not be listed
    as gate-capable, and an applied workflow step may not be recorded here at all.

Nothing in this file executes a benchmark, compiles anything, imports a subject under test or produces
a number about performance. The mutation controls perturb an in-memory copy of the document; they never
rewrite the committed register, so the suite leaves the tree clean by construction.

What a pass does not claim: no obligation was met, no budget was bound, no measurement was taken, no
acceptance occurred, and no row was reviewed by a human.
"""
from __future__ import annotations

import copy
import hashlib
import io
from pathlib import Path
import tempfile
import unittest

from engineering.tooling.evidence.wp14_register_binding import (
    MAX_DOCUMENT_BYTES, NUMERICAL_REL, PERFORMANCE_REL, ROOT, TIER_FORBIDDEN_THIS_WAVE,
    bind_numerical, bind_performance, check_anchor, check_step, load_document, verify,
)


def performance_rows(document: dict, row_id: str) -> dict:
    return next(row for row in document["rows"] if row["id"] == row_id)


def load_performance() -> dict:
    return load_document(ROOT / PERFORMANCE_REL)


def load_numerical() -> dict:
    return load_document(ROOT / NUMERICAL_REL)


def mutated(document: dict, row_id: str, **changes) -> dict:
    """A deep copy of the register with one row edited; the committed file is never touched."""
    clone = copy.deepcopy(document)
    row = performance_rows(clone, row_id)
    for key, value in changes.items():
        if value is None:
            row.pop(key, None)
        else:
            row[key] = value
    return clone


class RegistersBindToTheCheckout(unittest.TestCase):
    """The strong assertion: the committed records still describe this revision."""

    def test_performance_register_binds_without_findings(self):
        self.assertEqual(bind_performance(load_performance()), [])

    def test_numerical_ledger_binds_without_findings(self):
        self.assertEqual(bind_numerical(load_numerical()), [])

    def test_verify_reports_consistency_and_refuses_to_measure_anything(self):
        report = verify()
        self.assertEqual(report["binding_verdict"], "CONSISTENT_WITH_CHECKOUT")
        self.assertEqual(report["registers"]["performance"]["rows"], 28)
        self.assertEqual(report["registers"]["numerical"]["rows"], 11)
        self.assertEqual(report["budget_verdict"], "NOT ASSESSED")
        self.assertEqual(report["measurement"], "NOT RUN")
        self.assertEqual(report["independent_review"], "NOT RUN")
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["review_status"], "NOT_RECORDED")
        self.assertEqual(report["performed"], {"registers_read": 2, "anchors_resolved": True,
                                              "sources_executed": 0, "benchmarks_run": 0,
                                              "figures_produced": 0})

    def test_the_ceiling_law_names_every_tier_this_wave_may_not_claim(self):
        document = load_performance()
        # A forbidden tier has to be in the vocabulary: otherwise a row could "not use" a tier that was
        # never defined and the ceiling would police nothing.
        self.assertTrue(set(TIER_FORBIDDEN_THIS_WAVE) <= set(document["tier_vocabulary"]))
        for tier in TIER_FORBIDDEN_THIS_WAVE:
            self.assertIn(tier, document["tier_ceiling_law"])
        # And the record must say out loud that it holds no measurement.
        self.assertEqual(document["summary"]["rows_with_a_budget_instance"], 0)
        self.assertTrue(document["budget_instance_probe"]["claim"].lower().startswith("no committed"))

    def test_no_row_claimed_in_an_earlier_draft_survived_unexamined(self):
        document = load_performance()
        # A census that finds nothing to correct did not look hard enough; this register was wrong
        # twice during authoring and each correction is recorded rather than silently rewritten.
        self.assertTrue(document["measured_hosted_wiring"]["correction_record"])
        self.assertIn("perf|bench|numerical|tolerance|harness",
                      document["measured_hosted_wiring"]["correction_record"])


class AnchorBinding(unittest.TestCase):
    def test_a_harness_path_that_stopped_existing_is_a_finding(self):
        document = mutated(load_performance(), "NFR-003",
                           harness=[{"path": "src/engineering/platform/moved_away.py",
                                     "anchor": "1", "note": "relocated"}])
        findings = bind_performance(document)
        self.assertTrue(any("absent" in text for text in findings), findings)

    def test_an_anchor_beyond_the_end_of_a_file_is_a_finding(self):
        document = mutated(load_performance(), "NFR-003",
                           harness=[{"path": "src/engineering/platform/resource_high_water.py",
                                     "anchor": "999999", "note": "past the end"}])
        self.assertTrue(any("exceeds" in text for text in bind_performance(document)))

    def test_a_non_numeric_anchor_is_a_finding(self):
        document = mutated(load_performance(), "NFR-003",
                           harness=[{"path": "src/engineering/platform/resource_high_water.py",
                                     "anchor": "somewhere near the top", "note": "vague"}])
        self.assertTrue(any("not a positive" in text for text in bind_performance(document)))

    def test_a_blank_anchor_line_is_a_finding(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "subject.py").write_text("def one():\n    return 1\n\n\nx = 2\n", encoding="utf-8")
            self.assertIn("is blank", check_anchor(root, "subject.py", "3"))
            self.assertIsNone(check_anchor(root, "subject.py", "2"))
            self.assertIsNone(check_anchor(root, "subject.py", "5"))

    def test_an_anchor_is_positional_and_says_only_that(self):
        """The known limit of the AST rule, asserted so nobody reads it as a semantic check.

        A docstring line sits inside its statement's span, so an anchor there resolves; a rewrite that
        leaves different code on the same line resolves too. The binder does not claim to catch either
        case through anchors. What it does catch is the scar a moved construct leaves: a line that is
        blank, off the end, or outside every construct of a module that no longer parses.
        """
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "subject.py").write_text('def widget():\n    """Widget was here."""\n    return 1\n',
                                             encoding="utf-8")
            self.assertIsNone(check_anchor(root, "subject.py", "2"))
            (root / "subject.py").write_text('x = """moved away"""\n\n', encoding="utf-8")
            self.assertIn("is blank", check_anchor(root, "subject.py", "2"))

    def test_a_python_anchored_to_a_comment_line_is_accepted(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "subject.py").write_text("# SPDX-License-Identifier: Apache-2.0\nx = 1\n",
                                             encoding="utf-8")
            self.assertIsNone(check_anchor(root, "subject.py", "1"))

    def test_an_unparseable_module_cannot_satisfy_any_anchor(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "subject.py").write_text("def broken(:\n    pass\n", encoding="utf-8")
            self.assertIn("not inside any parsed construct",
                          check_anchor(root, "subject.py", "2"))


class HostedStepBinding(unittest.TestCase):
    def test_a_step_quoting_a_command_that_is_not_on_its_line_is_a_finding(self):
        document = load_performance()
        clone = copy.deepcopy(document)
        clone["measured_hosted_wiring"]["named_in_workflows"][0]["text"] = "tests.platform.gone"
        self.assertTrue(any("not on line" in text for text in bind_performance(clone)))

    def test_a_step_renumbered_by_one_line_is_caught_where_the_text_moved(self):
        clone = copy.deepcopy(load_performance())
        step = clone["measured_hosted_wiring"]["named_in_workflows"][0]
        # The recorded suite really is run at native-review.yml:194 (the step header sits on 193, the
        # line one above, after the CAN FD fixture provisioning moved this block down two lines on
        # 2026-12-30); pointing the same text one line up lands on that `- name:` header, which is
        # exactly the drift a bare path:line check misses.
        step["citation"] = ".github/workflows/native-review.yml:193"
        findings = bind_performance(clone)
        self.assertTrue(any("not on line 193" in text for text in findings), findings)

    def test_the_discovery_root_must_still_be_the_aggregate_campaign(self):
        clone = copy.deepcopy(load_performance())
        clone["measured_hosted_wiring"]["discovery_root"]["text"] = "pytest tests"
        findings = bind_performance(clone)
        self.assertTrue(any("discovery_root" in text and "not on line" in text for text in findings),
                        findings)

    def test_a_suite_recorded_as_orphaned_may_not_actually_be_hosted(self):
        clone = copy.deepcopy(load_performance())
        clone["measured_hosted_wiring"]["not_named_anywhere"].append(
            "tests.platform.test_resource_high_water")
        findings = bind_performance(clone)
        self.assertTrue(any("IS referenced" in text for text in findings), findings)

    def test_a_proposed_workflow_step_may_not_be_marked_applied_here(self):
        clone = copy.deepcopy(load_performance())
        clone["hosted_evidence_slots"]["proposed_steps"][0]["applied"] = True
        self.assertTrue(any("orchestrator-owned" in text for text in bind_performance(clone)))

    def test_a_applied_state_annotation_breaks_the_unapplied_ceiling(self):
        clone = copy.deepcopy(load_performance())
        clone["hosted_evidence_slots"]["state"] = "APPLIED IN CI"
        self.assertTrue(any("UNAPPLIED" in text for text in bind_performance(clone)))

    def test_check_step_reports_a_missing_file(self):
        findings = check_step(ROOT, {"citation": "docs/does-not-exist.md:1", "text": "anything"},
                              "probe")
        self.assertTrue(findings and "absent" in findings[0], findings)


class TierCeilingLaw(unittest.TestCase):
    def setUp(self):
        self.document = load_performance()

    def test_a_lane_may_not_assert_a_measured_tier(self):
        findings = bind_performance(mutated(self.document, "NFR-004", evidence_tier="MEASURED"))
        self.assertTrue(any("may not be asserted by a lane" in text for text in findings), findings)

    def test_a_lane_may_not_assert_a_bound_budget_tier(self):
        findings = bind_performance(mutated(self.document, "NFR-004", evidence_tier="LIMIT_BOUND"))
        self.assertTrue(any("LIMIT_BOUND" in text for text in findings), findings)

    def test_a_lane_may_not_assert_a_qualified_tier(self):
        findings = bind_performance(mutated(self.document, "NFR-003", evidence_tier="QUALIFIED"))
        self.assertTrue(any("QUALIFIED" in text for text in findings), findings)

    def test_claiming_a_budget_instance_below_the_ceiling_is_refused(self):
        findings = bind_performance(mutated(self.document, "NFR-004",
                                           budget_instance="docs/governance/host-budget.json"))
        self.assertTrue(any("budget" in text for text in findings), findings)

    def test_an_execution_token_that_stops_being_fail_closed_is_refused(self):
        for value in ("EXECUTED", "PASS", "2026-12-28 run 52351311692", "NOT MEASURED", ""):
            with self.subTest(value=value):
                findings = bind_performance(mutated(self.document, "NFR-004", execution=value))
                self.assertTrue(any("execution field" in text for text in findings), findings)

    def test_an_approval_token_may_not_become_an_owner_approval(self):
        for value in ("APPROVED", "OWNER APPROVED", "NOT RUN"):
            with self.subTest(value=value):
                findings = bind_performance(mutated(self.document, "NFR-004", approval=value))
                self.assertTrue(any("approval field" in text for text in findings), findings)

    def test_an_empty_harness_list_must_carry_the_absent_tier(self):
        # NFR-008 already is an honest ABSENT row, so it cannot show a violation; stripping the harness
        # from a hosted row is the mutation that must not read as "still HARNESS_HOSTED".
        findings = bind_performance(mutated(self.document, "NFR-004", harness=[],
                                          harness_basis="NONE"))
        self.assertTrue(any("must be ABSENT" in text for text in findings), findings)
        # The converse: an ABSENT row may not keep basis NONE while claiming a harness was read.
        findings = bind_performance(mutated(self.document, "NFR-008", harness_basis="READ_AT_25f245e4"))
        self.assertTrue(any("empty harness list" in text for text in findings), findings)

    def test_a_harness_may_not_be_cited_with_a_none_basis(self):
        findings = bind_performance(mutated(self.document, "NFR-004", harness_basis="NONE"))
        self.assertTrue(any("harness_basis" in text for text in findings), findings)

    def test_vocabularies_are_closed_sets(self):
        for change in ({"evidence_tier": "PRETTY_GOOD"}, {"oracle_class": "VIBES"},
                       {"limit_class": "GUIDANCE"}, {"harness_basis": "GUessed"}):
            with self.subTest(change=change):
                findings = bind_performance(mutated(self.document, "NFR-004", **change))
                self.assertTrue(findings, change)

    def test_row_shape_is_exact(self):
        document = self.document
        base = bind_performance(document)
        self.assertEqual(base, [])
        self.assertTrue(bind_performance(mutated(document, "NFR-004", measured_ns=120)))
        self.assertTrue(bind_performance(mutated(document, "NFR-004", oracle_class=None)))

    def test_summary_must_reproduce_from_the_rows(self):
        clone = copy.deepcopy(load_performance())
        clone["summary"]["rows"] = 99
        self.assertTrue(any("summary.rows" in text for text in bind_performance(clone)))
        clone = copy.deepcopy(load_performance())
        clone["summary"]["by_tier"]["ABSENT"] = 40
        self.assertTrue(any("does not reproduce" in text for text in bind_performance(clone)))
        clone = copy.deepcopy(load_performance())
        clone["summary"]["by_tier"]["SOMETHING_NEW"] = 1
        self.assertTrue(any("outside the vocabulary" in text for text in bind_performance(clone)))
        clone = copy.deepcopy(load_performance())
        clone["summary"]["rows_with_any_hosted_command"] = 17
        self.assertTrue(any("rows_with_any_hosted_command" in text for text in bind_performance(clone)))

    def test_the_budget_absence_claim_is_self_policing(self):
        clone = copy.deepcopy(load_performance())
        for row in clone["rows"]:
            row["budget_instance"] = "docs/governance/some-budget.json"
            row["evidence_tier"] = "LIMIT_BOUND"
            row["hosted_command"] = None
        clone["summary"] = None
        findings = bind_performance(clone)
        self.assertTrue(any("probe is stale" in text for text in findings), findings)

    def test_undeclared_top_level_field_is_refused(self):
        clone = copy.deepcopy(load_performance())
        clone["measured_median_ns"] = 812.4
        self.assertTrue(any("undeclared top-level" in text for text in bind_performance(clone)))

    def test_missing_top_level_field_is_refused(self):
        clone = copy.deepcopy(load_performance())
        clone.pop("tier_ceiling_law")
        self.assertTrue(any("missing top-level" in text for text in bind_performance(clone)))

    def test_duplicate_obligation_ids_are_refused(self):
        clone = copy.deepcopy(load_performance())
        clone["rows"][1]["id"] = clone["rows"][0]["id"]
        self.assertTrue(any("duplicate obligation id" in text for text in bind_performance(clone)))


class NumericalGrading(unittest.TestCase):
    def setUp(self):
        self.document = load_numerical()

    def test_a_self_consistency_row_may_not_be_listed_as_gate_capable(self):
        clone = copy.deepcopy(self.document)
        clone["coverage_check"]["rows_that_could_justify_a_gate_today"].append("NUM-04")
        findings = bind_numerical(clone)
        self.assertTrue(any("may not back a gate" in text for text in findings), findings)

    def test_a_self_consistency_row_must_be_flagged_as_unable_to_back_a_gate(self):
        clone = copy.deepcopy(self.document)
        clone["coverage_check"]["rows_that_may_not_back_a_gate_without_repair"] = ["NUM-05"]
        findings = bind_numerical(clone)
        self.assertTrue(any("unable to back a gate" in text for text in findings), findings)

    def test_a_self_consistency_row_without_a_named_defect_is_refused(self):
        clone = copy.deepcopy(self.document)
        for row in clone["rows"]:
            if row["id"] == "NUM-04":
                row.pop("defect")
        findings = bind_numerical(clone)
        self.assertTrue(any("without a" in text and "path:line" in text for text in findings), findings)

    def test_a_defect_anchor_must_still_resolve(self):
        clone = copy.deepcopy(self.document)
        for row in clone["rows"]:
            if row["id"] == "NUM-04":
                row["defect"]["path"] = "src/engineering/platform/no_longer_here.py:10"
        findings = bind_numerical(clone)
        self.assertTrue(any("absent" in text for text in findings), findings)

    def test_grade_counts_must_reproduce(self):
        clone = copy.deepcopy(self.document)
        clone["coverage_check"]["by_grade"]["A_INDEPENDENT"] = 9
        self.assertTrue(any("does not reproduce" in text for text in bind_numerical(clone)))
        clone = copy.deepcopy(self.document)
        clone["coverage_check"]["graded_rows"] = 3
        self.assertTrue(any("graded_rows" in text for text in bind_numerical(clone)))

    def test_gate_capable_list_must_name_real_rows(self):
        clone = copy.deepcopy(self.document)
        clone["coverage_check"]["rows_that_could_justify_a_gate_today"].append("NUM-99")
        self.assertTrue(any("unknown row" in text for text in bind_numerical(clone)))

    def test_path_only_anchor_is_reserved_for_an_unprobed_row(self):
        clone = copy.deepcopy(self.document)
        for row in clone["rows"]:
            if row["id"] == "NUM-09":
                row["grade"] = "A_INDEPENDENT"
        findings = bind_numerical(clone)
        self.assertTrue(any("reserved" in text for text in findings), findings)

    def test_an_invented_grade_is_refused(self):
        clone = copy.deepcopy(self.document)
        for row in clone["rows"]:
            if row["id"] == "NUM-02":
                row["grade"] = "A_BASIS"
        self.assertTrue(any("undefined" in text for text in bind_numerical(clone)))

    def test_execution_and_acceptance_tokens_must_stay_fail_closed(self):
        for field in ("execution", "acceptance"):
            clone = copy.deepcopy(self.document)
            for row in clone["rows"]:
                if row["id"] == "NUM-01":
                    row[field] = "MEASURED 10066 vectors"
            with self.subTest(field=field):
                self.assertTrue(any(field in text for text in bind_numerical(clone)))

    def test_the_installed_versus_checkout_premise_is_re_derived_not_assumed(self):
        """The premise lives in pyproject.toml, so the binder reads it on every campaign."""
        clone = copy.deepcopy(self.document)
        self.assertEqual(bind_numerical(clone, ROOT), [])
        with tempfile.TemporaryDirectory() as temporary:
            findings = bind_numerical(clone, Path(temporary))
            self.assertTrue(any("packaging premise" in text for text in findings), findings)
            self.assertTrue(any("placement record" in text for text in findings), findings)

    def test_row_shape_is_exact(self):
        clone = copy.deepcopy(self.document)
        for row in clone["rows"]:
            if row["id"] == "NUM-01":
                row["observed_pass_rate"] = 1.0
        self.assertTrue(any("undeclared row fields" in text for text in bind_numerical(clone)))
        clone = copy.deepcopy(self.document)
        for row in clone["rows"]:
            if row["id"] == "NUM-01":
                row.pop("grade")
        self.assertTrue(any("missing row fields" in text for text in bind_numerical(clone)))

    def test_a_ledger_without_a_positive_control_is_refused(self):
        clone = copy.deepcopy(self.document)
        clone["positive_controls"] = []
        self.assertTrue(any("positive control" in text for text in bind_numerical(clone)))


class TotalDocumentLoading(unittest.TestCase):
    """The loader is the first line of defence: a register must not be able to shadow its own claims."""

    def _write(self, root: Path, text: str) -> Path:
        path = root / "register.json"
        path.write_text(text, encoding="utf-8")
        return path

    def test_a_repeated_key_cannot_shadow_a_field(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = self._write(Path(temporary), '{"evidence_tier": "HARNESS_BUILT", '
                                                '"evidence_tier": "MEASURED"}')
            with self.assertRaises(ValueError):
                load_document(path)

    def test_a_nonfinite_number_is_refused_rather_than_digested(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = self._write(Path(temporary), '{"max_median_ns": NaN}')
            with self.assertRaises(ValueError):
                load_document(path)
            path = self._write(Path(temporary), '{"max_median_ns": Infinity}')
            with self.assertRaises(ValueError):
                load_document(path)

    def test_a_digest_pin_is_honoured_and_a_mismatch_is_fatal(self):
        with io.open(ROOT / PERFORMANCE_REL, "rb") as handle:
            raw = handle.read()
        pin = hashlib.sha256(raw).hexdigest()
        self.assertEqual(load_document(ROOT / PERFORMANCE_REL, expected_sha256=pin)["schema"],
                         "zarc.oaif6-performance-budget-register/1")
        with self.assertRaises(ValueError):
            load_document(ROOT / PERFORMANCE_REL, expected_sha256="0" * 64)
        with self.assertRaises(ValueError):
            load_document(ROOT / PERFORMANCE_REL, expected_sha256="not-a-digest")

    def test_an_oversized_or_empty_document_is_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with self.assertRaises(ValueError):
                load_document(self._write(root, ""))
            path = root / "big.json"
            path.write_bytes(b'{"a": ' + b"1" * (MAX_DOCUMENT_BYTES + 1) + b"}")
            with self.assertRaises(ValueError):
                load_document(path)

    def test_a_top_level_array_is_not_a_register(self):
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(ValueError):
                load_document(self._write(Path(temporary), "[1, 2, 3]"))

    def test_the_committed_paths_are_where_the_binder_thinks_they_are(self):
        self.assertTrue((ROOT / PERFORMANCE_REL).is_file())
        self.assertTrue((ROOT / NUMERICAL_REL).is_file())


if __name__ == "__main__":
    unittest.main()
