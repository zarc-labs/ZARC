"""Transport tests do not claim native emulator execution."""
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest

from engineering.simulation.p01_live import publish, run_observed


class LiveTest(unittest.TestCase):
    def test_atomic_snapshot_and_bound(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "live.json"
            publish(path, {"frames": [1]})
            publish(path, {"frames": [2]})
            with self.assertRaises(ValueError):
                publish(path, {"frames": ["x" * 65536]})
            self.assertEqual(json.loads(path.read_text()), {"frames": [2]})
            self.assertEqual(list(Path(tmp).iterdir()), [path])

    def test_existing_runner_and_provisional_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "live.json"
            frame = {"outputs": {"body": {"demand": 1}, "power": {"demand": 0}}}

            class Demo:
                scenario = {"demands": [1]}

                def snapshot(self):
                    return {"quality": "NATIVE_CAPTURE_MATCHED", "frames": [frame]}

                def run(self):
                    deadline = time.monotonic() + 2
                    while not path.exists() and time.monotonic() < deadline:
                        time.sleep(.005)
                    return {"state": "FAILED"}

            result = run_observed(Demo(), path, "a" * 64, .01)
            self.assertEqual(result["state"], "FAILED")
            value = json.loads(path.read_text())
            self.assertEqual(value["frames"], [frame])
            self.assertEqual(value["project_input_sha256"], "a" * 64)
            self.assertEqual(value["acceptance"], "NOT RUN")
            self.assertNotIn("campaign_sha256", value)

    def test_completed_runner_publishes_final_matched_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "live.json"
            frame = {"outputs": {"body": {"demand": 1}, "power": {"demand": 0}}}
            first_poll = threading.Event()
            completed = threading.Event()

            class Demo:
                scenario = {"demands": [1]}

                def snapshot(self):
                    if completed.is_set():
                        return {"quality": "NATIVE_CAPTURE_MATCHED", "frames": [frame]}
                    first_poll.set()
                    return {"quality": "WAITING", "frames": []}

                def run(self):
                    if not first_poll.wait(2):
                        raise AssertionError("observer did not start")
                    completed.set()
                    return {"state": "COMPLETED"}

            result = run_observed(Demo(), path, "a" * 64, 5)
            self.assertEqual(result, {"state": "COMPLETED"})
            value = json.loads(path.read_text())
            self.assertEqual(value["frames"], [frame])
            self.assertEqual(value["acceptance"], "NOT RUN")
            self.assertNotIn("campaign_sha256", value)

    def test_reject_long_or_unpinned(self):
        class Demo:
            scenario = {"demands": [1] * 33}
        with self.assertRaises(ValueError):
            run_observed(Demo(), Path("unused"), "a" * 64)
        with self.assertRaises(ValueError):
            run_observed(Demo(), Path("unused"), "invalid")


if __name__ == "__main__":
    unittest.main()
