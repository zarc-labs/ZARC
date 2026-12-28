# SPDX-License-Identifier: Apache-2.0
"""The disposition half of the corpus recount: what ZARC actually executed, and who says so.

`docs/governance/oaif5-reference-corpus-census-2026-12-28.json` marks every case of the pinned OAIF
5.0.0 reference corpus PRODUCT-EXECUTED, UPSTREAM-ONLY-GOVERNANCE, UNSUPPORTED or NOT-APPLICABLE. The
mandate's rule behind those labels is blunt: an upstream validator pass is never product evidence, so a
row that claims the label owes the file:line of a ZARC test that executes it.

These tests enforce that rule a second time, independently of the tool, and then break it in a scratch
copy to prove the enforcement is real: an evidence list that is missing, empty, pointed at a path that
does not exist, or pointed at a blank line must all be rejected. Nothing here upgrades an upstream
verdict into a ZARC claim; the majority of the corpus is deliberately recorded as NOT executed by this
product, which is the honest reading of a candidate release under `CANDIDATE_INTEGRATION`.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from engineering.tooling.verification import oaif5_corpus_census as census  # noqa: E402

RECORD = REPO / census.RECORD_REL
CONTRACT = REPO / census.CONTRACT_REL

#: The families whose cases ZARC product code consumes one by one. Anything else claiming a
#: PRODUCT-EXECUTED row would be claiming an execution this repository cannot show.
PRODUCT_PER_CASE_FAMILIES = {"canonicalization_vectors", "projection_cases", "binding_catalog_entries",
                             "binding_projection_rows", "evolution_cases"}

#: Per-family splits, re-derived from the bytes by `tests/test_corpus_recount.py` and restated here so a
#: silent reclassification of a case into "product evidence" has to move a number in this file too.
EXPECTED_SPLIT = {
    "canonicalization_vectors": {"PRODUCT-EXECUTED": 35},
    "semantic_cases": {"UPSTREAM-ONLY-GOVERNANCE": 31, "UNSUPPORTED": 7},
    "evolution_cases": {"PRODUCT-EXECUTED": 7},
    "projection_cases": {"PRODUCT-EXECUTED": 6, "UNSUPPORTED": 51},
    "extension_rule_cases": {"UPSTREAM-ONLY-GOVERNANCE": 18, "NOT-APPLICABLE": 6},
    "binding_catalog_entries": {"PRODUCT-EXECUTED": 1, "UNSUPPORTED": 14},
    "binding_projection_rows": {"PRODUCT-EXECUTED": 2, "UNSUPPORTED": 23},
}


#: Phrases a reason must contain to earn its label. These are the record's own language, restated here
#: so a reason that is rewritten into a bare assertion trips a test instead of quietly reading as fact.
UPSTREAM_WORDS = ("product evidence", "replay", "No ZARC reader", "Nothing under src/")
UNSUPPORTED_WORDS = ("No ZARC", "no ZARC", "carries no", "projects no", "names only", "nothing under src/")


def _lines(rel: str) -> list[str]:
    return (REPO / rel).read_text(encoding="utf-8").splitlines()


def _enclosing_test(lines: list[str], idx: int) -> str | None:
    """The nearest `def test_` above `idx`, crossing a nested helper but stopping at module scope."""
    for i in range(idx, -1, -1):
        if re.match(r"^ {4}(?:async )?def test_\w+", lines[i]):
            return lines[i].strip()
        if re.match(r"^(?:class |def |@|[A-Za-z_])", lines[i]):
            return None
    return None


def _locator_problems(rows: list[dict], key: str) -> list[str]:
    """An independent reading of the locator rule; the census checks this too, and both must agree."""
    problems: list[str] = []
    for row in rows:
        label = f"{row.get('family')}#{row.get('id')}"
        if key not in row:
            continue
        for item in row[key]:
            rel, line = str(item.get("path", "")), item.get("line")
            if not (REPO / rel).is_file():
                problems.append(f"{label}: {key} path {rel!r} is not in the tree")
                continue
            if not rel.startswith(("tests/", "src/")):
                problems.append(f"{label}: {key} {rel!r} is neither a test nor product source")
            if not isinstance(line, int) or not 1 <= line <= len(_lines(rel)):
                problems.append(f"{label}: {key} {rel}:{line} is not a line of that file")
            elif not _lines(rel)[line - 1].strip():
                problems.append(f"{label}: {key} {rel}:{line} is a blank line")
            elif key == "evidence" and rel.startswith("tests/") and rel.endswith(".py") \
                    and not _enclosing_test(_lines(rel), line - 1):
                # `locators` may honestly name a module-level constant; `evidence` claims an act that
                # runs, so it has to sit inside a test method. Measured 2026-12-28: all 115 tests/
                # evidence cites satisfy this, and a +7-line edit in a cited suite moves one without
                # tripping the blank-line rule the census shares with this reading.
                problems.append(f"{label}: evidence {rel}:{line} is outside any test method, so it "
                                "names no executed act")
        if key == "evidence" and "evidence" in row:
            paths = [str(item.get("path", "")) for item in row["evidence"]]
            if not any(path.startswith("tests/") for path in paths):
                problems.append(f"{label}: PRODUCT-EXECUTED with no tests/ line among its evidence")
    return problems


class DispositionCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.record = json.loads(RECORD.read_text(encoding="utf-8"))
        cls.live = census.census(REPO)
        cls.rows = cls.record["cases"]
        cls.by_key = {(row["family"], row["id"]): row for row in cls.rows}

    @staticmethod
    def _split(rows: list[dict], *, by_family: bool) -> dict[str, int]:
        counts: dict[str, int] = {}
        for row in rows:
            key = row["family"] if by_family else row["disposition"]
            counts[key] = counts.get(key, 0) + 1
        return counts

    def test_every_counted_case_has_exactly_one_row(self) -> None:
        expected = {(fid, case) for fid, family in self.live["families"].items()
                    if family["granularity"] == "per-case" and family["status"] == "COUNTED"
                    for case in family["cases"]}
        self.assertEqual(sorted(expected), sorted(self.by_key))
        self.assertEqual(len(self.rows), len(self.by_key), "a (family, id) pair is recorded twice")

    def test_inventory_families_take_no_per_case_rows(self) -> None:
        inventories = {fid for fid, family in self.live["families"].items()
                       if family["granularity"] == "family"}
        self.assertIn("enforcement_clause_rows", inventories)
        self.assertIn("artifact_status_rows", inventories)
        self.assertEqual(set(), {key for key in self.by_key if key[0] in inventories})
        for family_id in sorted(inventories):
            with self.subTest(family=family_id):
                family = self.record["families"][family_id]
                if family["status"] == "UNINSPECTABLE":
                    continue
                self.assertIn(family["disposition"], census.DISPOSITIONS)
                self.assertTrue(str(family["disposition_reason"]).strip(),
                                f"{family_id} records a family disposition with no reason")

    def test_the_vocabulary_is_closed_and_every_row_explains_itself(self) -> None:
        for row in self.rows:
            with self.subTest(row=f"{row['family']}#{row['id']}"):
                self.assertIn(row["disposition"], census.DISPOSITIONS)
                self.assertTrue(str(row.get("reason", "")).strip(),
                                "a disposition with no reason is a guess")

    def test_the_splits_are_the_recorded_ones(self) -> None:
        for family_id, want in EXPECTED_SPLIT.items():
            rows = [row for row in self.rows if row["family"] == family_id]
            self.assertEqual(want, self._split(rows, by_family=False), f"{family_id} reclassified")
            self.assertEqual(self.live["families"][family_id]["count"], len(rows))

    def test_the_product_executed_total_matches_the_recorded_total(self) -> None:
        executed = [row for row in self.rows if row["disposition"] == "PRODUCT-EXECUTED"]
        self.assertEqual(self.record["totals"]["by_disposition"]["PRODUCT-EXECUTED"], len(executed))
        self.assertEqual(51, len(executed))
        self.assertEqual(PRODUCT_PER_CASE_FAMILIES, {row["family"] for row in executed},
                         "a family that was never shown to execute anything now claims product rows")

    def test_only_product_executed_rows_carry_evidence(self) -> None:
        for row in self.rows:
            if row["disposition"] != "PRODUCT-EXECUTED":
                self.assertNotIn("evidence", row,
                                 f"{row['family']}#{row['id']} is {row['disposition']} yet still carries "
                                 "an evidence list; that field means product execution")

    def test_every_evidence_and_locator_line_resolves_in_this_tree(self) -> None:
        rows = [dict(row, family=row["family"], id=row["id"]) for row in self.rows]
        families = [dict(record_family, family=fid, id="(family)")
                    for fid, record_family in self.record["families"].items()]
        self.assertEqual([], _locator_problems(rows, "evidence"))
        self.assertEqual([], _locator_problems(rows, "locators"))
        self.assertEqual([], _locator_problems(families, "locators"))
        for family_id, record_family in self.record["families"].items():
            if record_family.get("disposition") == "PRODUCT-EXECUTED":
                self.assertEqual([], _locator_problems([dict(record_family, family=family_id,
                                                             id="(family)")], "evidence"))
            subset = record_family.get("product_consumed_subset")
            if subset is not None:
                self.assertEqual([], _locator_problems([dict(subset, family=family_id,
                                                             id="(subset)")], "evidence"))

    def test_an_evidence_locator_may_not_name_a_module_level_constant(self) -> None:
        """The new limb has a positive control on the exact line the other field cites legitimately."""
        probe = [{"family": "evolution_cases", "id": "EV-3",
                  "evidence": [{"path": "tests/test_oaif_canonical_core.py", "line": 108}],
                  "locators": [{"path": "tests/test_oaif_canonical_core.py", "line": 108}]}]
        self.assertEqual([], _locator_problems(probe, "locators"),
                         "locators is the field that may name a module-level constant")
        self.assertEqual(1, len([p for p in _locator_problems(probe, "evidence")
                                 if "outside any test method" in p]),
                         "evidence lost its enclosing-method law; the blank-line rule alone would "
                         "have let a shifted locator keep its shape and name no act")

    def test_the_evolution_product_claim_is_recomputed_from_the_pinned_bytes(self) -> None:
        """Row g is PRODUCT-EXECUTED since the classifier landed, so the claim is re-derived here.

        Reading a disposition off the register would make this file a copy of the thing it audits. The
        published expectations come from the digest-pinned corpus, the entry point comes from source,
        and if either stops existing the seven rows lose their product claim in this test too.
        """
        cases = json.loads((CONTRACT / "conformance" / "evolution-cases.json").read_text(encoding="utf-8"))
        published = {str(case["id"]): case for case in cases}
        self.assertEqual(sorted(published), ["EV-1", "EV-2", "EV-3", "EV-4", "EV-5", "EV-6", "EV-7"],
                         "the pinned corpus stopped carrying the seven cases this split asserts")
        module = REPO / "src/engineering/integration/oaif/evolution.py"
        self.assertTrue(module.is_file(), "the census claims product execution of the evolution corpus "
                                          "while the module that decides it does not exist")
        source = module.read_text(encoding="utf-8")
        for entry in ("def classify(", "def classify_declarations(", "def run_pinned_cases("):
            self.assertIn(entry, source, f"the product entry point no longer defines {entry}")
        self.assertIn("NOT_ASSESSED", source, "the product record stopped withholding an "
                                             "interoperability verdict")
        for ident, case in sorted(published.items()):
            row = self.by_key[("evolution_cases", ident)]
            with self.subTest(case=ident):
                self.assertEqual("PRODUCT-EXECUTED", row["disposition"])
                self.assertIn(repr(case["result"]), row["reason"],
                              "the reason no longer quotes the class the corpus publishes")
                self.assertIn(repr(case["changes"]), row["reason"],
                              "the reason no longer quotes the change list the corpus publishes")
                paths = [item["path"] for item in row["evidence"]]
                self.assertIn("src/engineering/integration/oaif/evolution.py", paths,
                              "a product claim that does not name the product entry point")
                self.assertTrue(any(path == "tests/test_wp04_evolution.py" for path in paths),
                                "the runner that re-hashes the corpus before reading an expectation "
                                "must appear in the evidence")

    def test_the_record_keeps_the_superseded_reason_it_replaced(self) -> None:
        """A re-grade that deletes its own past cannot be audited, so the prior text stays readable."""
        family = self.record["families"]["evolution_cases"]
        prior = family.get("disposition_reason_superseded_2026_12_28", "")
        self.assertIn("exists nowhere under src/", prior,
                      "the superseded reason was rewritten rather than kept as a dated sibling")
        self.assertIn("PRODUCT-EXECUTED", family["disposition_reason"])
        moved = [row for row in self.rows if row["family"] == "evolution_cases"]
        self.assertTrue(all("reason_superseded_2026_12_28" in row for row in moved),
                        "seven rows changed disposition with no preserved history")
        reclass = self.record["reclassification_2026_12_28"]
        self.assertEqual(sorted(row["id"] for row in moved), sorted(reclass["rows"]))
        self.assertEqual(reclass["from"], "UNSUPPORTED")
        self.assertEqual(reclass["to"], "PRODUCT-EXECUTED")
        self.assertIn("findings: 0", reclass["proof"], "the amendment cites no re-measurement")

    def test_upstream_only_rows_never_read_as_product_execution(self) -> None:
        upstream = [row for row in self.rows if row["disposition"] == "UPSTREAM-ONLY-GOVERNANCE"]
        self.assertEqual(49, len(upstream))
        self.assertEqual({"semantic_cases": 31, "extension_rule_cases": 18},
                         self._split(upstream, by_family=True))
        for row in upstream:
            with self.subTest(row=f"{row['family']}#{row['id']}"):
                self.assertTrue(any(word in row["reason"] for word in UPSTREAM_WORDS),
                                "an upstream-only row has to say the verdict was not replayed")
                self.assertIn("never a verdict", row["reason"],
                              "pinning a byte is not grading a case; the reason must say so")
                self.assertNotIn("evidence", row)

    def test_unsupported_rows_name_the_absence_they_claim(self) -> None:
        unsupported = [row for row in self.rows if row["disposition"] == "UNSUPPORTED"]
        self.assertEqual(95, len(unsupported))
        self.assertEqual({"projection_cases", "semantic_cases",
                          "binding_catalog_entries", "binding_projection_rows"},
                         {row["family"] for row in unsupported})
        for row in unsupported:
            with self.subTest(row=f"{row['family']}#{row['id']}"):
                self.assertTrue(any(word in row["reason"] for word in UNSUPPORTED_WORDS),
                                "UNSUPPORTED should point at the implementation that is missing")
                self.assertIn("never a verdict", row["reason"])

    def test_not_applicable_rows_are_declined_by_the_release_itself(self) -> None:
        declined = [row for row in self.rows if row["disposition"] == "NOT-APPLICABLE"]
        self.assertEqual(6, len(declined))
        self.assertEqual({"org.example.oaif.ext.validator_delegate"},
                         {row["id"].split("#")[0] for row in declined})
        for row in declined:
            with self.subTest(row=row["id"]):
                self.assertIn("declin", row["reason"].lower(),
                              "NOT-APPLICABLE needs the register that declines the subject")
                self.assertIn("by design", row["reason"].lower())


class UninspectableFamilyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.record = json.loads(RECORD.read_text(encoding="utf-8"))
        cls.live = census.census(REPO)

    def test_requirements_traceability_is_recorded_as_uninspectable(self) -> None:
        family = self.live["families"]["requirements_traceability_rows"]
        self.assertEqual("UNINSPECTABLE", family["status"])
        self.assertEqual(0, family["count"], "an uninspectable family must not carry a guessed count")
        self.assertIn("requirements-traceability", family["reason"])
        self.assertIn("artifact-status.json", family["reason"])
        self.assertIn("executed_paths", family["reason"])
        self.assertEqual(family["reason"], self.record["families"][family["id"]]["reason"])
        self.assertEqual([], [row for row in self.record["cases"]
                              if row["family"] == family["id"]])

    def test_the_file_really_is_absent_from_the_pinned_set(self) -> None:
        """The claim above is checkable: no requirements-traceability document was vendored."""
        authority = json.loads((REPO / census.AUTHORITY_REL).read_text(encoding="utf-8"))
        self.assertEqual([], [p for p in authority["executed_paths"]
                             if "requirements-traceability" in p])
        self.assertEqual([], list(CONTRACT.rglob("*requirements-traceability*")))


class BrokenEvidenceRejectedTests(unittest.TestCase):
    """The rule inverted: a product claim that cannot name a real test line must fail the check."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="oaif5-census-evidence-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "docs/governance").mkdir(parents=True, exist_ok=True)
        self.record_path = self.root / census.RECORD_REL
        shutil.copyfile(RECORD, self.record_path)
        self.base = json.loads(RECORD.read_text(encoding="utf-8"))

    def _check(self, mutate) -> list[str]:
        record = json.loads(json.dumps(self.base))
        mutate(record)
        self.record_path.write_text(json.dumps(record), encoding="utf-8", newline="\n")
        # Only the disposition layer is under test here, so the locator-noise findings a record-only
        # scratch copy would raise (no src/ tree beside it) are filtered out by prefix.
        findings, _ = census.check(REPO, self.record_path)
        return [line for line in findings if "does not exist" not in line]

    def _row(self, record: dict, family_id: str, case_id: str) -> dict:
        return next(row for row in record["cases"] if row["family"] == family_id and row["id"] == case_id)

    def _case(self, family_id: str) -> str:
        family = self.base["families"][family_id]
        return next(case for case in family["cases"]
                    if self._row(self.base, family_id, case)["disposition"] == "PRODUCT-EXECUTED")

    def test_emptying_the_evidence_of_a_product_row_is_rejected(self) -> None:
        case = self._case("canonicalization_vectors")
        findings = self._check(lambda record: self._row(record, "canonicalization_vectors", case)
                               .pop("evidence"))
        self.assertIn(f"canonicalization_vectors#{case}: PRODUCT-EXECUTED with no test file:line evidence",
                      findings)

    def test_a_blank_evidence_list_is_rejected(self) -> None:
        case = self._case("projection_cases")
        findings = self._check(lambda record: self._row(record, "projection_cases", case)
                               .__setitem__("evidence", []))
        self.assertTrue([f for f in findings if f.startswith(f"projection_cases#{case}: evidence")],
                        findings)

    def test_a_locator_outside_tests_and_src_is_rejected(self) -> None:
        case = self._case("canonicalization_vectors")
        findings = self._check(lambda record: self._row(record, "canonicalization_vectors", case)
                               .__setitem__("evidence", [{"path": "README.md", "line": 1}]))
        self.assertTrue([f for f in findings if "is not a test or product path" in f], findings)

    def test_a_line_past_the_end_of_the_file_is_rejected(self) -> None:
        case = self._case("canonicalization_vectors")
        findings = self._check(
            lambda record: self._row(record, "canonicalization_vectors", case).__setitem__(
                "evidence", [{"path": "tests/test_corpus_dispositions.py", "line": 10 ** 6}]))
        self.assertTrue([f for f in findings if "past the end of the file" in f], findings)

    def test_a_blank_line_is_not_an_act(self) -> None:
        case = self._case("canonicalization_vectors")
        blank = 1 + next(i for i, line in enumerate(_lines("tests/test_oaif5_conformance_corpus.py"))
                         if not line.strip())
        findings = self._check(
            lambda record: self._row(record, "canonicalization_vectors", case).__setitem__(
                "evidence", [{"path": "tests/test_oaif5_conformance_corpus.py", "line": blank}]))
        self.assertTrue([f for f in findings if "is a blank line" in f], findings)

    def test_a_src_only_pointer_is_not_product_evidence(self) -> None:
        """The mandate's rule in one line: product code touching a row is not a test grading it."""
        case = self._case("canonicalization_vectors")
        src_only = [item for item in self._row(self.base, "canonicalization_vectors", case)["evidence"]
                    if item["path"].startswith("src/")]
        self.assertTrue(src_only, "the row is expected to cite the reader that consumes it")
        findings = self._check(
            lambda record: self._row(record, "canonicalization_vectors", case)
            .__setitem__("evidence", src_only))
        self.assertTrue([f for f in findings if "no test file:line among its" in f], findings)

    def test_downgrading_an_upstream_only_row_to_product_execution_is_rejected(self) -> None:
        row = next(row for row in self.base["cases"]
                   if row["disposition"] == "UPSTREAM-ONLY-GOVERNANCE")

        def mutate(record: dict) -> None:
            target = self._row(record, row["family"], row["id"])
            target["disposition"] = "PRODUCT-EXECUTED"

        findings = self._check(mutate)
        self.assertIn(f"{row['family']}#{row['id']}: PRODUCT-EXECUTED with no test file:line evidence",
                      findings)

    def test_an_unknown_disposition_word_is_rejected(self) -> None:
        row = self.base["cases"][0]
        findings = self._check(lambda record: self._row(record, row["family"], row["id"])
                               .__setitem__("disposition", "PASSED-UPSTREAM"))
        self.assertIn(f"{row['family']}#{row['id']}: disposition 'PASSED-UPSTREAM' is outside "
                      f"{list(census.DISPOSITIONS)}", findings)

    def test_an_evidence_list_on_a_non_product_row_is_rejected(self) -> None:
        row = next(row for row in self.base["cases"] if row["disposition"] == "UNSUPPORTED")
        findings = self._check(
            lambda record: self._row(record, row["family"], row["id"]).__setitem__(
                "evidence", [{"path": "tests/test_corpus_dispositions.py", "line": 1}]))
        self.assertTrue([f for f in findings if "carries an" in f and "evidence list" in f], findings)


if __name__ == "__main__":
    unittest.main()
