"""Positive and negative bounded data capture oracles; synthetic inputs only."""
# SPDX-License-Identifier: Apache-2.0
import tempfile
import unittest
from pathlib import Path

from engineering.simulation.synchronized_data import GRANTS, STEP_NS, verify_capture, verify_files, verify_grant_trace


def capture():
    rows = [f"ZARC-DATA GRANT {i} {i*STEP_NS} {(i+1)*STEP_NS} {i*STEP_NS}"
            for i in range(GRANTS)]
    rows.extend(["ZARC-DATA REQUEST 10000000 0 50000000 321 12345678",
                 "ZARC-DATA RESPONSE 50000000 100000000 322 34567800",
                 "ZARC-DATA EXCHANGE PASS"])
    return "\n".join(rows)


class SynchronizedDataTests(unittest.TestCase):
    def test_independent_silkit_grant_sequence(self):
        rows = [f"ZARC-TIME {i} {i} {i}" for i in range(12)]
        rows.append("ZARC-TIME COORDINATED GRANTS PASS")
        raw = "\n".join(rows)
        self.assertEqual(verify_grant_trace(raw)["grant_count"], 12)
        for candidate in (raw.replace("ZARC-TIME 5 5 5", "ZARC-TIME 5 5 6"),
                          "\n".join(rows[1:]), raw + "\n" + rows[-1]):
            with self.assertRaises(ValueError):
                verify_grant_trace(candidate)

    def test_exact_grants_and_payloads(self):
        result = verify_capture(capture(), "ZARC-SILKIT ECHO MATCHED\n")
        self.assertEqual(result["delivery_grant_ns"], 100000000)
        self.assertEqual(result["grant_count"], 10)

    def test_late_missing_wrong_or_duplicate_observation_refused(self):
        trace = capture()
        for candidate in (trace.replace("34567800", "345678ff"),
                          trace.replace("50000000 100000000 322", "50000000 150000000 322"),
                          "\n".join(trace.splitlines()[1:]),
                          trace + "\nZARC-DATA EXCHANGE PASS"):
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                verify_capture(candidate, "ZARC-SILKIT ECHO MATCHED\n")

    def test_native_marker_required(self):
        for uart in ("", "ZARC-SILKIT ECHO MATCHED\nZARC-SILKIT FAIL payload\n",
                     "ZARC-SILKIT ECHO MATCHED\nZARC-SILKIT ECHO MATCHED\n"):
            with self.assertRaises(ValueError):
                verify_capture(capture(), uart)

    def test_binds_capture_and_elf_without_claiming_acceptance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            trace, uart, elf = [root / name for name in ("trace", "uart", "image")]
            trace.write_text(capture(), encoding="utf-8")
            uart.write_text("ZARC-SILKIT ECHO MATCHED\n", encoding="utf-8")
            elf.write_bytes(b"\x7fELF" + b"synthetic test")
            report = verify_files(trace, uart, elf, "a" * 40)
            self.assertEqual(report["record"]["acceptance"], "NOT RUN")
            self.assertEqual(len(report["record"]["elf_sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
