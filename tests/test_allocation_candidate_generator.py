"""Exercise candidate allocation generation without touching controlled records."""
# SPDX-License-Identifier: Apache-2.0
import csv
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = Path("src/engineering/tooling/requirements/gen_allocation_rules.py")
SCRIPT = ROOT / SCRIPT_PATH


class AllocationCandidateGeneratorTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.script = self.root / SCRIPT_PATH
        self.script.parent.mkdir(parents=True)
        shutil.copyfile(SCRIPT, self.script)
        self.controlled = self.root / "docs/architecture/traceability/allocation-rules.csv"
        self.controlled.parent.mkdir(parents=True)
        self.controlled.write_text("reviewed allocation record\n", encoding="utf-8")

    def invoke(self, *args):
        return subprocess.run([sys.executable, str(self.script), *map(str, args)],
                              cwd=self.root, capture_output=True, text=True,
                              timeout=30, check=False)

    def test_explicit_output_is_deterministic_and_preserves_controlled_record(self):
        original = self.controlled.read_bytes()
        first = self.root / "first.csv"
        second = self.root / "second.csv"
        for path in (first, second):
            result = self.invoke("--output", path)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(first.read_bytes(), second.read_bytes())
        with first.open(encoding="utf-8", newline="") as stream:
            rows = list(csv.reader(stream))
        self.assertEqual(rows[0][0], "Rule_ID")
        self.assertGreater(len(rows), 1)
        self.assertEqual(len({row[0] for row in rows[1:]}), len(rows) - 1)
        result = self.invoke("--output", first)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(first.read_bytes(), second.read_bytes())
        self.assertEqual(self.controlled.read_bytes(), original)

    def test_check_compares_without_rewriting(self):
        candidate = self.root / "candidate.csv"
        self.assertEqual(self.invoke("--output", candidate).returncode, 0)
        original = self.controlled.read_bytes()
        result = self.invoke("--check")
        self.assertNotEqual(result.returncode, 0)
        # The divergence status is 1 specifically. 0 means agreement and 2 means nothing was
        # compared, so pinning the middle code is what keeps a red reconciliation from being
        # read as a broken tool, and a broken tool from being read as a red reconciliation.
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("differ from the controlled allocation register", result.stderr)
        # The refusal is a parser message, so it has to arrive as a terminated line. A
        # doubled backslash in the source reached the reader verbatim as `register.\n`,
        # which is the defect this assertion pins: the message ends in a real newline and
        # carries no escape sequence of any kind.
        self.assertTrue(result.stderr.endswith("\n"),
                        "the mismatch refusal was printed without a terminating newline")
        self.assertNotIn("\\", result.stderr,
                         "the mismatch refusal carries a literal escape sequence: " + result.stderr)
        self.assertEqual(self.controlled.read_bytes(), original)
        self.controlled.write_bytes(candidate.read_bytes())
        result = self.invoke("--check")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.controlled.read_bytes(), candidate.read_bytes())

    def test_rejects_implicit_or_documentation_output(self):
        original = self.controlled.read_bytes()
        forbidden = self.controlled.parent / "candidate.csv"
        for args in ((), ("--output", self.controlled), ("--output", forbidden)):
            with self.subTest(args=args):
                self.assertNotEqual(self.invoke(*args).returncode, 0)
        self.assertFalse(forbidden.exists())
        self.assertEqual(self.controlled.read_bytes(), original)

    def test_absent_register_is_a_measurement_failure_not_a_finding(self):
        """`--check` compares nothing when the controlled record is not there, and says so.

        Expected statuses come from the tool's documented three-code contract (0 agreement,
        1 divergence, 2 nothing compared), the same convention
        `.github/scripts/verify-studio-edition6-parity.py` implements -- not from a captured
        run of this tool. Before the fix the open() raised FileNotFoundError and Python's
        default status 1 answered, indistinguishable from a real divergence.
        """
        self.controlled.unlink()
        result = self.invoke("--check")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("Cannot measure", result.stderr)
        self.assertNotIn("differ from the controlled allocation register", result.stderr)

    def test_unreadable_register_exits_two(self):
        self.controlled.write_bytes(b"\xff\xfe\x00not utf-8 at all\x00\xff")
        result = self.invoke("--check")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("Cannot measure", result.stderr)
        self.assertNotIn("differ from the controlled allocation register", result.stderr)

    def test_refusing_to_overwrite_exits_two_and_leaves_the_file(self):
        candidate = self.root / "collision.csv"
        self.assertEqual(self.invoke("--output", candidate).returncode, 0)
        written = candidate.read_bytes()
        result = self.invoke("--output", candidate)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("Cannot write", result.stderr)
        self.assertNotIn("differ from", result.stderr)
        self.assertEqual(candidate.read_bytes(), written)


if __name__ == "__main__":
    unittest.main()
