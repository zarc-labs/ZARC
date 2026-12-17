# SPDX-License-Identifier: Apache-2.0
"""Regression tests for the clause review verification entry point."""
import csv
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
FIELDS = ("Clause_ID", "Inherited_Primary", "Proposed_Support",
          "Proposed_Interfaces", "Candidate_Finding", "Acceptance_Review_Focus",
          "Reviewed_Basis", "Review_Status", "Acceptance")
BOUND = ("Scope", "Requirement", "Acceptance")


def write_csv(path, fields, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)


def basis(scope="H0", requirement="ZARC shall do the thing.", acceptance="Inspection confirms it."):
    """The digest the review tool recomputes from the frozen clause row."""
    return hashlib.sha256("\0".join((scope, requirement, acceptance)).encode("utf-8")).hexdigest()


class ClauseReviewVerifierTests(unittest.TestCase):
    def fixture(self, root, missing_trace=False, duplicate_trace=False, stale_basis=False,
                repeated_support=False, pending=False, with_note=False):
        # The verifier locates the checkout from its own depth, so the fixture
        # keeps the package layout that gives it the same relative position.
        script = root / "src/engineering/tooling/architecture/verify_clause_review.py"
        script.parent.mkdir(parents=True)
        shutil.copyfile(ROOT / "src/engineering/tooling/architecture/verify_clause_review.py", script)
        architecture = root / "docs/architecture/5.0.0"
        ids = [f"CLAUSE-{i:03d}" for i in range(46)]
        write_csv(root / "docs/requirements/5.0.0/clauses.csv",
                  ("Clause_ID",) + BOUND,
                  [{"Clause_ID": cid, "Scope": "H0", "Requirement": "ZARC shall do the thing.",
                    "Acceptance": "Inspection confirms it."} for cid in ids])
        write_csv(architecture / "components.csv",
                  ("Component_ID",), [{"Component_ID": "CMP-001"}])
        write_csv(architecture / "interfaces.csv",
                  ("Interface_ID",), [{"Interface_ID": "INT-001"}])
        trace_ids = ids[1:] if missing_trace else ids
        trace = [{"Clause_ID": cid, "Component_ID": "CMP-001"} for cid in trace_ids]
        if duplicate_trace:
            trace.append({"Clause_ID": ids[0], "Component_ID": "CMP-001"})
        write_csv(architecture / "traceability/clause-traceability.csv",
                  ("Clause_ID", "Component_ID"), trace)
        write_csv(architecture / "review/clause-review.csv", FIELDS, [
            dict(zip(FIELDS, (cid, "CMP-001",
                              "CMP-001;CMP-001" if repeated_support else "CMP-001",
                              "INT-001", "finding", "review focus",
                              basis() if not stale_basis else basis(requirement="ZARC said something else."),
                              "OWNER_ACCEPTED_WITH_NOTE; DELEGATED_AGENT_EXECUTED_2026-12-17"
                              if with_note else
                              "AI_ASSISTED_CANDIDATE_REVIEW; OWNER_DISPOSITION_PENDING"
                              if pending else
                              "OWNER_ACCEPTED; DELEGATED_AGENT_EXECUTED_2026-12-17",
                              "NOT RUN"))) for cid in ids
        ])
        return script

    def run_tool(self, script, optimized=False):
        command = [sys.executable] + (["-O"] if optimized else []) + [str(script)]
        return subprocess.run(command, capture_output=True, text=True, timeout=30, check=False)

    def test_valid_review_and_missing_trace_in_normal_and_optimized_python(self):
        for optimized in (False, True):
            for missing_trace in (False, True):
                with self.subTest(optimized=optimized, missing_trace=missing_trace):
                    with tempfile.TemporaryDirectory() as folder:
                        script = self.fixture(Path(folder), missing_trace)
                        result = self.run_tool(script, optimized)
                        self.assertEqual(result.returncode, int(missing_trace),
                                         result.stdout + result.stderr)
                        if missing_trace:
                            self.assertIn("missing clause trace record", result.stderr)
                            self.assertNotIn("Traceback", result.stderr)
                        else:
                            self.assertIn("46/46", result.stdout)

    def test_a_stale_review_basis_is_rejected(self):
        # Structural presence alone would accept a review of text that changed.
        with tempfile.TemporaryDirectory() as folder:
            script = self.fixture(Path(folder), stale_basis=True)
            result = self.run_tool(script)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("not bound to the current clause text", result.stderr)

    def test_a_duplicate_trace_record_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            script = self.fixture(Path(folder), duplicate_trace=True)
            result = self.run_tool(script)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("clause trace records", result.stderr)

    def test_a_repeated_supporting_component_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            script = self.fixture(Path(folder), repeated_support=True)
            result = self.run_tool(script)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("repeated supporting component", result.stderr)

    def test_undispositioned_pending_status_is_rejected(self):
        # After the 2026-12-17 delegated disposition wave a live row must carry a
        # controlled delegated-owner disposition; the old pending status is refused.
        with tempfile.TemporaryDirectory() as folder:
            script = self.fixture(Path(folder), pending=True)
            result = self.run_tool(script)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("not a recorded delegated-owner disposition", result.stderr)

    def test_accept_with_note_disposition_is_accepted(self):
        with tempfile.TemporaryDirectory() as folder:
            script = self.fixture(Path(folder), with_note=True)
            result = self.run_tool(script)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("46/46", result.stdout)


if __name__ == "__main__":
    unittest.main()
