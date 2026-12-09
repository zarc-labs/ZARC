# SPDX-License-Identifier: MIT
"""Regression tests for the clause review verification entry point."""
import csv
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
FIELDS = ("Clause_ID", "Inherited_Primary", "Proposed_Support",
          "Proposed_Interfaces", "Candidate_Finding", "Acceptance_Review_Focus",
          "Review_Status", "Acceptance")


def write_csv(path, fields, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)


class ClauseReviewVerifierTests(unittest.TestCase):
    def fixture(self, root, missing_trace=False):
        script = root / "src/engineering/tooling/architecture/verify_clause_review.py"
        script.parent.mkdir()
        shutil.copyfile(ROOT / "src/engineering/tooling/architecture/verify_clause_review.py", script)
        architecture = root / "docs/architecture/5.0.0"
        ids = [f"CLAUSE-{i:03d}" for i in range(46)]
        write_csv(root / "docs/requirements/5.0.0/clauses.csv",
                  ("Clause_ID",), [{"Clause_ID": cid} for cid in ids])
        write_csv(architecture / "components.csv",
                  ("Component_ID",), [{"Component_ID": "CMP-001"}])
        write_csv(architecture / "interfaces.csv",
                  ("Interface_ID",), [{"Interface_ID": "INT-001"}])
        trace_ids = ids[1:] if missing_trace else ids
        write_csv(architecture / "traceability/clause-traceability.csv",
                  ("Clause_ID", "Component_ID"),
                  [{"Clause_ID": cid, "Component_ID": "CMP-001"} for cid in trace_ids])
        write_csv(architecture / "review/clause-review.csv", FIELDS, [
            dict(zip(FIELDS, (cid, "CMP-001", "CMP-001", "INT-001", "finding",
                              "review focus",
                              "AI_ASSISTED_CANDIDATE_REVIEW; OWNER_DISPOSITION_PENDING",
                              "NOT RUN"))) for cid in ids
        ])
        return script

    def test_valid_review_and_missing_trace_in_normal_and_optimized_python(self):
        for optimized in (False, True):
            for missing_trace in (False, True):
                with self.subTest(optimized=optimized, missing_trace=missing_trace):
                    with tempfile.TemporaryDirectory() as folder:
                        script = self.fixture(Path(folder), missing_trace)
                        command = [sys.executable] + (["-O"] if optimized else []) + [str(script)]
                        result = subprocess.run(command, capture_output=True, text=True,
                                                timeout=30, check=False)
                        self.assertEqual(result.returncode, int(missing_trace),
                                         result.stdout + result.stderr)
                        if missing_trace:
                            self.assertIn("missing clause trace record", result.stderr)
                            self.assertNotIn("Traceback", result.stderr)
                        else:
                            self.assertIn("46/46", result.stdout)


if __name__ == "__main__":
    unittest.main()
