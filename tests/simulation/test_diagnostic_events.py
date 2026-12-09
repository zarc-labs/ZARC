"""Synthetic fixture event manager regression tests."""
# SPDX-License-Identifier: MIT
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from engineering.simulation.diagnostic_events import (
    EventManager, EventPolicy, MAX_COUNT, MAX_SNAPSHOT_BYTES,
    load_event_history, save_event_history,
)


class DiagnosticEventsTests(unittest.TestCase):
    def setUp(self):
        self.code = "FIXTURE_LIGHT"
        self.manager = EventManager([EventPolicy(self.code, 2, 2, 2, 10)],
                                    {"lamp_indicator": [self.code], "independent": []})

    def sample(self, now, failed, **conditions):
        return self.manager.sample(self.code, now=now, failed=failed, measurement=7, **conditions)

    def test_debounce_freeze_and_aging(self):
        self.assertEqual(self.sample(1, True)["status"], "PENDING")
        event = self.sample(2, True)
        self.assertEqual(event["status"], "CONFIRMED")
        self.assertEqual(event["occurrences"], 1)
        self.assertEqual(event["freeze_frame"], {"fixture_time_ms": 2, "measurement": 7})
        self.assertEqual(self.sample(3, True)["occurrences"], 1)
        self.assertEqual(self.sample(4, False)["status"], "CONFIRMED")
        self.assertEqual(self.sample(5, False)["status"], "PASSED")
        self.assertTrue(self.sample(6, False)["freeze_frame"] is None)
        self.assertEqual(self.sample(7, True)["status"], "PENDING")
        self.assertEqual(self.sample(8, True)["occurrences"], 2)

    def test_enable_and_storage(self):
        self.sample(1, True, storage=False)
        event = self.sample(2, True, storage=False)
        self.assertEqual(event["status"], "CONFIRMED")
        self.assertEqual(event["measured"], "FAILED")
        self.assertFalse(event["stored"])
        self.assertTrue(self.sample(3, True)["stored"])
        event = self.sample(4, True, enabled=False, storage=False)
        self.assertEqual(event["measured"], "FAILED")
        self.assertEqual(event["status"], "UNKNOWN")
        self.assertTrue(event["stored"])

    def test_availability_stale_unknown_and_reset(self):
        self.assertEqual(self.manager.observe(0)["availability"]["lamp_indicator"], "UNKNOWN")
        self.sample(1, True)
        self.sample(2, True)
        state = self.manager.observe(3)
        self.assertEqual(state["availability"], {"lamp_indicator": "INHIBITED", "independent": "AVAILABLE"})
        self.assertEqual(self.manager.observe(12)["availability"]["lamp_indicator"], "UNKNOWN")
        self.assertEqual(self.sample(13, None)["status"], "UNKNOWN")
        reset = self.manager.reset(14)
        self.assertEqual(reset["persistence"], "EXPLICIT_SNAPSHOT_ONLY")
        self.assertEqual(reset["events"][self.code]["occurrences"], 0)

    def test_refusals_and_copy(self):
        self.sample(1, True)
        for now in (0, 1):
            with self.assertRaises(ValueError):
                self.sample(now, True)
        with self.assertRaises(ValueError):
            self.manager.sample("REAL_CODE", failed=True, now=2, measurement=0)
        with self.assertRaises(ValueError):
            EventPolicy("P0001", 1, 1, 1, 1)
        result = self.manager.observe(2)
        result["events"][self.code]["status"] = "PASSED"
        self.assertEqual(self.manager.observe(2)["events"][self.code]["status"], "PENDING")

    def test_bounded_counters(self):
        manager = EventManager([EventPolicy(self.code, 1, 1, 1, 10)], {})
        for now in range(MAX_COUNT + 1):
            event = manager.sample(self.code, now=now, failed=True, measurement=None)
        self.assertEqual(event["failures"], MAX_COUNT)
        self.assertEqual(event["occurrences"], 1)

    def test_retention_and_tamper(self):
        self.sample(1, True)
        self.sample(2, True)
        snapshot = self.manager.snapshot(3)
        with self.assertRaisesRegex(ValueError, "reset required"):
            self.manager.restore(snapshot["record"], snapshot["sha256"], 4)
        self.manager.reset(4)
        bad = self.manager.snapshot(4)["record"]
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.manager.restore(bad, snapshot["sha256"], 5)
        restored = self.manager.restore(snapshot["record"], snapshot["sha256"], 5)
        self.assertEqual(restored["events"][self.code]["occurrences"], 1)
        self.assertTrue(restored["events"][self.code]["stored"])
        self.assertEqual(restored["availability"]["lamp_indicator"], "UNKNOWN")
        self.assertEqual(self.sample(6, True)["status"], "PENDING")
        self.assertEqual(self.sample(7, True)["occurrences"], 2)

    def test_stale_gap_restarts_qualification(self):
        self.sample(1, True)
        self.assertEqual(self.sample(11, True)["status"], "PENDING")
        self.assertEqual(self.sample(12, True)["status"], "CONFIRMED")


    def test_file_history_restart_and_refusal(self):
        self.sample(1, True)
        self.sample(2, True)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "history.json"
            digest = save_event_history(self.manager, path, now=3)
            restarted = EventManager([EventPolicy(self.code, 2, 2, 2, 10)],
                                     {"lamp_indicator": [self.code], "independent": []})
            before = restarted.observe(0)
            original = path.read_bytes()
            for data in (original[:-1], b"x" * (MAX_SNAPSHOT_BYTES + 1)):
                path.write_bytes(data)
                with self.assertRaisesRegex(ValueError, "fingerprint"):
                    load_event_history(restarted, path, digest, now=4)
                self.assertEqual(restarted.observe(0), before)
            path.write_bytes(original)
            with self.assertRaisesRegex(ValueError, "fingerprint"):
                load_event_history(restarted, path, "0" * 64, now=4)
            self.assertEqual(restarted.observe(0), before)
            restored = load_event_history(restarted, path, digest, now=4)
            event = restored["events"][self.code]
            self.assertEqual(event["occurrences"], 1)
            self.assertEqual(event["freeze_frame"], {"fixture_time_ms": 2, "measurement": 7})
            self.assertEqual(event["measured"], "UNKNOWN")
            self.assertEqual(restored["availability"]["lamp_indicator"], "UNKNOWN")
            with self.assertRaisesRegex(ValueError, "reset required"):
                load_event_history(restarted, path, digest, now=5)

    def test_failed_replace_preserves_previous_history(self):
        self.sample(1, True)
        self.sample(2, True)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "history.json"
            save_event_history(self.manager, path, now=3)
            original = path.read_bytes()
            self.sample(4, False)
            with patch("engineering.simulation.diagnostic_events.os.replace", side_effect=OSError("fixture failure")):
                with self.assertRaises(OSError):
                    save_event_history(self.manager, path, now=5)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_directory_sync_failure_after_replacement(self):
        """A failed directory sync after a successful replacement is reported.

        The new file is already visible, but no digest is returned and the
        fixture clock does not advance, so the caller cannot mistake an
        unconfirmed outcome for durable history.
        """
        self.sample(1, True)
        self.sample(2, True)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "history.json"
            save_event_history(self.manager, path, now=3)
            self.sample(4, False)
            failure = ValueError("history replaced but directory durability is unconfirmed")
            with patch("engineering.simulation.diagnostic_events._sync_directory",
                       side_effect=failure):
                with self.assertRaisesRegex(ValueError, "durability"):
                    save_event_history(self.manager, path, now=5)
            self.assertEqual(json.loads(path.read_text())["fixture_time_ms"], 5)
            self.assertEqual(list(path.parent.iterdir()), [path])
            # now=4 is still accepted, proving the failed save did not commit time.
            save_event_history(self.manager, path, now=4)

    def test_occurrence_counter_saturates_across_episodes(self):
        manager = EventManager([EventPolicy(self.code, 1, 1, 1, 10)], {})
        for episode in range(MAX_COUNT + 1):
            event = manager.sample(self.code, failed=True, now=2 * episode, measurement=episode)
            manager.sample(self.code, failed=False, now=2 * episode + 1, measurement=None)
        self.assertEqual(event["occurrences"], MAX_COUNT)
        self.assertEqual(event["freeze_frame"]["measurement"], MAX_COUNT)

    def test_configured_inhibit_conditions_golden_combinations(self):
        second = "FIXTURE_SECOND"
        manager = EventManager([EventPolicy(self.code, 2, 1, 2, 10),
                                EventPolicy(second, 2, 1, 2, 10)],
                               {"strict": {self.code: ["CONFIRMED", "PENDING", "UNKNOWN"],
                                           second: ["CONFIRMED"]},
                                "ordinary": [self.code, second], "independent": []})

        def check(now, strict, ordinary):
            self.assertEqual(manager.observe(now)["availability"],
                             {"strict": strict, "ordinary": ordinary,
                              "independent": "AVAILABLE"})

        def sample(code, now, failed, **conditions):
            manager.sample(code, now=now, failed=failed, measurement=None, **conditions)

        check(0, "INHIBITED", "UNKNOWN")
        sample(self.code, 1, False)
        check(1, "UNKNOWN", "UNKNOWN")
        sample(second, 2, False)
        check(2, "AVAILABLE", "AVAILABLE")
        sample(self.code, 3, True, storage=False)
        check(3, "INHIBITED", "UNKNOWN")
        sample(self.code, 4, True, storage=False)
        check(4, "INHIBITED", "INHIBITED")
        sample(second, 5, True)
        sample(second, 6, True)
        sample(self.code, 7, False)
        check(7, "INHIBITED", "INHIBITED")
        sample(second, 8, False)
        check(8, "AVAILABLE", "AVAILABLE")
        sample(self.code, 9, True, enabled=False)
        check(9, "INHIBITED", "UNKNOWN")
        sample(self.code, 10, False)
        check(18, "UNKNOWN", "UNKNOWN")
        check(20, "INHIBITED", "UNKNOWN")

    def test_inhibit_policy_validation_and_snapshot_binding(self):
        policy = EventPolicy(self.code, 1, 1, 1, 10)
        for states in ([], ["PASSED"], ["UNKNOWN"], ["CONFIRMED", "CONFIRMED"],
                       ["CONFIRMED", "BOGUS"], "CONFIRMED"):
            with self.subTest(states=states), self.assertRaises(ValueError):
                EventManager([policy], {"function": {self.code: states}})
        original = EventManager([policy], {"function": {self.code: ["CONFIRMED", "UNKNOWN"]}})
        original.sample(self.code, now=1, failed=True, measurement=7)
        snapshot = original.snapshot(2)
        reordered = EventManager([policy], {"function": {self.code: ["UNKNOWN", "CONFIRMED"]}})
        self.assertEqual(reordered.restore(snapshot["record"], snapshot["sha256"], 3)
                         ["availability"]["function"], "INHIBITED")
        different = EventManager([policy], {"function": [self.code]})
        with self.assertRaisesRegex(ValueError, "snapshot identity"):
            different.restore(snapshot["record"], snapshot["sha256"], 3)
