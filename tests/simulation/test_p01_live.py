"""Transport tests do not claim native emulator execution."""
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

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
            published = threading.Event()

            class Demo:
                scenario = {"demands": [1]}

                def snapshot(self):
                    return {"quality": "NATIVE_CAPTURE_MATCHED", "frames": [frame]}

                def run(self):
                    # Event-driven handoff replaces the wall-clock poll of the snapshot
                    # file: the runner returns once the observer's first provisional
                    # publication is complete, never merely once 5 ms have passed.
                    if not published.wait(2):
                        raise AssertionError("observer published no provisional snapshot")
                    return {"state": "FAILED"}

            def record(path, value):
                publish(path, value)
                published.set()

            with patch("engineering.simulation.p01_live.publish", side_effect=record):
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


    def test_failed_publication_preserves_previous_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "live.json"
            publish(path, {"frames": [1]})
            before = path.read_bytes()
            with patch("engineering.simulation.p01_live.os.replace", side_effect=OSError("failed")):
                with self.assertRaises(OSError):
                    publish(path, {"frames": [1, 2]})
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(list(Path(tmp).iterdir()), [path])
            publish(path, {"frames": [1, 2]})
            self.assertEqual(json.loads(path.read_text()), {"frames": [1, 2]})

    def test_final_projection_must_extend_published_prefix(self):
        first = {"outputs": {"body": {"demand": 1}, "power": {"demand": 0}}}
        second = {"outputs": {"body": {"demand": 0}, "power": {"demand": 1}}}
        for final_frames, expected in (([first, second], [first, second]),
                                       ([second, first], [first]),
                                       ([first], [first]),
                                       ([first, second, first], [first]),
                                       ([first, {"outputs": {"body": {}, "power": {"demand": 1}}}], [first])):
            with self.subTest(final_frames=final_frames), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "live.json"
                published = threading.Event()
                completed = threading.Event()

                class Demo:
                    scenario = {"demands": [1, 0]}

                    def snapshot(self):
                        return {"quality": "NATIVE_CAPTURE_MATCHED",
                                "frames": final_frames if completed.is_set() else [first]}

                    def run(self):
                        if not published.wait(2):
                            raise AssertionError("initial publication missing")
                        completed.set()
                        return {"state": "COMPLETED"}

                def record(path, value):
                    publish(path, value)
                    published.set()

                with patch("engineering.simulation.p01_live.publish", side_effect=record):
                    self.assertEqual(run_observed(Demo(), path, "a" * 64, 5), {"state": "COMPLETED"})
                value = json.loads(path.read_text())
                self.assertEqual(value["frames"], expected)
                self.assertEqual(value["acceptance"], "NOT RUN")
                self.assertNotIn("campaign_sha256", value)


    def test_transient_transport_failure_is_counted_in_the_snapshot(self):
        frame = {"outputs": {"body": {"demand": 1}, "power": {"demand": 0}}}
        polled = threading.Semaphore(0)

        class Demo:
            scenario = {"demands": [1]}
            polls = 0

            def snapshot(self):
                Demo.polls += 1
                polled.release()
                if Demo.polls == 1:
                    raise OSError("capture device busy")
                return {"quality": "NATIVE_CAPTURE_MATCHED", "frames": [frame]}

            def run(self):
                # The runner waits on the observer's own poll handoff, not a clock:
                # two releases mean two snapshots have actually been attempted.
                for _ in range(2):
                    if not polled.acquire(timeout=2):
                        break
                return {"state": "COMPLETED"}

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "live.json"
            self.assertEqual(run_observed(Demo(), path, "a" * 64, .01), {"state": "COMPLETED"})
            value = json.loads(path.read_text())
            self.assertEqual(value["frames"], [frame])
            self.assertEqual(value["observation"]["failed_transient"], 1)
            self.assertGreaterEqual(value["observation"]["polls"], 2)
            self.assertEqual(value["last_transient_failure"]["exception_type"], "OSError")
            self.assertEqual(value["last_transient_failure"]["message"], "capture device busy")
            self.assertNotIn("campaign_sha256", value)

    def test_zero_frame_run_states_that_it_saw_no_frames(self):
        class Demo:
            scenario = {"demands": [1]}

            def snapshot(self):
                return {"quality": "WAITING", "frames": []}

            def run(self):
                return {"state": "COMPLETED"}

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "live.json"
            self.assertEqual(run_observed(Demo(), path, "a" * 64, 5), {"state": "COMPLETED"})
            value = json.loads(path.read_text())
            self.assertEqual(value["frames"], [])
            self.assertEqual(value["observation"]["published"], 0)
            self.assertGreaterEqual(value["observation"]["polls"], 1)
            self.assertEqual(value["observation"]["skipped_incomplete"],
                             value["observation"]["polls"])
            self.assertEqual(value["acceptance"], "NOT RUN")

    def test_malformed_frame_structure_is_not_a_transient_gap(self):
        # KeyError on a missing outputs/body key is a programming error, not an
        # incomplete capture, so it has to reach the caller instead of passing.
        class Demo:
            scenario = {"demands": [1]}

            def snapshot(self):
                return {"quality": "NATIVE_CAPTURE_MATCHED", "frames": [{"outputs": {}}]}

            def run(self):
                return {"state": "COMPLETED"}

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "live.json"
            with patch("engineering.simulation.p01_live.threading.excepthook", lambda info: None):
                with self.assertRaises(KeyError):
                    run_observed(Demo(), path, "a" * 64, 5)
            self.assertFalse(path.exists())

    def test_changed_publish_signature_is_not_a_transient_gap(self):
        class Demo:
            scenario = {"demands": [1]}

            def snapshot(self):
                return {"quality": "NATIVE_CAPTURE_MATCHED",
                        "frames": [{"outputs": {"body": {"demand": 1}, "power": {"demand": 0}}}]}

            def run(self):
                return {"state": "COMPLETED"}

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "live.json"
            with patch("engineering.simulation.p01_live.publish",
                       side_effect=TypeError("publish() takes no keyword arguments")), \
                 patch("engineering.simulation.p01_live.threading.excepthook", lambda info: None):
                with self.assertRaises(TypeError):
                    run_observed(Demo(), path, "a" * 64, 5)
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
