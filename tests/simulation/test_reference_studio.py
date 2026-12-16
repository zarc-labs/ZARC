# SPDX-License-Identifier: Apache-2.0
import json
import shutil
from threading import Event, Thread
from concurrent.futures import ThreadPoolExecutor
import unittest
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from unittest.mock import patch

from engineering.simulation.reference_studio import StudioRun, make_server
from engineering.simulation.reference_vehicle_demo import run_demo


class ReferenceStudioTests(unittest.TestCase):
    def test_initial_and_snapshot_isolation(self):
        session = StudioRun()
        snapshot = session.snapshot()
        self.assertEqual(snapshot["state"], "READY")
        self.assertFalse(snapshot["reverse_authority"])
        snapshot["topology"]["ecus"].clear()
        self.assertEqual(len(session.snapshot()["topology"]["ecus"]), 21)

    def test_provisional_failure_and_single_use(self):
        session = StudioRun()
        def fail(*, observer):
            frame = run_demo()["record"]["graph_run"]["record"]["frames"][0]
            observer(frame)
            self.assertEqual(session.snapshot()["quality"], "PROVISIONAL_HOST_FIXTURE")
            raise RuntimeError("fixture failure")
        with patch("engineering.simulation.reference_studio.run_host_campaign", side_effect=fail):
            with self.assertRaises(RuntimeError):
                session.run()
        state = session.snapshot()
        self.assertEqual(state["state"], "FAILED")
        self.assertIsNone(state["evidence_sha256"])
        with self.assertRaises(ValueError):
            session.run()

    @unittest.skipUnless(shutil.which("cc"), "host compiler unavailable")
    def test_actual_compiled_run(self):
        session = StudioRun()
        report = session.run()
        state = session.snapshot()
        self.assertEqual(state["state"], "COMPLETED")
        self.assertEqual(state["quality"], "MATCHED_HOST_FIXTURE")
        self.assertEqual(state["topology_basis"], "HOST_RUN_DIGEST_MATCHED")
        self.assertEqual(state["topology"]["id"], "whole-vehicle-host-c-fixture")
        self.assertEqual(len(state["frames"]), 24)
        self.assertEqual(state["evidence_sha256"], report["record_sha256"])
        self.assertEqual(state["acceptance"], "NOT RUN")
        self.assertEqual(state["target_execution"], "NOT RUN")

    @unittest.skipUnless(shutil.which("cc"), "host compiler unavailable")
    def test_live_compiled_observation_before_final_match(self):
        session = StudioRun()
        original = session._observe
        first, release = Event(), Event()
        def observe(frame):
            original(frame)
            if frame["sequence"] == 0:
                first.set()
                if not release.wait(5):
                    raise RuntimeError("test observer deadline")
        session._observe = observe
        server = make_server(session)
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(session.run)
                try:
                    self.assertTrue(first.wait(10))
                    with urlopen(f"http://127.0.0.1:{server.server_port}/state", timeout=3) as response:
                        state = json.load(response)
                    self.assertEqual(state["state"], "RUNNING")
                    self.assertEqual(len(state["frames"]), 1)
                    self.assertIsNone(state["evidence_sha256"])
                    self.assertEqual(state["quality"], "PROVISIONAL_HOST_FIXTURE")
                finally:
                    release.set()
                future.result(timeout=15)
            self.assertEqual(session.snapshot()["state"], "COMPLETED")
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_loopback_read_only_routes(self):
        session = StudioRun()
        server = make_server(session)
        thread = Thread(target=server.serve_forever)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            with urlopen(base + "/state", timeout=3) as response:
                self.assertEqual(json.load(response)["state"], "READY")
                self.assertEqual(response.headers["Cache-Control"], "no-store")
            with urlopen(base, timeout=3) as response:
                self.assertIn(b"ZARC Reference Studio", response.read())
                self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
            for request, status in ((Request(base+"/run", data=b"", method="POST"), 405),
                                    (Request(base+"/missing"), 404),
                                    (Request(base+"/state", headers={"Host":"example.invalid"}), 403)):
                with self.assertRaises(HTTPError) as error:
                    urlopen(request, timeout=3)
                self.assertEqual(error.exception.code, status)
            self.assertEqual(session.snapshot()["state"], "READY")
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

if __name__ == "__main__":
    unittest.main()
