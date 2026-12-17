"""WP10 native grant and independently read MDF candidate checks."""
# SPDX-License-Identifier: Apache-2.0
from importlib.metadata import version, PackageNotFoundError
from pathlib import Path
import tempfile
import json
import unittest
from unittest.mock import patch

from engineering.local_exchange import studio_recording as rec
from engineering.local_exchange import studio_native_recording as native
from engineering.local_exchange import studio_mdf_peer as peer

REVISION = "a" * 40


def frame(step):
    return {"sequence": step, "end_ms": step * 1000, "inputs": {},
            "outputs": {"front": {"adc": 123, "demand": 1, "output": 1, "seq": step},
                        "rear": {"adc": 456, "demand": 1, "output": 0, "seq": step},
                        "hpc": {"front_seq": step, "rear_seq": step, "bits": 1},
                        "body": {}, "power": {}}}


def scalar(tick, signal="duty"):
    return {"source": "uart", "provider": "UART_REPLAY", "clock": "DEVICE_UPTIME_MS",
            "domain": "body.device-uptime", "tick": tick, "signal": signal,
            "unit": "%" if signal == "duty" else "boolean", "value": 50 if signal == "duty" else True,
            "quality": "UNVERIFIED_OBSERVATION"}


class NativeRecordingTests(unittest.TestCase):
    @patch("engineering.simulation.p01_vehicle_view.capture_frames")
    def test_follow_and_seal(self, capture):
        capture.side_effect = [([], {}), ([frame(1)], {}), ([frame(1), frame(2)], {}),
                               ([frame(1), frame(2)], {})]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "recording.jsonl"
            result = rec.record(path, [native.source(temp, Path(temp) / "guest", 2, follow=True,
                                                      poll_interval=.001)], REVISION,
                       revision_state="MEASURED")
            self.assertEqual(result["rows"], 22)
            query = rec.query(path, source="p01", domain="front.application-grant", signal="adc")
            self.assertEqual([r["tick"] for r in query["observations"]], [1000, 2000])
            self.assertEqual(query["observations"][0]["quality"], "NATIVE_CAPTURE_MATCHED")
            self.assertEqual(query["observations"][0]["clock"], "APPLICATION_LOGICAL_MS")
            self.assertEqual(rec.query(path, domain="body.application-grant")["matched"], 0)
            with self.assertRaises(ValueError):
                rec.mdf_profile(path, "p01", "front.application-grant")

    @patch("engineering.simulation.p01_vehicle_view.capture_frames")
    def test_rewritten_grant_or_incomplete_cannot_seal(self, capture):
        changed = frame(1)
        changed["outputs"]["front"]["adc"] = 999
        cases = [([([frame(1)], {}), ([changed, frame(2)], {})], True),
                 ([([frame(1)], {})], False),
                 ([([frame(1), frame(2)], {}), ([changed, frame(2)], {})], False)]
        with tempfile.TemporaryDirectory() as temp:
            for index, (snapshots, follow) in enumerate(cases):
                capture.side_effect = snapshots
                path = Path(temp) / str(index)
                with self.assertRaises(ValueError):
                    rec.record(path, [native.source(temp, Path(temp) / "guest", 2, follow=follow,
                                                    poll_interval=.001)], REVISION,
              revision_state="MEASURED")
                with self.assertRaises(ValueError):
                    rec.query(path)

    @patch("engineering.simulation.p01_vehicle_view.capture_frames")
    def test_cancellation_while_consuming_last_frame_cannot_seal(self, capture):
        capture.return_value = ([frame(1)], {})
        cancelled = False

        def drain():
            nonlocal cancelled
            for index, row in enumerate(native.source(
                    "unused", "unused", 1, cancelled=lambda: cancelled)):
                if index == 10:
                    cancelled = True
                yield row

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "cancelled.jsonl"
            with self.assertRaisesRegex(ValueError, "acquisition cancelled"):
                rec.record(path, [drain()], REVISION, revision_state="MEASURED")
            with self.assertRaises(ValueError):
                rec.query(path)
        self.assertEqual(capture.call_count, 1)

    @patch("engineering.simulation.p01_vehicle_view.capture_frames")
    def test_cancel_or_expire_during_final_revalidation_cannot_seal(self, capture):
        for stop in ("cancelled", "duration exceeded"):
            with self.subTest(stop=stop), tempfile.TemporaryDirectory() as temp:
                cancelled = False
                now = 0.0
                reads = 0

                def snapshot(*_):
                    nonlocal cancelled, now, reads
                    reads += 1
                    if reads == 2:
                        if stop == "cancelled":
                            cancelled = True
                        else:
                            now = 2.0
                    return [frame(1)], {}

                capture.side_effect = snapshot
                path = Path(temp) / "unsealed.jsonl"
                with patch.object(native.time, "monotonic", lambda: now):
                    with self.assertRaisesRegex(ValueError, "acquisition " + stop):
                        rec.record(path, [native.source(temp, Path(temp) / "guest", 1,
                                                       duration_limit=1,
                                                       cancelled=lambda: cancelled)], REVISION,
              revision_state="MEASURED")
                self.assertEqual(reads, 2)
                with self.assertRaises(ValueError):
                    rec.query(path)

    def test_completed_run_records_all_observed_roles(self):
        captured = frame(1)
        for edge in ("body", "power"):
            captured["outputs"][edge] = {"demand": 1, "epoch": 1, "tx_seq": 3,
                                         "matched_zone_rx_seq": 4}
        report = {"state": "COMPLETED", "native_execution": "PASS_SCOPED",
                  "acceptance": "NOT RUN", "run_id": "a" * 32,
                  "observations": {"frame_count": 1, "projection": {
                      "quality": "NATIVE_CAPTURE_MATCHED", "frames": [captured]}}}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "run.jsonl"
            result = rec.record(path, [native.completed_run(report)], REVISION, revision_state="MEASURED")
            self.assertEqual(result["rows"], 19)
            rows = rec.query(path, source="p01-" + "a" * 32, domain="body.application-grant")
            self.assertEqual(rows["matched"], 4)
            self.assertEqual(rows["observations"][0]["clock"], "APPLICATION_LOGICAL_MS")
        report["state"] = "FAILED"
        with self.assertRaises(ValueError):
            next(native.completed_run(report))

    def test_invalid_bounds(self):
        for kwargs in ({"expected_steps": 0}, {"expected_steps": 3601},
                       {"expected_steps": 1, "duration_limit": float("inf")},
                       {"expected_steps": 1, "poll_interval": 0}):
            with self.assertRaises(ValueError):
                next(native.source("unused", "unused", **kwargs))


class PeerTests(unittest.TestCase):
    def test_peer_channel_contract(self):
        from types import SimpleNamespace

        class Vector(list):
            ndim = 1

            def __init__(self, items, kind):
                super().__init__(items)
                self.dtype = SimpleNamespace(kind=kind)

        class Reader(dict):
            masterChannelList = {"time": ["time", "duty"]}

            def get_channel_data(self, key):
                return self[key]["data"]

        reader = Reader(time={"unit": "s", "masterType": 1, "data": Vector([.001, .002], "f")},
                        duty={"master": "time", "unit": "%", "data": Vector([50, 50], "i")})
        expected = {"duty": [scalar(1), scalar(2)]}
        self.assertEqual(peer.check_channels(expected, reader)["duty"]["samples"], 2)
        reader["duty"]["data"][0] = 51
        with self.assertRaises(ValueError):
            peer.check_channels(expected, reader)
        reader["duty"]["data"][0] = 50
        reader["time"]["data"][0] = .003
        with self.assertRaises(ValueError):
            peer.check_channels(expected, reader)

    def test_real_writer_and_separate_reader_when_pinned(self):
        try:
            available = version("asammdf") == rec.MDF_PACKAGE and version(peer.PEER) == peer.PEER_VERSION
        except PackageNotFoundError:
            available = False
        if not available:
            self.skipTest("Pinned optional MDF writer and reader not installed")
        with tempfile.TemporaryDirectory() as temp:
            path, folder = Path(temp) / "recording.jsonl", Path(temp) / "export"
            rec.record(path, [[scalar(100), scalar(100, "button"),
                               scalar(200), scalar(200, "button")]], REVISION, revision_state="MEASURED")
            rec.export_mdf(path, folder, "uart", "body.device-uptime")
            report = peer.verify(path, folder)
            self.assertEqual(report["selected_profile_verdict"], "PASS")
            self.assertEqual(report["acceptance"], "NOT RUN")
            self.assertEqual(set(report["channels"]), {"duty", "button"})
            self.assertEqual(report["retained_source"]["channels"]["duty"]["quality"],
                             "UNVERIFIED_OBSERVATION")
            self.assertFalse(report["quality_verified_from_mdf"])
            self.assertEqual(report["synchronized_replay"], "NOT RUN")
            manifest_path = folder / "manifest.json"
            original = manifest_path.read_bytes()
            changed = json.loads(original)
            changed["retained_source"]["clock"]["external_mapping"] = "PTP"
            manifest_path.write_text(json.dumps(changed), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "metadata mismatch"):
                peer.verify(path, folder)
            manifest_path.write_bytes(original)
            with (folder / "measurement.mf4").open("ab") as stream:
                stream.write(b"changed")
            with self.assertRaises(ValueError):
                peer.verify(path, folder)


if __name__ == "__main__":
    unittest.main()
