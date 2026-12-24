# SPDX-License-Identifier: Apache-2.0
"""The gate-result envelope: its own rules, and two commands that emit it [PRD-201]."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from engineering.tooling import diagnostics
from engineering.tooling.governance import baseline_approval
from engineering.tooling.verification import oaif_vendor

ROOT = Path(__file__).resolve().parents[1]


class ContractTests(unittest.TestCase):
    def record(self, verdict="PASS", codes=(), detail=None):
        run = diagnostics.begin("example-gate", ["--demo"], root=ROOT, run_id="run-1")
        run.update(finished_at=diagnostics.now(), verdict=verdict, reason_codes=list(codes),
                   detail=detail)
        run["record_sha256"] = diagnostics.digest(run)
        return run

    def test_the_contract_names_its_fields_and_four_verdicts(self):
        self.assertEqual(diagnostics.SCHEMA, "zarc.gate-result/1")
        self.assertEqual(diagnostics.VERDICTS, ("PASS", "FAIL", "REFUSED", "ERROR"))
        for key in diagnostics.REQUIRED:
            self.assertIn(key, self.record())
        for code in self.record(codes=("PIN_MISMATCH",))["reason_codes"]:
            self.assertIn(code, diagnostics.REASON_CODES)

    def test_a_green_record_may_not_carry_a_reason(self):
        self.assertEqual(diagnostics.validate(self.record("PASS")), [])
        self.assertIn("a PASS record carries reason codes",
                      "; ".join(diagnostics.validate(self.record("PASS", ("PIN_MISMATCH",)))))

    def test_a_refusal_must_name_a_declared_reason(self):
        self.assertIn("names no reason code",
                      "; ".join(diagnostics.validate(self.record("REFUSED"))))
        self.assertIn("undeclared reason codes: MADE_UP",
                      "; ".join(diagnostics.validate(self.record("FAIL", ("MADE_UP",)))))

    def test_the_seal_is_checked_not_assumed(self):
        record = self.record("ERROR", ("UNEXPECTED_ERROR",))
        record["detail"] = "edited after sealing"
        self.assertIn("record_sha256 does not match", "; ".join(diagnostics.validate(record)))

    def test_finish_refuses_an_unsound_verdict_instead_of_writing_it(self):
        with self.assertRaises(ValueError):
            diagnostics.finish(diagnostics.begin("g", [], root=ROOT), "PASS", ("PIN_MISMATCH",))
        with self.assertRaises(ValueError):
            diagnostics.finish(diagnostics.begin("g", [], root=ROOT), "GREEN")

    def test_classify_maps_errors_onto_codes_not_prose(self):
        stalled = subprocess.TimeoutExpired(["git", "status"], 30)
        self.assertEqual(diagnostics.classify(stalled), "PROCESS_TIMEOUT")
        self.assertEqual(diagnostics.classify(ValueError("tree != pinned abc")), "PIN_MISMATCH")
        self.assertEqual(diagnostics.classify(ValueError("sign needs --key")), "PRECONDITION_REFUSED")
        self.assertEqual(diagnostics.classify(FileNotFoundError("no checkout")), "CHECKOUT_UNREADABLE")
        self.assertEqual(diagnostics.classify(RuntimeError("something new")), "UNEXPECTED_ERROR")

    def test_the_sidecar_is_written_once_and_never_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "run.json"
            record = diagnostics.finish(diagnostics.begin("g", ["--x"], root=ROOT), "PASS")
            self.assertEqual(diagnostics.write(record, path), path)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["verdict"], "PASS")
            with self.assertRaises(FileExistsError):
                diagnostics.write(record, path)
            self.assertEqual(diagnostics.sidecar(path, "g").name, "run.g.gate-result.json")

    def test_the_revision_is_measured_and_bounded(self):
        value = diagnostics.revision(ROOT)
        self.assertIsNone(value) if value is None else self.assertEqual(len(value), 40)
        self.assertIsNone(diagnostics.revision(ROOT / "not-a-checkout"))


class MigratedCommandTests(unittest.TestCase):
    """Two commands are the reference pattern: an exit code, prose on stdout as before,
    and one machine-readable record of why."""

    def emitted(self, path):
        self.assertTrue(path.is_file(), f"{path.name} was not emitted")
        record = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(diagnostics.validate(record), [], record)
        return record

    def test_baseline_approval_refuses_with_a_reason_code(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "approval.json"
            code = baseline_approval.main(["sign", "--json-report", str(path)])
            record = self.emitted(path)
            self.assertEqual(code, 2)
            self.assertEqual(record["verdict"], "REFUSED")
            self.assertEqual(record["reason_codes"], ["PRECONDITION_REFUSED"])
            self.assertEqual(record["gate"], "baseline-approval")
            self.assertEqual(record["command"][0], "sign")
            self.assertIn("--json-report", record["command"])

    def test_baseline_approval_records_a_real_status_run(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "status.json"
            code = baseline_approval.main(["status", "--require-recorded",
                                           "--json-report", str(path)])
            record = self.emitted(path)
            self.assertEqual(record["verdict"] == "PASS", code == 0)
            if record["verdict"] != "PASS":
                self.assertTrue(record["reason_codes"])

    def test_oaif_vendor_records_a_string_refusal_and_still_raises(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "vendor.json"
            with self.assertRaises(SystemExit) as raised:
                oaif_vendor.main(["--write", "--json-report", str(path)])
            self.assertIsInstance(raised.exception.code, str)
            record = self.emitted(path)
            self.assertEqual(record["verdict"], "REFUSED")
            self.assertEqual(record["reason_codes"], ["PRECONDITION_REFUSED"])
            self.assertEqual(record["detail"], raised.exception.code)

    def test_oaif_vendor_check_agrees_with_its_own_exit_code(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "check.json"
            code = oaif_vendor.main(["--check", "--json-report", str(path)])
            record = self.emitted(path)
            self.assertEqual(record["gate"], "oaif-vendor")
            self.assertEqual(record["verdict"], "PASS" if code == 0 else "FAIL")
            self.assertEqual(record["verdict"] == "PASS", code == 0)

    def test_an_unrouted_flag_is_not_recorded_as_green(self):
        # argparse exits with an integer status; the envelope must not claim a verdict it
        # never earned, so no sidecar is written for a usage error.
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "usage.json"
            with self.assertRaises(SystemExit) as raised:
                oaif_vendor.main(["--nonsense", "--json-report", str(path)])
            self.assertNotIsInstance(raised.exception.code, str)
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
