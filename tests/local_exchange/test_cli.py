# SPDX-License-Identifier: Apache-2.0
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from engineering.local_exchange.cli import FIXTURES, main
from tests.local_exchange.helpers import CASES, WORKSPACE, force_rmtree


def run_cli(*argv):
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="zarc-h0-cli-"))

    def tearDown(self):
        force_rmtree(self.tmp)

    def test_version(self):
        with self.assertRaises(SystemExit) as raised:
            run_cli("--version")
        self.assertEqual(raised.exception.code, 0)

    def test_validate_passes_with_json_output(self):
        target = self.tmp / "validation.json"
        code, stdout, _ = run_cli("validate", "--workspace", str(WORKSPACE), "--json-out", str(target))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(target.read_text(encoding="utf-8"))["verdict"], "PASS")
        self.assertIn('"verdict": "PASS"', stdout)

    def test_inspect_passes(self):
        code, stdout, _ = run_cli("inspect", "--workspace", str(WORKSPACE))
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(stdout)["oracle_match"])

    def test_trace_reports_blocked_closure_without_failing(self):
        code, stdout, _ = run_cli("trace", "--workspace", str(WORKSPACE))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(stdout)["closure"], "BLOCKED")

    def test_trace_strict_fails_when_closure_is_blocked(self):
        code, _, _ = run_cli("trace", "--workspace", str(WORKSPACE), "--strict")
        self.assertEqual(code, 1)

    def test_impact_passes_for_declared_case(self):
        code, stdout, _ = run_cli("impact", "--case", str(CASES / "H0-03.json"))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(stdout)["verdict"], "PASS")

    def test_view_writes_both_roles(self):
        out_dir = self.tmp / "views"
        code, stdout, _ = run_cli(
            "view",
            "--workspace",
            str(WORKSPACE),
            "--role",
            "internal-review",
            "--role",
            "supplier-export",
            "--out-dir",
            str(out_dir),
        )
        self.assertEqual(code, 0)
        self.assertTrue((out_dir / "view-internal-review.json").is_file())
        self.assertTrue((out_dir / "audit-supplier-export.json").is_file())
        self.assertEqual(len(json.loads(stdout)["views"]), 2)

    def test_mutate_passes_all_stimuli(self):
        code, stdout, _ = run_cli(
            "mutate",
            "--case",
            str(CASES / "H0-02.json"),
            "--workspace",
            str(WORKSPACE),
            "--out-dir",
            str(self.tmp / "mutations"),
        )
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(stdout)["passed"], json.loads(stdout)["total"])

    def test_package_and_verify_round_trip(self):
        package_dir = self.tmp / "package"
        code, stdout, _ = run_cli(
            "package",
            "--workspace",
            str(WORKSPACE),
            "--fixtures",
            str(FIXTURES),
            "--out",
            str(package_dir),
        )
        self.assertEqual(code, 0, stdout)
        code, stdout, _ = run_cli("verify-package", "--package", str(package_dir))
        self.assertEqual(code, 0, stdout)
        self.assertEqual(json.loads(stdout)["verdict"], "PASS")

    def test_demo_passes_end_to_end(self):
        out_dir = self.tmp / "demo"
        code, stdout, _ = run_cli("demo", "--workspace", str(WORKSPACE), "--out", str(out_dir))
        self.assertEqual(code, 0, stdout)
        self.assertIn("Overall: PASS", stdout)
        self.assertTrue((out_dir / "report.md").is_file())
        self.assertTrue((out_dir / "execution-record.json").is_file())

    def test_unknown_command_exits_with_usage_error(self):
        with self.assertRaises(SystemExit) as raised:
            run_cli("does-not-exist")
        self.assertEqual(raised.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
