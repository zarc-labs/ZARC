# SPDX-License-Identifier: Apache-2.0
"""Refuse any record that presents delegated, agent-executed review as human review.

The blanket allocation review rows disclose their own provenance: every row records a
delegated owner disposition executed by an agent. These tests recompute that population
from the data instead of trusting prose, then scan the records that describe it for text
asserting a human review the rows do not support. `findings()` takes a root so the refusal
can be demonstrated on a scratch copy without touching tracked documents.
Nothing here grants independence: the independent-review question stays OPEN and the
checks only enforce that the record says so.
"""
from __future__ import annotations

import csv
import re
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVIEW_CSV = ROOT / "docs/architecture/5.0.0/review/allocation-review.csv"
CLAUSE_TRACE = ROOT / "docs/architecture/5.0.0/traceability/clause-traceability.csv"

# Documents that describe the blanket allocation review population.
GUARDED_DOCS = (
    "docs/architecture/5.0.0/README.md",
    "docs/architecture/5.0.0/conventions.md",
    "docs/architecture/5.0.0/traceability/traceability-report.md",
    "src/engineering/tooling/architecture/verify_allocation_review.py",
    "src/engineering/tooling/pipeline/verify_freeze_readiness.py",
)

# Assertions that a blanket allocation row was reviewed by a human. Every one of these
# patterns describes the population the rows record as delegated and agent-executed, so
# an occurrence is a contradiction of the record, not a disclosure about it.
FORBIDDEN_CLAIMS = (
    re.compile(r"recorded human review", re.IGNORECASE),
    re.compile(r"human review for every", re.IGNORECASE),
    re.compile(r"requires? a named human", re.IGNORECASE),
    re.compile(r"\bnamed human\b[^.]{0,40}(?:dispos|review|sign)", re.IGNORECASE),
    re.compile(r"\bhuman[- ]reviewed\b", re.IGNORECASE),
    re.compile(r"personally reviewed by", re.IGNORECASE),
    re.compile(r"(?:all|every) \d+ (?:blanket[ -]allocated )?(?:rows|requirements)[^.]{0,40}"
               r"\bhum(?:an|a)n\b[^.]{0,40}reviewed", re.IGNORECASE),
    re.compile(r"independent human review[^.]{0,40}(?:has been|was |is now|already|performed"
               r"|completed|done)", re.IGNORECASE),
)

DELEGATION_MARKERS = ("delegat", "agent")


def review_rows(path: Path = REVIEW_CSV) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def is_delegated(row: dict) -> bool:
    text = " ".join((row.get("Reviewer") or "", row.get("Review_Note") or "")).lower()
    return any(marker in text for marker in DELEGATION_MARKERS)


def delegation_counts(path: Path = REVIEW_CSV) -> dict:
    rows = review_rows(path)
    return {
        "records": len(rows),
        "delegated": sum(1 for row in rows if is_delegated(row)),
        "undisclosed": sum(1 for row in rows if not is_delegated(row)),
        "dispositions": Counter(row["Review_Disposition"] for row in rows),
    }


def blanket_clause_ids(trace: Path = CLAUSE_TRACE) -> list[str]:
    with trace.open(encoding="utf-8", newline="") as stream:
        return sorted(row["Clause_ID"] for row in csv.DictReader(stream)
                      if row.get("Allocation_Basis") == "BLANKET_DEFAULT")


def findings(root: Path = ROOT) -> list[str]:
    """Prose that contradicts the recorded delegation provenance under `root`."""
    errors: list[str] = []
    for relative in GUARDED_DOCS:
        path = Path(root) / relative
        if not path.is_file():
            errors.append(f"{relative}: guarded record is missing")
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for pattern in FORBIDDEN_CLAIMS:
                if pattern.search(line):
                    errors.append(f"{relative}:{number}: asserts {pattern.pattern!r}, "
                                  "which the AI-delegated rows do not support")
    counts = delegation_counts()
    report = Path(root) / "docs/architecture/5.0.0/traceability/traceability-report.md"
    if report.is_file():
        text = report.read_text(encoding="utf-8")
        stated = re.search(r"delegated owner / agent-executed: (\d+)", text)
        if stated is None:
            errors.append("traceability-report.md: does not state the delegated count")
        elif int(stated.group(1)) != counts["delegated"]:
            errors.append(f"traceability-report.md: states {stated.group(1)} delegated rows, "
                          f"the data records {counts['delegated']}")
        if "remains **OPEN**" not in text:
            errors.append("traceability-report.md: does not state that independent "
                          "review remains OPEN")
    return errors


class AllocationDelegationTruthTests(unittest.TestCase):
    def test_rows_recompute_to_the_recorded_delegated_population(self):
        counts = delegation_counts()
        self.assertEqual(counts["records"], 172)
        self.assertEqual(counts["delegated"], counts["records"])
        self.assertEqual(counts["undisclosed"], 0)
        self.assertEqual(counts["dispositions"], Counter(
            {"CONFIRMED_BY_SEMANTIC_REVIEW": 161, "DEFERRED_CHANGE_REQUEST": 11}))

    def test_no_recorded_row_is_undisclosed_or_human(self):
        for row in review_rows():
            self.assertTrue(is_delegated(row),
                            f"{row['Requirement_ID']}: reviewer identity discloses no delegation")
            self.assertNotIn("personally reviewed by", row["Review_Note"])

    def test_guarded_documents_make_no_human_review_claim(self):
        self.assertEqual(findings(), [])

    def test_report_line_and_gate_output_agree_with_the_rows(self):
        from engineering.tooling.architecture import gen_architecture_traceability as gen
        from engineering.tooling.architecture import verify_allocation_review as gate

        _rows, _clauses, stats = gen.build()
        self.assertEqual(stats["review_delegated"], delegation_counts()["delegated"])
        errors, counts = gate.check(ROOT)
        self.assertEqual(errors, [])
        self.assertEqual(counts["records"], stats["review_delegated"])


class BlanketClauseScopeTests(unittest.TestCase):
    def test_blanket_clause_population_is_declared_exactly(self):
        from engineering.tooling.architecture import verify_allocation_review as gate

        recomputed = blanket_clause_ids()
        self.assertEqual(len(recomputed), 19)
        self.assertEqual(recomputed, sorted(gate.CLAUSE_BLANKET_OUT_OF_SCOPE))
        for cid, reason in gate.CLAUSE_BLANKET_OUT_OF_SCOPE.items():
            self.assertTrue(reason.strip(), f"{cid}: out-of-scope declaration has no reason")
            self.assertIn("OPEN", reason, f"{cid}: reason hides the independence posture")
        self.assertEqual(len(gate.CLAUSE_BLANKET_OUT_OF_SCOPE), 19)

    def test_gate_reports_the_measured_clause_counts(self):
        from engineering.tooling.architecture import verify_allocation_review as gate

        errors, counts = gate.check(ROOT)
        self.assertEqual(errors, [])
        self.assertEqual(counts["blanket_clauses"], 19)
        self.assertEqual(counts["blanket_clause_declared"], 19)


    def test_undeclared_blanket_clause_fails_the_scope_check(self):
        """A blanket clause that nobody declared turns the gate red, at any root."""
        import shutil
        import tempfile

        from engineering.tooling.architecture import verify_allocation_review as gate

        scratch = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, scratch, True)
        target = scratch / "docs/architecture/5.0.0/traceability/clause-traceability.csv"
        target.parent.mkdir(parents=True)
        shutil.copyfile(CLAUSE_TRACE, target)
        with target.open("a", encoding="utf-8", newline="") as stream:
            stream.write("ZARC-TST-999.1,ZARC-TST-999,-,-,-,CMP-001,-,-,COMPONENT,"
                         "-,-,-,R-999,BLANKET_DEFAULT\n")
        errors, recomputed = gate.check_clause_scope(scratch)
        self.assertEqual(len(recomputed), 20)
        self.assertIn("ZARC-TST-999.1", " ".join(errors))
        self.assertTrue(any("no declared scope decision" in e for e in errors), errors)

    def test_declared_exclusion_that_stops_being_blanket_is_also_refused(self):
        import csv as _csv
        import shutil
        import tempfile

        from engineering.tooling.architecture import verify_allocation_review as gate

        scratch = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, scratch, True)
        target = scratch / "docs/architecture/5.0.0/traceability/clause-traceability.csv"
        target.parent.mkdir(parents=True)
        with CLAUSE_TRACE.open(encoding="utf-8", newline="") as stream:
            rows = list(_csv.DictReader(stream))
        fields = list(rows[0])
        for row in rows:
            if row["Clause_ID"] == "ZARC-SYS-003.1":
                row["Allocation_Basis"] = "SEMANTIC_KEYWORD"
        with target.open("w", encoding="utf-8", newline="") as stream:
            writer = _csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        errors, recomputed = gate.check_clause_scope(scratch)
        self.assertEqual(len(recomputed), 18)
        self.assertTrue(any("no longer allocates it that way" in e for e in errors), errors)


if __name__ == "__main__":
    unittest.main(verbosity=2)
