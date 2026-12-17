"""WP05 lifecycle admission tests for the coordinated WP04 native ECU sessions.

Native QEMU and Renode subprocess execution is mocked; only the admitted
lifecycle, refusal and failure-transition surface of coordinated_ecu is
exercised here.
"""
# SPDX-License-Identifier: MIT
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from engineering.simulation.coordinated_ecu import (
    CASE_FIELDS, LIVE_FIELDS, STIMULUS_CASES, LiveSession, RenodeCaseSession,
    validate_paths)
from engineering.simulation.native_ecu_live import MAX_SNAPSHOT


def raw(state, generation=0, runtime_memory=None, provider_status=None):
    if provider_status is None and state in ("RUNNING", "PAUSED"):
        provider_status = {"running": state == "RUNNING", "status": state}
    return {"state": state, "generation": generation,
            "runtime_memory": [] if runtime_memory is None else runtime_memory,
            "provider_status": provider_status}


class LiveSessionTests(unittest.TestCase):
    def configuration(self, root, **overrides):
        value = {"ecu": {"profile": "cortex-m3"}, "image": root / "image.elf",
                 "binary": root / "qemu-system-arm", "metadata": {"source_commit": "a" * 40},
                 "output": root / "out", "lifetime_seconds": 60}
        value.update(overrides)
        return value

    def session(self, root, ecu=None, **overrides):
        ecu = ecu if ecu is not None else Mock()
        ecu.assign.return_value = raw("LOADED")
        ecu.windows = {"ram": [0x20000000, 0x1000]}
        ecu.observe.return_value = raw("PAUSED")
        with patch("engineering.simulation.native_ecu_live.LiveECU", return_value=ecu):
            return LiveSession(self.configuration(root, **overrides)), ecu

    def test_field_set_is_exact(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            value = self.configuration(root)
            with self.assertRaises(ValueError):
                LiveSession(dict(value, extra=1))
            missing = {k: v for k, v in value.items() if k != "binary"}
            with self.assertRaises(ValueError):
                LiveSession(missing)
        self.assertEqual(LIVE_FIELDS,
                         {"ecu", "image", "binary", "metadata", "output", "lifetime_seconds"})

    def test_paths_must_be_fresh_and_independent(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            value = self.configuration(root)
            with self.assertRaisesRegex(ValueError, "invalid native ECU path: image"):
                validate_paths(dict(value, image=""), LIVE_FIELDS, ("image", "binary", "output"))
            (root / "out").mkdir()
            with self.assertRaisesRegex(ValueError, "fresh independent output required"):
                LiveSession(value)
            nested = self.configuration(root, image=root / "sub" / "image.elf",
                                        output=root / "sub")
            with self.assertRaisesRegex(ValueError, "fresh independent output required"):
                LiveSession(nested)
            same = self.configuration(root, image=root / "image.elf",
                                      binary=root / "other", output=root / "image.elf")
            with self.assertRaisesRegex(ValueError, "fresh independent output required"):
                validate_paths(same, LIVE_FIELDS, ("image", "binary", "output"))
            admitted = self.session(root, output=root / "fresh")
            self.assertEqual(admitted[0].output, (root / "fresh").resolve())

    def test_output_inside_input_is_refused(self):
        # MD-D2C-02 regression: path independence is mutual. An output tree
        # nested inside an input tree must be refused exactly like the
        # reverse layout, so a run can never consume its own evidence. The
        # input is expressed as a directory tree because that is the only
        # layout in which an output can sit inside its input.
        with TemporaryDirectory() as temp:
            root = Path(temp)
            inside = self.configuration(root, image=root / "in",
                                        output=root / "in" / "out")
            with self.assertRaisesRegex(ValueError, "fresh independent output required"):
                validate_paths(inside, LIVE_FIELDS, ("image", "binary", "output"))
            with self.assertRaisesRegex(ValueError, "fresh independent output required"):
                LiveSession(inside)
            # The reverse direction (input inside output) stays refused too.
            reversed_layout = self.configuration(root, image=root / "out" / "image.elf",
                                                 output=root / "out")
            with self.assertRaisesRegex(ValueError, "fresh independent output required"):
                validate_paths(reversed_layout, LIVE_FIELDS, ("image", "binary", "output"))

    def test_lifetime_is_bounded_and_exactly_an_integer(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for lifetime in (0, 121, "60", 60.0, True):
                with self.assertRaisesRegex(ValueError, "invalid live lifetime"):
                    LiveSession(self.configuration(root, lifetime_seconds=lifetime))
            for lifetime in (1, 120):
                session, _ = self.session(root, lifetime_seconds=lifetime)
                self.assertEqual(session.lifetime, lifetime)

    def test_state_gates_and_lifecycle(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            ecu = Mock()
            ecu.assign.return_value = raw("LOADED")
            ecu.open.return_value = raw("PAUSED")
            ecu.resume.return_value = raw("RUNNING")
            ecu.pause.return_value = raw("PAUSED")
            ecu.reset.return_value = raw("PAUSED", generation=1)
            ecu.close.return_value = raw("CLOSED")
            session, ecu = self.session(root, ecu)
            self.assertEqual(session.state, "CONFIGURED")
            observed = session.observe()
            self.assertEqual(observed["schema"], "zarc.provider-session/1")
            self.assertEqual(observed["provider_mode"], "qemu-live")
            self.assertEqual(observed["acceptance"], "NOT RUN")
            self.assertIsNone(observed["batch_report"])
            self.assertIsNone(observed["failure"])
            for operation in (session.pause, session.resume, session.reset, session.stop):
                with self.assertRaisesRegex(ValueError, "operation not admitted in CONFIGURED"):
                    operation()
            ecu.open.assert_not_called()
            started = session.start()
            ecu.open.assert_called_once_with((root / "out").resolve(), 60)
            self.assertEqual(started["state"], "PAUSED")
            with self.assertRaisesRegex(ValueError, "operation not admitted in PAUSED"):
                session.start()
            self.assertEqual(session.resume()["state"], "RUNNING")
            self.assertEqual(session.pause()["state"], "PAUSED")
            self.assertEqual(session.reset()["state"], "PAUSED")
            self.assertEqual(session.stop()["state"], "CLOSED")
            with self.assertRaisesRegex(ValueError, "operation not admitted in CLOSED"):
                session.start()

    def test_native_failure_is_terminal_and_recoverable_only_by_reconfiguration(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            ecu = Mock()
            ecu.assign.return_value = raw("LOADED")
            ecu.open.return_value = raw("PAUSED")
            ecu.resume.side_effect = ValueError("not confirmed")
            ecu.close.return_value = raw("CLOSED")
            session, ecu = self.session(root, ecu)
            with self.assertRaisesRegex(ValueError, "operation not admitted in CONFIGURED"):
                session.resume()
            session.start()
            with self.assertRaises(ValueError):
                session.resume()
            self.assertEqual(session.state, "FAILED")
            ecu.close.assert_called_once()
            observed = session.observe()
            self.assertEqual(observed["state"], "FAILED")
            self.assertEqual(observed["failure"],
                             {"operation": "resume", "type": "ValueError",
                              "cleanup_error": None, "recovery": "FRESH_CONFIGURATION"})
            self.assertEqual(observed["provider_observation"]["state"], "FAILED")
            self.assertIsNone(observed["provider_observation"]["provider_status"])
            with self.assertRaisesRegex(ValueError, "operation not admitted in FAILED"):
                session.pause()

    def test_cleanup_error_is_recorded_not_swallowed(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            ecu = Mock()
            ecu.assign.return_value = raw("LOADED")
            ecu.open.return_value = raw("PAUSED")
            ecu.resume.side_effect = ValueError("not confirmed")
            ecu.close.side_effect = OSError("cleanup failed")
            session, _ = self.session(root, ecu)
            session.start()
            with self.assertRaises(ValueError):
                session.resume()
            self.assertEqual(session.observe()["failure"]["cleanup_error"], "OSError")
            self.assertEqual(session.state, "FAILED")

    def test_native_reported_failure_state_is_admitted_as_failure(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            ecu = Mock()
            ecu.assign.return_value = raw("LOADED")
            ecu.open.return_value = raw("FAILED")
            session, _ = self.session(root, ecu)
            observed = session.start()
            self.assertEqual(observed["state"], "FAILED")
            self.assertEqual(observed["failure"],
                             {"operation": "start", "type": "NATIVE_FAILURE",
                              "recovery": "FRESH_CONFIGURATION"})

    def test_refresh_only_tracks_confirmed_run_state(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            ecu = Mock()
            ecu.assign.return_value = raw("LOADED")
            session, _ = self.session(root, ecu)
            ecu.observe.reset_mock()
            self.assertEqual(session.refresh()["state"], "CONFIGURED")
            ecu.observe.assert_not_called()
            ecu.open.return_value = raw("PAUSED")
            ecu.resume.return_value = raw("RUNNING")
            ecu.close.return_value = raw("CLOSED")
            session.start()
            session.resume()
            ecu.observe.return_value = raw("RUNNING")
            self.assertEqual(session.refresh()["state"], "RUNNING")
            self.assertEqual(session.raw["provider_status"]["running"], True)
            ecu.observe.return_value = raw("RUNNING", provider_status={"running": False})
            refreshed = session.refresh()
            self.assertEqual(refreshed["state"], "FAILED")
            self.assertEqual(refreshed["failure"]["operation"], "progress")
            self.assertEqual(refreshed["failure"]["type"], "ValueError")
            self.assertEqual(session.refresh()["state"], "FAILED")
            ecu.observe.reset_mock()
            # A fresh running session with no live status object fails as "live status missing".
            other = Mock()
            other.assign.return_value = raw("LOADED")
            other.open.return_value = raw("PAUSED")
            other.resume.return_value = raw("RUNNING")
            other.close.return_value = raw("CLOSED")
            other.observe.return_value = dict(raw("RUNNING"), provider_status=None)
            with patch("engineering.simulation.native_ecu_live.LiveECU", return_value=other):
                second = LiveSession(self.configuration(root, output=root / "second"))
            second.start()
            second.resume()
            missing = second.refresh()
            self.assertEqual(missing["state"], "FAILED")
            self.assertEqual(missing["failure"]["type"], "ValueError")
            other.close.assert_called_once()

    def test_ram_sample_window_and_inventory(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            ecu = Mock()
            ecu.assign.return_value = raw("LOADED")
            ecu.open.return_value = raw("PAUSED")
            ecu.windows = {"ram": [0x20000000, 0x1000]}
            session, _ = self.session(root, ecu)
            with self.assertRaisesRegex(ValueError, "RAM sample requires paused native ECU"):
                session.sample_ram(0x20000000, 16)
            ecu.open.return_value = raw("PAUSED")
            ecu.resume.return_value = raw("RUNNING")
            ecu.pause.return_value = raw("PAUSED")
            session.start()
            session.resume()
            with self.assertRaisesRegex(ValueError, "RAM sample requires paused native ECU"):
                session.sample_ram(0x20000000, 16)
            session.pause()
            base, length = ecu.windows["ram"]
            for address, size in ((base - 1, 16), (base + length - 8, 16),
                                  (base, 0), (base, MAX_SNAPSHOT + 1),
                                  (base + 0.5, 16), (base, "16")):
                with self.assertRaisesRegex(ValueError, "RAM sample outside admitted window"):
                    session.sample_ram(address, size)
            ecu.sample_ram.return_value = {"origin": "QEMU_PHYSICAL_RAM"}
            ecu.observe.return_value = raw("PAUSED")
            self.assertEqual(session.sample_ram(base, 16)["state"], "PAUSED")
            ecu.sample_ram.assert_called_once_with(base, 16)
            ecu.observe.return_value = raw("PAUSED", runtime_memory=[{"i": i} for i in range(64)])
            session.refresh()
            with self.assertRaisesRegex(ValueError, "RAM sample inventory exceeded"):
                session.sample_ram(base, 16)


class RenodeCaseSessionTests(unittest.TestCase):
    def configuration(self, root, **overrides):
        value = {"ecu": {"case": "gpio"}, "image": root / "image.elf",
                 "source_root": root / "source", "runner": root / "runner",
                 "metadata": {}, "output": root / "out"}
        value.update(overrides)
        return value

    def session(self, root, ecu=None, **overrides):
        ecu = ecu if ecu is not None else Mock()
        ecu.assign.return_value = {"state": "LOADED"}
        ecu.observe.return_value = {"state": "FAILED"}
        with patch("engineering.simulation.native_ecu_renode.RenodeECU", return_value=ecu):
            return RenodeCaseSession(self.configuration(root, **overrides)), ecu

    def test_stimulus_cases_are_pinned(self):
        self.assertEqual(STIMULUS_CASES, {"gpio", "adc-voltage"})
        self.assertEqual(CASE_FIELDS,
                         {"ecu", "image", "source_root", "runner", "metadata", "output"})

    def test_field_set_and_source_separation(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaisesRegex(ValueError, "invalid native ECU session fields"):
                RenodeCaseSession(self.configuration(root, extra=1))
            inside = self.configuration(root, output=root / "source" / "out")
            with self.assertRaisesRegex(ValueError, "case output must be outside source"):
                RenodeCaseSession(inside)

    def test_admitted_case_run_and_oracle(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            report = {"native_result": "PASS", "acceptance": "NOT RUN",
                      "mapped_ports": {"button": {"samples": [0, 1, 0]}}}
            ecu = Mock()
            ecu.run.return_value = {"state": "COMPLETED", "report": report}
            session, ecu = self.session(root, ecu)
            self.assertEqual(session.case, "gpio")
            self.assertIn(session.case, STIMULUS_CASES)
            observed = session.observe()
            self.assertEqual(observed["schema"], "zarc.provider-session/1")
            self.assertEqual(observed["provider_mode"], "renode-case-native")
            self.assertIsNone(observed["batch_report"])
            self.assertEqual(observed["acceptance"], "NOT RUN")
            completed = session.run_batch()
            ecu.run.assert_called_once_with((root / "out").resolve())
            self.assertEqual(completed["state"], "COMPLETED")
            self.assertEqual(completed["batch_report"], report)
            with self.assertRaisesRegex(ValueError, "fresh native case required"):
                session.run_batch()

    def test_oracle_failure_is_terminal(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for result in ({"state": "COMPLETED", "report": {"native_result": "FAIL",
                                                              "acceptance": "NOT RUN"}},
                           {"state": "FAILED", "report": {"native_result": "PASS",
                                                          "acceptance": "NOT RUN"}},
                           {"state": "COMPLETED", "report": None}):
                ecu = Mock()
                ecu.run.return_value = result
                session, _ = self.session(root, ecu)
                with self.assertRaises(ValueError):
                    session.run_batch()
                self.assertEqual(session.state, "FAILED")
                self.assertIsNone(session.report)
                with self.assertRaisesRegex(ValueError, "fresh native case required"):
                    session.run_batch()

    def test_error_path_terminates_state_when_observer_raises(self):
        # MD-D2C-03 regression: a raising observer on the failure path must
        # not strand the batch at RUNNING; the original batch failure still
        # propagates and the state machine always reaches FAILED.
        with TemporaryDirectory() as temp:
            root = Path(temp)
            ecu = Mock()
            ecu.run.return_value = {"state": "COMPLETED", "report": None}
            ecu.observe.side_effect = RuntimeError("observer down")
            session, _ = self.session(root, ecu)
            with self.assertRaisesRegex(ValueError, "native case did not pass"):
                session.run_batch()
            self.assertEqual(session.state, "FAILED")
            self.assertIsNone(session.report)
            self.assertEqual(session.raw["state"], "FAILED")
            self.assertEqual(session.raw["observation_error"], "RuntimeError")
            with self.assertRaisesRegex(ValueError, "fresh native case required"):
                session.run_batch()


if __name__ == "__main__":
    unittest.main()