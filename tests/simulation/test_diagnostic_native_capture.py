# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering.local_exchange.serialization import sha256_bytes
from engineering.simulation.provider import ROLES
from engineering.simulation.diagnostic_native_capture import collect_native_vehicle


class DiagnosticNativeCaptureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.pins = {}
        for role in ROLES:
            lines = [f"ZARC-VEH READY {role}"]
            if role == "gateway":
                lines.append("ZARC-VEH REJECT gateway malformed")
            for n, value in enumerate((0, 1, 0)):
                duty = 50 if role == "body" and value else 0
                lines.append(f"ZARC-VEH {role} {n} {10+n*10} {value} {duty}")
            lines.append(f"ZARC-VEH DONE {role}")
            raw = ("\n".join(lines) + "\n").encode()
            (self.root / f"{role}.uart").write_bytes(raw)
            self.pins[role] = sha256_bytes(raw)

    def project(self, epoch="run-a"):
        return collect_native_vehicle(self.root, "baseline", epoch=epoch,
                                      expected_captures=self.pins,
                                      build_digests={r: "a"*64 for r in ROLES},
                                      configuration_sha256="b"*64)

    def test_metadata_and_missing_clock(self):
        result = self.project()
        self.assertEqual(len(result["correlations"]), 3)
        for group in result["correlations"]:
            self.assertTrue(group["complete"])
            self.assertEqual(len(group["records"]), 4)
            self.assertFalse(group["distributed_time_order_verified"])
            self.assertEqual(group["loss_by_source"], dict.fromkeys(ROLES))
            self.assertEqual(group["reference_intervals_ms"], dict.fromkeys(ROLES))
            for row in group["records"]:
                self.assertEqual(row["epoch"], "run-a")
                self.assertEqual(row["quality"], "HISTORICAL")
                self.assertNotIn("button", row)
                self.assertNotIn("duty", row)
        self.assertEqual(self.project("run-b")["correlations"][0]["records"][0]["epoch"], "run-b")

    def test_reject_modified_capture(self):
        p = self.root / "sensor.uart"
        p.write_bytes(p.read_bytes() + b"extra log\n")
        with self.assertRaises(ValueError):
            self.project()

if __name__ == "__main__":
    unittest.main()
