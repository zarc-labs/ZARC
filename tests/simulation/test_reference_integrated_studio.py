# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import json
import shutil
import socket
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.request import urlopen

from engineering.simulation.reference_socket_campaign import run_socket_campaign, verify_delivery
from engineering.simulation.reference_studio import StudioRun, make_server
from engineering.simulation.reference_topology import fingerprint


@unittest.skipUnless(hasattr(socket, "AF_UNIX") and shutil.which("cc"), "local sockets or C compiler unavailable")
class IntegratedStudioTests(unittest.TestCase):
    def test_completed_socket_studio_and_all_projections(self):
        session = StudioRun(socket_transport=True)
        original = session._observe
        def observe(frame):
            original(frame)
            interim = session.snapshot()
            self.assertEqual(interim["state"], "RUNNING")
            self.assertIsNone(interim["communication"])
            self.assertIsNone(interim["delivery"])
            self.assertIsNone(interim["transport_evidence_sha256"])
        session._observe = observe
        from engineering.simulation.studio_communication import build_report

        def report_without_lock(*args, **kwargs):
            acquired = session._lock.acquire(blocking=False)
            try:
                self.assertTrue(acquired, "communication fixture must not hold the Studio lock")
            finally:
                if acquired:
                    session._lock.release()
            self.assertEqual(session.snapshot()["state"], "RUNNING")
            return build_report(*args, **kwargs)

        with patch("engineering.simulation.reference_studio.build_report", side_effect=report_without_lock):
            host = session.run()
        state = session.snapshot()
        self.assertEqual(state["state"], "COMPLETED")
        self.assertEqual(state["delivery"]["connection_deliveries"], 1008)
        self.assertEqual(state["delivery"]["hop_deliveries"], 1704)
        self.assertEqual(state["evidence_sha256"], host["record_sha256"])
        self.assertEqual(len(state["transport_evidence_sha256"]), 64)
        retained = session.transport_recording()
        self.assertEqual(retained["record_sha256"], state["transport_evidence_sha256"])
        report = state["communication"]
        self.assertEqual(report["sha256"], fingerprint(report["report"]))
        self.assertEqual(report["report"]["host_evidence_sha256"], host["record_sha256"])
        self.assertEqual(len(report["report"]["observations"]), 1704)
        self.assertTrue(all(e["verification"] == "MATCHED_HOST_DATAGRAM_ONLY"
                            for e in report["report"]["observations"]))
        self.assertEqual(report["report"]["wire_execution"], "NOT RUN")
        self.assertEqual(state["acceptance"], "NOT RUN")
        self.assertFalse(state["reverse_authority"])
        server = make_server(session)
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            with urlopen(base+"/state", timeout=3) as response:
                self.assertEqual(json.load(response), state)
            with urlopen(base+"/communication", timeout=3) as response:
                self.assertEqual(json.load(response), report)
            with urlopen(base+"/transport-record", timeout=3) as response:
                self.assertEqual(json.load(response), retained)
            for i in range(24):
                with urlopen(base+f"/scene/{i}", timeout=3) as response:
                    self.assertIn(b'data-role="observer"', response.read())
        finally:
            server.shutdown(); server.server_close(); thread.join()
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "retained.json"
            path.write_text(json.dumps(retained), encoding="utf-8")
            with patch("engineering.simulation.studio_communication.execute_providers") as execute:
                replay = StudioRun.from_recording(path, retained["record_sha256"])
                execute.assert_not_called()
            snapshot = replay.snapshot()
            self.assertEqual(snapshot["frames"], state["frames"])
            self.assertEqual(snapshot["delivery"], state["delivery"])
            self.assertEqual(snapshot["evidence_sha256"], host["record_sha256"])
            self.assertEqual(snapshot["transport_evidence_sha256"], retained["record_sha256"])
            self.assertEqual(snapshot["communication"]["report"]["freshness"], "HISTORICAL")
            self.assertTrue(all(e["verification"] == "RECORDED_MATCHED_HOST_DATAGRAM_ONLY"
                                for e in snapshot["communication"]["report"]["observations"]))
            self.assertEqual(replay.transport_recording(), retained)
            with self.assertRaises(ValueError):
                StudioRun.from_recording(path, "0"*64)
            retained["record"]["delivery"]["records"][0]["value"] += 1
            retained["record"]["delivery"]["records_sha256"] = fingerprint(retained["record"]["delivery"]["records"])
            retained["record_sha256"] = fingerprint(retained["record"])
            path.write_text(json.dumps(retained), encoding="utf-8")
            with self.assertRaises(ValueError):
                StudioRun.from_recording(path, retained["record_sha256"])

    def test_resealed_wrong_delivery_refused(self):
        result = run_socket_campaign()
        record = result["record"]
        frames = record["host_run"]["record"]["host_graph"]["record"]["graph_run"]["record"]["frames"]
        changed = deepcopy(record["delivery"])
        changed["records"][0]["value"] += 1
        changed["records_sha256"] = fingerprint(changed["records"])
        with self.assertRaisesRegex(ValueError, "transcript"):
            verify_delivery(changed, frames)
        record["delivery"] = changed
        result["record_sha256"] = fingerprint(record)
        def forged(*, observer):
            for frame in frames:
                observer(frame)
            return result
        session = StudioRun(socket_transport=True)
        with patch("engineering.simulation.reference_studio.run_socket_campaign", side_effect=forged):
            with self.assertRaises(ValueError):
                session.run()
        self.assertEqual(session.snapshot()["state"], "FAILED")
        self.assertIsNone(session.snapshot()["transport_evidence_sha256"])
        self.assertIsNone(session.snapshot()["delivery"])
        self.assertIsNone(session.snapshot()["communication"])
        self.assertIsNone(session.transport_recording())

if __name__ == "__main__":
    unittest.main()
