# SPDX-License-Identifier: Apache-2.0
import unittest
import threading
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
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
        from engineering.simulation import multi_telemetry
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            for role in ROLES:
                (p / f"{role}.uart").write_bytes(synthetic(role))
            gateway = p / "gateway.uart"
            raw = synthetic("gateway")
            gateway.write_bytes(raw[:len(raw)//2])
            first_wait = threading.Event()
            def handoff(seconds):
                # The stream's first idle poll proves the reader observed the
                # partial capture; completion is released by that event instead
                # of by a wall-clock race.
                first_wait.set()
            def complete_capture():
                self.assertTrue(first_wait.wait(5), "stream never polled the capture")
                gateway.write_bytes(raw)
            writer = threading.Thread(target=complete_capture)
            writer.start()
            try:
                with patch.object(multi_telemetry.time, "sleep", side_effect=handoff):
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

    def test_reconciles_observed_identities_to_intended_topology(self):
        from engineering.simulation.multi_telemetry import reconcile_topology
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            for role in ROLES:
                (p / f"{role}.uart").write_bytes(synthetic(role))
            rows = list(stream(p, "baseline", False))
            report = reconcile_topology(ROLES, rows)
            self.assertEqual(report["missing_identities"], [])
            self.assertEqual(report["unexpected_identities"], [])
            self.assertEqual(report["identity_states"], {role: "SIMULATED" for role in ROLES})
            self.assertEqual(report["observation_environments"], ["SIL"])
            # This SIL fixture produces no measured physical observation and
            # rejects stale captures by failing the stream, not by yielding them.
            self.assertEqual(report["measured_observations"], "NOT PRODUCED")
            self.assertEqual(report["stale_observations"], "NOT PRODUCED")
            self.assertEqual(report["producer_authentication"], "NOT ASSERTED")
            self.assertEqual(report["acceptance"], "NOT RUN")

    def test_reconcile_reports_missing_and_unexpected_identities(self):
        from engineering.simulation.multi_telemetry import reconcile_topology
        rows = [{"role": "sensor", "environment": "SIL"},
                {"role": "ghost", "environment": "SIL"}]
        report = reconcile_topology(("sensor", "gateway", "body"), rows)
        self.assertEqual(report["intended_identities"], ["body", "gateway", "sensor"])
        self.assertEqual(report["observed_identities"], ["ghost", "sensor"])
        self.assertEqual(report["missing_identities"], ["body", "gateway"])
        self.assertEqual(report["unexpected_identities"], ["ghost"])
        self.assertEqual(report["identity_states"]["sensor"], "SIMULATED")
        self.assertEqual(report["identity_states"]["gateway"], "UNAVAILABLE")
        self.assertEqual(report["identity_states"]["body"], "UNAVAILABLE")
        self.assertEqual(report["unavailable_identities"], ["body", "gateway"])
        self.assertEqual(report["simulated_identities"], ["sensor"])

    def test_reconcile_validates_inputs(self):
        from engineering.simulation.multi_telemetry import reconcile_topology
        for intended in ([], (), ("sensor", "sensor"), ["sensor", 1], "sensor",
                         tuple(["r" * 129]), tuple(["r" * 128] * 65)):
            with self.subTest(intended=str(intended)[:40]):
                with self.assertRaises(ValueError):
                    reconcile_topology(intended, [])
        for row in ([{"role": ""}], [{"role": 1}], ["sensor"], "row", [{"role": "r" * 129}]):
            with self.subTest(row=str(row)[:40]):
                with self.assertRaises(ValueError):
                    reconcile_topology(("sensor",), row)


if __name__ == "__main__":
    unittest.main()
