"""Synthetic fixture event manager regression tests."""
# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from engineering.simulation.diagnostic_events import (
    EventManager, EventPolicy, MAX_COUNT, MAX_EVENTS, MAX_SNAPSHOT_BYTES, MAX_TIME,
    _sync_directory, load_event_history, save_event_history,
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
        self.sample(1, True)
        self.sample(2, True)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "history.json"
            original = save_event_history(self.manager, path, now=3)
            self.sample(4, False)
            with patch("engineering.simulation.diagnostic_events._sync_directory",
                       side_effect=ValueError("history replaced but directory durability is unconfirmed")):
                with self.assertRaisesRegex(ValueError, "durability"):
                    save_event_history(self.manager, path, now=5)
            self.assertEqual(json.loads(path.read_text())["fixture_time_ms"], 5)
            self.assertEqual(list(path.parent.iterdir()), [path])
            self.assertNotEqual(EventManager._digest(json.loads(path.read_text())), original)
            # Failure must not commit fixture time, even if the new file is visible.
            self.manager.observe(4)
            digest = save_event_history(self.manager, path, now=4)
            self.assertEqual(EventManager._digest(json.loads(path.read_text())), digest)

    def test_history_owner_endpoint_and_destination_are_refused(self):
        # None of these guards was exercised before: dropping the manager type check,
        # the fingerprint shape, the missing-file refusal or the destination refusal all
        # left the suite green.
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "history.json"
            with self.subTest(owner="save"), self.assertRaisesRegex(ValueError, "invalid event manager"):
                save_event_history(object(), path, now=1)
            with self.subTest(owner="load"), self.assertRaisesRegex(ValueError, "invalid event manager"):
                load_event_history(object(), path, "0" * 64, now=1)
            with self.assertRaisesRegex(ValueError, "trusted history fingerprint"):
                load_event_history(self.manager, path, "nope", now=1)
            with self.assertRaisesRegex(ValueError, "history unavailable"):
                load_event_history(self.manager, path, "0" * 64, now=1)
            self.assertFalse(path.exists())
            self.sample(1, True)
            self.sample(2, True)
            digest = save_event_history(self.manager, path, now=3)
            self.manager.reset(4)
            with self.assertRaisesRegex(ValueError, "invalid history destination"):
                save_event_history(self.manager, root, now=4)
            self.assertEqual(load_event_history(self.manager, path, digest, now=4)
                             ["events"][self.code]["occurrences"], 1)

    @unittest.skipIf(sys.platform == "win32", "POSIX symlink required")
    def test_symlinked_history_endpoint_is_refused(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "history.json"
            self.sample(1, True)
            self.sample(2, True)
            digest = save_event_history(self.manager, path, now=3)
            alias = root / "alias.json"
            alias.symlink_to(path)
            self.manager.reset(4)
            with self.assertRaisesRegex(ValueError, "invalid history destination"):
                save_event_history(self.manager, alias, now=4)
            with self.assertRaisesRegex(ValueError, "history unavailable"):
                load_event_history(self.manager, alias, digest, now=4)
            self.assertEqual(json.loads(path.read_bytes())["fixture_time_ms"], 3)

    def test_directory_durability_is_posix_only(self):
        # Pin the declared limitation instead of leaving it implied: off POSIX the helper
        # confirms nothing and must not touch a handle, on POSIX a failed sync is a refusal.
        with patch("os.name", "nt"), patch("os.open",
                                           side_effect=AssertionError("no handle off POSIX")):
            _sync_directory("unused")
        with patch("os.name", "posix"), patch("os.open", side_effect=OSError("fixture")):
            with self.assertRaisesRegex(ValueError, "durability"):
                _sync_directory("unused")

    def test_snapshot_budget_is_a_forward_guard(self):
        # Measured: the largest record this fixture can build sits well inside the budget,
        # so the save-side refusal cannot fire while MAX_EVENTS bounds the inventory. If a
        # future change widens either bound, this assertion is what forces the revisit.
        codes = ["FIXTURE_%02d" % index + "A" * 46 for index in range(MAX_EVENTS)]
        manager = EventManager([EventPolicy(code, 1, 1, 1, 10) for code in codes],
                               {("F%03d" % index): codes[:8] for index in range(MAX_EVENTS)})
        for index, code in enumerate(codes):
            manager.sample(code, now=2 * index + 1, failed=True, measurement=MAX_TIME)
            manager.sample(code, now=2 * index + 2, failed=False, measurement=MAX_TIME)
        raw = json.dumps(manager.snapshot(2 * MAX_EVENTS + 3)["record"], sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")
        self.assertLess(len(raw), MAX_SNAPSHOT_BYTES // 4)
        # The branch is live even though the threshold is not reachable at these bounds:
        # tighten the budget and the refusal fires before the directory is touched, so the
        # retained file and the directory contents both stay exactly as they were.
        with TemporaryDirectory() as root:
            history = Path(root) / "history.json"
            digest = save_event_history(manager, history, now=2 * MAX_EVENTS + 3)
            before = history.read_bytes()
            self.assertEqual(len(before), len(raw))
            with patch("engineering.simulation.diagnostic_events.MAX_SNAPSHOT_BYTES", len(raw) - 1):
                with self.assertRaisesRegex(ValueError, "storage budget"):
                    save_event_history(manager, history, now=2 * MAX_EVENTS + 3)
            self.assertEqual(history.read_bytes(), before)
            self.assertEqual([item.name for item in Path(root).iterdir()], ["history.json"])
            self.assertEqual(digest, manager.snapshot(2 * MAX_EVENTS + 3)["sha256"])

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

if __name__ == "__main__":
    unittest.main()
