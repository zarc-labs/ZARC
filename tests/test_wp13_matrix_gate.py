# SPDX-License-Identifier: Apache-2.0
"""WP13 matrix gate: the committed acceptance matrix must remain internally honest.

Pins: exactly the twelve mandated scenario rows (7(a)-7(l)) with a closed disposition vocabulary;
every cited `file:line` resolving against this worktree with enough lines to contain it, and every
`test` citation landing on an actual `def test_` line rather than merely inside a long enough file;
no DONE row carrying missing evidence; every PARTIAL/BLOCKED row naming exactly what is missing; the
candidate posture restated (OAIF 6.0.0 NOT the production default, conformance_claim NONE). This
is a consistency gate over a dated record -- it reviews nothing and certifies nothing.
"""
from __future__ import annotations

import json
import pathlib
import unittest

REPO = pathlib.Path(__file__).resolve().parents[1]
MATRIX = REPO / "docs" / "governance" / "wp13-paired-matrix-2026-12-28.json"
ROWS = list("abcdefghijkl")
VOCAB = {"DONE", "PARTIAL", "BLOCKED", "NOT-APPLICABLE"}
DATA = json.loads(MATRIX.read_text(encoding="utf-8"))


def _resolve(spec: str) -> bool:
    if ":" not in spec:
        return (REPO / spec.replace("\\", "/")).is_file()
    rel, _, line = spec.rpartition(":")
    if not line.isdigit():
        return False
    path = REPO / rel
    if not path.is_file():
        return False
    with path.open(encoding="utf-8") as handle:
        return sum(1 for _ in handle) >= int(line)


class PairedMatrixTests(unittest.TestCase):
    def test_the_matrix_carries_exactly_the_twelve_mandated_rows(self) -> None:
        self.assertEqual(sorted(DATA["dispositions"]), ROWS)

    def test_every_disposition_is_in_the_closed_vocabulary(self) -> None:
        for row, body in DATA["dispositions"].items():
            self.assertIn(body["disposition"], VOCAB, f"row {row}")
            self.assertTrue(body["scenario"], f"row {row} has no scenario text")

    def test_every_cited_location_resolves_in_this_worktree(self) -> None:
        broken = []
        for row, body in DATA["dispositions"].items():
            for field in ("implementing", "test", "existing"):
                for spec in body.get(field, []):
                    if not spec.startswith("src/engineering/local_exchange") \
                            and not _resolve(spec):
                        broken.append(f"{row}.{field}: {spec}")
        self.assertEqual(broken, [], "dangling citations in the committed matrix")

    def test_every_test_citation_lands_on_a_test_definition(self) -> None:
        """A citation is a locator, not a length claim.

        Measured 2026-12-28: a 7-line docstring rewrite in tests/test_wp13_evolution_cases.py moved
        nine citations off their targets, and _resolve() above stayed green for eight of them because
        the file was still long enough. Only the census tool's non-blank rule caught the ninth.
        """
        for row, body in DATA["dispositions"].items():
            for spec in body["test"]:
                if spec.startswith("src/engineering/local_exchange"):
                    continue
                rel, _, line = spec.rpartition(":")
                self.assertTrue(line.isdigit(), f"row {row}: {spec} names a file but no line")
                text = (REPO / rel).read_text(encoding="utf-8").splitlines()[int(line) - 1]
                self.assertIn("def test_", text, f"row {row}: {spec} no longer points at a test "
                                                 "definition -- the cited file shifted, retarget it")

    def test_no_other_citation_lands_on_a_blank_line(self) -> None:
        for row, body in DATA["dispositions"].items():
            for field in ("implementing", "existing"):
                for spec in body.get(field, []):
                    rel, _, line = spec.rpartition(":")
                    if not line.isdigit() or rel.endswith((".md", ".txt")) \
                            or rel.startswith("src/engineering/local_exchange"):
                        continue
                    text = (REPO / rel).read_text(encoding="utf-8").splitlines()[int(line) - 1]
                    self.assertTrue(text.strip(), f"row {row}.{field}: {spec} is now a blank line "
                                                  "-- the cited file shifted, retarget it")

    def test_no_done_row_lacks_an_executed_test_or_hides_missing_evidence(self) -> None:
        for row, body in DATA["dispositions"].items():
            self.assertTrue(body.get("test"), f"row {row} claims progress with no test citation")
            self.assertTrue(body.get("hosted_job"), f"row {row} names no verification act")
            if body["disposition"] == "DONE":
                self.assertEqual(body.get("missing_evidence", []), [],
                                 f"row {row} is DONE while missing evidence")
            if body["disposition"] in {"PARTIAL", "BLOCKED"}:
                self.assertTrue(body.get("missing_evidence"),
                                f"row {row} is {body['disposition']} without naming the gap")

    def test_the_record_restates_the_candidate_posture(self) -> None:
        posture = DATA["oaif_posture"]
        self.assertEqual(posture["status"], "CANDIDATE_INTEGRATION")
        self.assertEqual(posture["release_authorization"], "NOT_GRANTED")
        self.assertEqual(posture["rights_clearance"], "NOT_RECORDED")
        self.assertFalse(posture["production_default_changed"])
        self.assertEqual(posture["conformance_claim"], "NONE")
        self.assertEqual(DATA["provenance"], "DELEGATED_AGENT_100PCT_WAVE_2026-12-28")
        self.assertEqual(DATA["review_status"], "NOT_RECORDED")

    def test_the_new_wp13_suites_are_cited_and_they_define_tests(self) -> None:
        cited = {spec.split(":")[0] for body in DATA["dispositions"].values()
                 for spec in body["test"] if spec.startswith("tests/test_wp13_")}
        self.assertEqual(cited, {
            "tests/test_wp13_semantic_cases.py", "tests/test_wp13_evolution_cases.py",
            "tests/test_wp13_export_reimport.py", "tests/test_wp13_extensions.py",
            "tests/test_wp13_gate_scoring.py", "tests/test_wp13_review_values.py",
            "tests/test_wp13_session_replay.py"}, "every new suite must appear in the matrix")
        for rel in sorted(cited):
            text = (REPO / rel).read_text(encoding="utf-8")
            self.assertIn("def test_", text, rel)
            self.assertIn("SPDX-License-Identifier: Apache-2.0", text, rel)


class CrossProductRecordTests(unittest.TestCase):
    """The Studio counterpart record, the citation shapes, and the field-type law."""

    def test_missing_evidence_is_a_list_of_strings_on_every_row(self) -> None:
        for row, body in DATA["dispositions"].items():
            gaps = body["missing_evidence"]
            self.assertIsInstance(gaps, list, f"row {row}: gaps must be countable, not prose")
            for gap in gaps:
                self.assertIsInstance(gap, str, f"row {row}")
                self.assertTrue(gap.strip(), f"row {row} carries a blank gap")
            if body["disposition"] == "DONE":
                self.assertEqual(gaps, [], f"row {row}")

    def test_every_hosted_citation_names_a_leg_a_verdict_and_a_revision(self) -> None:
        for row, body in DATA["dispositions"].items():
            for cite in body["hosted_citations"]:
                for field in ("repo", "leg", "run_id", "revision", "verdict"):
                    self.assertIn(field, cite, f"row {row} citation lacks {field}")
                self.assertIn(cite["verdict"], {"success", "failure", "skipped"},
                              f"row {row}: {cite['verdict']}")
                self.assertTrue(cite["run_id"].isdigit(), f"row {row}: {cite['run_id']}")
                self.assertRegex(cite["revision"], r"^[0-9a-f]{7,40}$", f"row {row}")
                halves = [bool(cite.get("proves")), bool(cite.get("does_not_prove"))]
                self.assertEqual(sum(halves), 1,
                                 f"row {row}: a citation must state exactly one of proves / "
                                 "does_not_prove, never both and never neither")
            seen: dict[str, list[str]] = {}
            for cite in body["hosted_citations"]:
                seen.setdefault(cite["leg"], []).append(cite["proves"] if cite.get("proves")
                                                        else cite["does_not_prove"])
            for leg, statements in seen.items():
                self.assertEqual(len(statements), len(set(statements)),
                                 f"a leg is cited twice with the same claim: {leg}")

    def test_every_open_row_names_a_measured_hosted_leg(self) -> None:
        """No gap is asserted from memory: each PARTIAL row carries citations it was checked against."""
        for row, body in DATA["dispositions"].items():
            if body["disposition"] != "PARTIAL":
                continue
            self.assertTrue(body["hosted_citations"],
                            f"row {row} is PARTIAL without a measured leg behind the gap")
            self.assertTrue(any(c.get("does_not_prove") for c in body["hosted_citations"]),
                            f"row {row} cites legs but never says why they do not close it")

    def test_the_studio_counterpart_is_pinned_and_complete(self) -> None:
        cross = DATA["cross_product"]
        record = cross["studio_record"]
        self.assertEqual(record["repo"], "zarc-labs/ZARC-Studio")
        self.assertEqual(record["branch"], "main")
        self.assertRegex(record["revision"], r"^[0-9a-f]{9}$")
        self.assertEqual(len(record["anchor_sha256"]), 64)
        self.assertEqual(sorted(cross["studio_dispositions"]), ROWS)
        for row, verdict in cross["studio_dispositions"].items():
            self.assertIn(verdict, VOCAB, f"studio row {row}")

    def test_the_recorded_predicate_differences_are_exactly_the_measured_ones(self) -> None:
        """A one-sided raise of any row turns this red; the differences are recomputed, not copied."""
        cross = DATA["cross_product"]
        measured = {row for row in ROWS
                    if DATA["dispositions"][row]["disposition"] != cross["studio_dispositions"][row]}
        self.assertEqual(set(cross["predicate_differences"]), measured,
                         "the two records moved apart from what this pin says; re-measure both sides")
        for row in sorted(measured):
            self.assertTrue(cross["predicate_differences"][row].strip(), row)

    def test_the_record_states_its_own_hosted_verdict_state(self) -> None:
        """A row may be DONE without a green hosted leg, but the record must say so."""
        verdict = DATA["hosted_verdict"]
        self.assertIn(verdict["status"], {"NOT_YET_GREEN_AT_MERGED_MAIN", "GREEN_AT_CITED_RUN"})
        for field in ("merged_main", "consolidated_run", "repaired_at", "pull_request", "note"):
            self.assertTrue(str(verdict.get(field, "")).strip(), f"hosted_verdict lacks {field}")
        self.assertRegex(verdict["merged_main"], r"^[0-9a-f]{9}$")
        self.assertRegex(verdict["repaired_at"], r"^[0-9a-f]{7,40}$")
        self.assertTrue(verdict["consolidated_run"].isdigit())
        if verdict["status"] == "GREEN_AT_CITED_RUN":
            self.assertEqual(verdict["red_legs_at_that_revision"], [],
                             "a record claiming a green consolidated run cannot also name red legs at that "
                             "revision; a leg that went red later belongs in a dated amendment, not here")
        else:
            self.assertTrue(verdict["red_legs_at_that_revision"],
                            "a NOT-YET-GREEN record must enumerate the legs it is not claiming")
        for name in verdict["red_legs_at_that_revision"]:
            self.assertIn(" / ", name, f"unattributed leg: {name}")

    def test_every_amendment_keeps_its_own_history(self) -> None:
        for amend in DATA["integration_amendments"]:
            for field in ("date", "from", "to", "reason"):
                self.assertIn(field, amend)
            if "row" in amend:
                self.assertIn(amend["row"], set(DATA["dispositions"]) | {"matrix"},
                              f"amendment names a scope that does not exist: {amend['row']}")
            if amend.get("row") in DATA["dispositions"] and amend["from"] != amend["to"]:
                self.assertIn("prior", amend, f"{amend['row']}: a disposition change must "
                                              "preserve the superseded fields verbatim")
            self.assertTrue(amend.get("evidence") or amend.get("proof"),
                            f"{amend.get('row', 'record')}: an amendment with no cited measurement "
                            "is an opinion")
            self.assertRegex(amend["date"], r"^\d{4}-\d{2}-\d{2}$")


if __name__ == "__main__":
    unittest.main()
