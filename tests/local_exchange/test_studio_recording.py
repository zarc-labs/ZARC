"""Scoped recording regression and load checks; synthetic workload, not native evidence."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from engineering.local_exchange import studio_recording as rec
from engineering.local_exchange.studio_capture_view import ROLES

REVISION = "a" * 40


def sample(tick, source="uart-baseline", **changes):
    return dict({"source": source, "provider": "UART_REPLAY", "clock": "DEVICE_UPTIME_MS",
                 "domain": "body.device-uptime", "tick": tick, "signal": "duty", "unit": "%",
                 "value": tick % 101, "quality": "UNVERIFIED_OBSERVATION"}, **changes)


def uart_rows():
    for role in ROLES:
        def row(marker, event=None):
            return {"schema": "zarc.multi-ecu-observation/1", "mode": "RECORDED_REPLAY",
                    "variant": "baseline", "role": role, "quality": "UNVERIFIED_OBSERVATION",
                    "environment": "SIL", "acceptance": "NOT RUN", "reverse_authority": False,
                    "clock_domain": role + ".device-uptime", "lifecycle": marker, "observation": event}
        yield row("READY")
        if role == "gateway":
            yield row("REJECTED_MALFORMED_FIXTURE")
        for seq in range(3):
            yield row(None, {"role": role, "sequence": seq, "device_uptime_ms": seq + 1,
                             "button": seq == 1, "duty": 50 if seq == 1 else 0})
        yield row("DONE")


class RecordingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "capture.jsonl"

    def test_round_robin_search_time_and_pagination(self):
        result = rec.record(self.path, [(sample(i) for i in range(5)),
                                        (sample(i, "second") for i in range(5))], REVISION,
                    revision_state="MEASURED")
        self.assertEqual(result["rows"], 10)
        first = rec.query(self.path, limit=2)
        self.assertEqual([r["source"] for r in first["observations"]], ["uart-baseline", "second"])
        self.assertTrue(first["truncated"])
        second = rec.query(self.path, source="second", domain="body.device-uptime", start=1,
                           end=3, search="DUTY", limit=1, offset=1)
        self.assertEqual(second["matched"], 3)
        self.assertEqual(second["observations"][0]["tick"], 2)
        self.assertEqual(second["recording"]["sha256"], result["sha256"])
        with self.assertRaises(ValueError):
            rec.query(self.path, start=1)
        with self.assertRaises(FileExistsError):
            rec.record(self.path, [[sample(1)]], REVISION, revision_state="MEASURED")

    def test_corruption_trailing_and_partial_rejected(self):
        rec.record(self.path, [[sample(1), sample(2)]], REVISION, revision_state="MEASURED")
        original = self.path.read_bytes()
        for data in (original + b"\n", original.replace(b'"value":1', b'"value":9'),
                     b"\n".join(original.splitlines()[:-1]) + b"\n"):
            self.path.write_bytes(data)
            with self.assertRaises(ValueError):
                rec.query(self.path)

    def test_limits_and_domain_metadata(self):
        for index, (rows, options) in enumerate((
                ([sample(1), sample(2)], {"max_rows": 1}),
                ([sample(i) for i in range(100)], {"max_bytes": 8192}),
                ([sample(1), sample(1)], {}),
                ([sample(1), sample(2, signal="button", provider="FUNCTIONAL_MODEL",
                                    clock="LOGICAL_TICK", quality="FUNCTIONAL_MODEL")], {}),
                ([sample(1, value=1.5)], {}))):
            path = self.path.with_name(str(index))
            with self.subTest(index=index), self.assertRaises(ValueError):
                rec.record(path, [rows], REVISION, revision_state="MEASURED", **options)
            with self.assertRaises(ValueError):
                rec.query(path)

    def test_uart_capture_mapping_and_incomplete_source(self):
        result = rec.record(self.path, [rec.uart_source(uart_rows(), "baseline", False)], REVISION,
                    revision_state="MEASURED")
        self.assertEqual(result["rows"], 24)
        rows = rec.query(self.path, domain="body.device-uptime")["observations"]
        self.assertEqual([r["value"] for r in rows], [False, 0, True, 50, False, 0])
        other = self.path.with_name("incomplete")
        with self.assertRaises(ValueError):
            rec.record(other, [rec.uart_source(list(uart_rows())[:-1], "baseline", False)], REVISION,
               revision_state="MEASURED")
        with self.assertRaises(ValueError):
            rec.query(other)

    def test_functional_provider_contract(self):
        from engineering.simulation.provider_session import ProviderSession
        session = ProviderSession()
        session.configure("functional", {"ecus": [{"id": "body", "isa": "arm", "memory_bytes": 64,
                          "peripherals": {"lamp": "gpio", "motor": "pwm"}}]})
        session.schedule(10, "body", "lamp", 1)
        session.schedule(20, "body", "motor", 5000)
        result = rec.record(self.path, [rec.functional_source(session)], REVISION, revision_state="MEASURED")
        self.assertEqual(result["rows"], 4)
        rows = rec.query(self.path, signal="motor")["observations"]
        self.assertEqual([(r["tick"], r["value"], r["unit"]) for r in rows],
                         [(10, 0, "0.01%"), (20, 5000, "0.01%")])
        self.assertEqual(session.observe()["state"], "STOPPED")
        with self.assertRaises(ValueError):
            rec.mdf_profile(self.path, "functional", "body")

    def test_comparison_plot_and_mdf_profile(self):
        rec.record(self.path, [[sample(1, signal="<script>"), sample(2, signal="<script>")]], REVISION, revision_state="MEASURED")
        second = self.path.with_name("second")
        rec.record(second, [[sample(3)]], REVISION, revision_state="MEASURED")
        results = rec.compare(self.path, second)
        self.assertEqual(results["alignment"], "NOT ASSERTED")
        page = rec.chart_html(results["recordings"])
        self.assertIn("Recording 2", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn("<script>", page)
        metadata, channels = rec.mdf_profile(second, "uart-baseline", "body.device-uptime")
        self.assertEqual(metadata["rows"], 1)
        self.assertEqual(channels["duty"][0]["value"], 3)
        destination = self.path.with_name("mdf")
        with patch.object(rec, "version", return_value="0.0"), self.assertRaises(ValueError):
            rec.export_mdf(second, destination, "uart-baseline", "body.device-uptime")
        self.assertFalse(destination.exists())

    def test_streaming_load(self):
        count = 20000
        result = rec.record(self.path, [(sample(i) for i in range(count))], REVISION,
                    revision_state="MEASURED")
        self.assertEqual(result["rows"], count)
        page = rec.query(self.path, limit=10, offset=count - 10)
        self.assertEqual(page["observations"][-1]["tick"], count - 1)
        self.assertEqual(page["matched"], count)
        self.assertFalse(page["truncated"])


class MDFPeerIntegrityTests(unittest.TestCase):
    def test_duplicate_manifest_keys_refused(self):
        import json
        from engineering.local_exchange.studio_mdf_peer import _unique_pairs
        with self.assertRaises(ValueError):
            json.loads('{"channel":{"unit":"s","unit":"ms"}}', object_pairs_hook=_unique_pairs)


if __name__ == "__main__":
    unittest.main()
