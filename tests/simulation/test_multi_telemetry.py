# SPDX-License-Identifier: Apache-2.0
import unittest
import threading
import time
from tempfile import TemporaryDirectory
from pathlib import Path
from tests.simulation.test_provider import synthetic
from engineering.simulation.provider import ROLES
from engineering.simulation.multi_telemetry import stream

class MultiTests(unittest.TestCase):
    def test_explicit_clock_domains_and_lifecycle(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            for role in ROLES:(p/f"{role}.uart").write_bytes(synthetic(role))
            rows=list(stream(p,"baseline",False))
            self.assertEqual(len([r for r in rows if r["observation"] is not None]),12)
            self.assertEqual({r["clock_domain"] for r in rows},{role+".device-uptime" for role in ROLES})
            self.assertTrue(all(not r["reverse_authority"] for r in rows))
            self.assertEqual(sum(r["lifecycle"]=="REJECTED_MALFORMED_FIXTURE" for r in rows),1)
    def test_wrong_variant_or_missing_role_fails(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            for role in ROLES:(p/f"{role}.uart").write_bytes(synthetic(role))
            with self.assertRaises(ValueError):list(stream(p,"revised",False))
            (p/"observer.uart").unlink()
            with self.assertRaises(ValueError):list(stream(p,"baseline",False))

    def test_delayed_partial_gateway_capture(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            for role in ROLES:
                (p / f"{role}.uart").write_bytes(synthetic(role))
            gateway = p / "gateway.uart"
            raw = synthetic("gateway")
            gateway.write_bytes(raw[:len(raw)//2])
            def complete_capture():
                time.sleep(.075)
                gateway.write_bytes(raw)
            writer = threading.Thread(target=complete_capture)
            writer.start()
            try:
                rows = list(stream(p, "baseline", True, idle_timeout=2))
                self.assertEqual(len([r for r in rows if r["observation"] is not None]), 12)
            finally:
                writer.join()

    def test_incomplete_capture_reports_role(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            for role in ROLES:
                (p / f"{role}.uart").write_bytes(synthetic(role))
            (p / "gateway.uart").write_bytes(b"partial")
            with self.assertRaisesRegex(ValueError, "gateway: incomplete UART line"):
                list(stream(p, "baseline", True, idle_timeout=.1))

    def test_verifier_reports_producer_error(self):
        from simulation.vehicle.verify_multi_stream import verify
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "multi-live.sse").write_text(
                'event: invalid\ndata: {"reason":"gateway: incomplete UART line"}\n\n',
                encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "capture producer failed: gateway: incomplete UART line"):
                verify(p, "baseline")

if __name__ == "__main__":
    unittest.main()
