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

# Two further couplings the sleep needle cannot see, measured 2026-12-25 over tests/:
#
# * a deadline loop built straight off the monotonic clock. Converting a `sleep` to a
#   condition-poll loop keeps the real-clock dependency while dropping it out of the
#   registration above, so the population of files that READ the wall clock is held here.
#   Assembled the same way: "time." + "monotonic(" is never a literal in this file.
# * a kernel accounting read. The register's remaining half is /proc-style CPU and resource
#   accounting, which no fake clock can move and which therefore needs naming rather than
#   converting.
CLOCK_CALLS = ("time." + "monotonic(", "time." + "time()", "perf_counter(")
ACCOUNTING_CALLS = ("get" + "rusage", "/" + "proc" + "/")

REAL_CLOCK_READS = {
    "local_exchange/studio_recording_soak.py":
        "soak pacing contract: lateness and query duration are measured against real time",
    "local_exchange/test_studio_recording_gui.py":
        "bounded Tk event-pumping deadline; the pause is the wait for ui.busy to clear",
    "simulation/test_communication_mqtt.py":
        "bounded startup deadline for the external broker fixture process",
}

# Suites that read kernel accounting rather than a clock. Only the discovered one carries a
# marker requirement; the other is an on-target instrument script, never collected.
KERNEL_ACCOUNTING_READS = {
    "simulation/test_host_processor_observations.py":
        "kernel per-CPU stat ticks and process/thread CPU clocks are the subject of the record",
    "platform/rk3588_cpu_reference_candidate.py":
        "on-target reference-board instrument (not a discovered suite): peak resident size is "
        "read from the kernel for the candidate record",
}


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


    def measured_files(self, needles):
        """Files under tests/ containing any needle, this gate's own file excepted."""
        out = set()
        here = Path(__file__).resolve()
        for path in TESTS_ROOT.rglob("*.py"):
            if "__pycache__" in path.parts or path.resolve() == here:
                continue
            text = path.read_text(encoding="utf-8")
            if any(needle in text for needle in needles):
                out.add(path.relative_to(TESTS_ROOT).as_posix())
        return out

    def test_the_real_clock_read_registry_equals_the_measured_set(self):
        measured = self.measured_files(CLOCK_CALLS)
        self.assertEqual(sorted(measured - set(REAL_CLOCK_READS)), [],
                         "a new suite reads the monotonic/wall clock: drive it from a fake "
                         "clock or register the reason here")
        self.assertEqual(sorted(set(REAL_CLOCK_READS) - measured), [],
                         "stale real-clock registration: the read is gone, drop the entry")

    def test_the_kernel_accounting_registry_equals_the_measured_set(self):
        measured = self.measured_files(ACCOUNTING_CALLS)
        self.assertEqual(sorted(measured), sorted(KERNEL_ACCOUNTING_READS),
                         "the population of suites coupled to kernel accounting moved; either "
                         "the coupling is new (name it) or it was removed (drop it)")

    def test_the_real_clock_registries_are_covered_by_no_other_needle(self):
        # The three ledgers must not be treated as one: a file can appear in the sleep set and
        # in neither other set, and this asserts the measured overlap so nobody infers it.
        self.assertTrue(set(REAL_CLOCK_READS) <= set(TIMING_DEPENDENT),
                        "a real-clock reader with no registered sleep is an unexplained pair")

    def test_every_registered_discovered_suite_explains_its_coupling(self):
        for relative in sorted(set(TIMING_DEPENDENT) | set(REAL_CLOCK_READS)
                               | set(KERNEL_ACCOUNTING_READS)):
            if not Path(relative).name.startswith("test_"):
                continue  # an instrument script is explained by its registration, not a marker
            with self.subTest(suite=relative):
                self.assertIn(MARKER, (TESTS_ROOT / relative).read_text(encoding="utf-8"),
                              f"{relative} is registered but lost its {MARKER} explanation")


if __name__ == "__main__":
    unittest.main()
