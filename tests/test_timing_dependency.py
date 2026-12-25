# SPDX-License-Identifier: Apache-2.0
"""Keep every remaining wall-clock wait in the suite an explained one [Z4::Z4-024].

The command map cannot carry a per-suite timing attribute until its generator
under `src/engineering/` grows one, so the label lives in the suite itself and this
gate holds the two directions of the contract:

* A new literal real-clock sleep call in `tests/` must be registered below and carry
  the `TIMING-DEPENDENT:` marker at its use site -- sleep-driven waits that can be
  made deterministic must instead become event- or fake-clock driven (the patched
  monotonic-clock pattern of tests/simulation/test_host_processor_observations.py,
  the publication Event of tests/simulation/test_p01_live.py, the first-poll
  handoff of tests/simulation/test_multi_telemetry.py).
* A registered path whose sleep was later converted must be removed from the
  registry, so the registration set equals the measured set and never rots.

The measured needle is assembled at runtime so this file never matches its own
wall-clock grep, keeping the campaign's `grep -rln` re-measurement honest.
"""
import unittest
from pathlib import Path

TESTS_ROOT = Path(__file__).resolve().parent
MARKER = "TIMING-DEPENDENT:"
# Assembled at runtime on purpose: constant folding would plant the full needle in
# this file's __pycache__ and inflate the campaign's raw `grep -rln` re-measurement.
SLEEP_CALL = "time." + chr(ord("s")) + "leep("

# Relative to tests/. Each reason names what the wall clock is the subject OF.
TIMING_DEPENDENT = {
    "engineering_services/test_native_planner_boundaries.py":
        "the child-process timeout report is the subject; the sleep is the deadline fixture",
    "local_exchange/test_studio_recording_gui.py":
        "opt-in Tk journey; ui.busy clears only while the event loop is pumped",
    "local_exchange/studio_recording_soak.py":
        "soak pacing contract (not a discovered suite); lateness is measured against real time",
    "simulation/test_communication_mqtt.py":
        "external Mosquitto fixture startup; the loop is condition-driven on the port",
    "simulation/test_host_processor_observations.py":
        "kernel /proc/stat accounting ticks advance on the real clock; no fake clock moves them",
    "simulation/test_service_someip.py":
        "SOME/IP TTL expiry and cross-socket ordering inside a spawned endpoint process",
}


class TimingDependencyTests(unittest.TestCase):
    def measured_sleep_files(self):
        out = set()
        for path in TESTS_ROOT.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            if SLEEP_CALL in path.read_text(encoding="utf-8"):
                out.add(path.relative_to(TESTS_ROOT).as_posix())
        return out

    def test_registration_equals_the_measured_set(self):
        measured = self.measured_sleep_files()
        self.assertEqual(sorted(measured - set(TIMING_DEPENDENT)), [],
                         "new literal wall-clock sleeps need conversion or a TIMING-DEPENDENT "
                         "marker plus a reason registered in this file")
        self.assertEqual(sorted(set(TIMING_DEPENDENT) - measured), [],
                         "stale timing registration: the sleep is gone, drop the entry")

    def test_every_registered_file_carries_the_marker_on_a_comment_line(self):
        for relative in sorted(TIMING_DEPENDENT):
            path = TESTS_ROOT / relative
            with self.subTest(suite=relative):
                self.assertTrue(path.is_file(), f"registered suite vanished: {relative}")
                lines = path.read_text(encoding="utf-8").splitlines()
                hits = [line for line in lines if MARKER in line]
                self.assertTrue(hits, f"{relative} lost its {MARKER} explanation")
                for line in hits:
                    stripped = line.strip()
                    self.assertTrue(stripped.startswith("#"),
                                    f"{MARKER} must annotate a comment, not code: {stripped[:72]}")
                    self.assertTrue(stripped.split(MARKER, 1)[1].strip(),
                                    f"{relative} has an empty {MARKER} reason")

    def test_converted_waits_stay_converted(self):
        # Suites converted off wall-clock waits at Z4::Z4-024 must not regress to a
        # literal sleep; this is the ratchet half of the registration equality above.
        for relative in ("simulation/test_lockstep_native_campaign.py",
                         "simulation/test_multi_telemetry.py",
                         "simulation/test_observation_receiver.py",
                         "simulation/test_p01_live.py"):
            with self.subTest(suite=relative):
                self.assertNotIn(SLEEP_CALL, (TESTS_ROOT / relative).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
