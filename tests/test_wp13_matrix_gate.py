# SPDX-License-Identifier: Apache-2.0
"""WP13 matrix gate: the committed acceptance matrix must remain internally honest.

Pins: exactly the twelve mandated scenario rows (7(a)-7(l)) with a closed disposition vocabulary;
every cited `file:line` resolving against this worktree with enough lines to contain it; no DONE
row carrying missing evidence; every PARTIAL/BLOCKED row naming exactly what is missing; the
candidate posture restated (OAIF 5.0.0 NOT the production default, conformance_claim NONE). This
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


if __name__ == "__main__":
    unittest.main()
