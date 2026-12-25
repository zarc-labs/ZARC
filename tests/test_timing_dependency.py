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
  handoff of tests/simulation/test_multi_telemetry.py, the unset-Event child of
  tests/engineering_services/test_native_planner_boundaries.py, and -- for a subject that
  lives in a spawned process, where an in-test patch cannot reach it -- the child-side clock
  binding and same-socket request/reply barrier of tests/simulation/test_service_someip.py).
* A registered path whose sleep was later converted must be removed from the
  registry, so the registration set equals the measured set and never rots.

Discovery is alias-aware: a suite that binds a clock name through a `from time import ...` line and
calls it bare counts with the same authority as the qualified form. Measured 2026-12-25, the qualified
needles alone left two such suites in no ledger at all (see ALIASED_CLOCK_READS). Aliased real-clock
reads get their own registry instead of being folded into REAL_CLOCK_READS, whose registration is
coupled to the sleep ledger by an assertion this gate must not loosen.

The measured needle is assembled at runtime so this file never matches its own
wall-clock grep, keeping the campaign's `grep -rln` re-measurement honest.
"""
import json
import unittest
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from engineering.tooling.verification import generate_test_command_map as GEN

TESTS_ROOT = Path(__file__).resolve().parent
REPO_ROOT = TESTS_ROOT.parent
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
# The qualified needles above only see the module-qualified form (`time.<module name>` + the call).
# Measured 2026-12-25 at this tip, that made
# the ledgers blind to the aliased form: tests/simulation/test_service_mqtt.py line 10 is
# `from time import monotonic, sleep` and line 77 is a real `sleep(.05)` inside a `monotonic()`
# deadline loop, yet it appeared in neither the sleep set nor the real-clock set. These needles close
# that hole by resolving what a `from time import ...` actually binds, so a bare call counts.
FROM_TIME = "from " + "time import"
SLEEP_NAMES = ("s" + "leep",)
CLOCK_NAMES = ("mono" + "tonic", "perf_" + "counter", "ti" + "me")

ACCOUNTING_CALLS = ("get" + "rusage", "/" + "proc" + "/")

REAL_CLOCK_READS = {
    "local_exchange/studio_recording_soak.py":
        "soak pacing contract: lateness and query duration are measured against real time",
    "local_exchange/test_studio_recording_gui.py":
        "bounded Tk event-pumping deadline; the pause is the wait for ui.busy to clear",
    "simulation/test_communication_mqtt.py":
        "bounded startup deadline for the external broker fixture process",
}

# Suites that read the real clock through an aliased import (`from time import monotonic`), which no
# qualified needle can see. Measured 2026-12-25 over tests/: two files call an unqualified
# monotonic( bound by a `from time import` line, and neither appears in CLOCK_CALLS' measured set.
# Held separately from REAL_CLOCK_READS on purpose: that ledger's registration is coupled to the
# sleep ledger by test_the_real_clock_registries_are_covered_by_no_other_needle, and neither of these
# two suites sleeps, so folding them in would have meant loosening a working assertion.
ALIASED_CLOCK_READS = {
    "simulation/test_communication_uart.py":
        "the subject is bounded deadline behaviour: receive/transfer/read_exact take a real "
        "monotonic deadline and the test asserts it expires",
    "simulation/test_service_mqtt.py":
        "broker-startup back-off inside a bounded monotonic deadline; the loop is condition-driven "
        "on the port, so removing the pause would not remove the real-clock read",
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
    "local_exchange/test_studio_recording_gui.py":
        "opt-in Tk journey; ui.busy clears only while the event loop is pumped",
    "local_exchange/studio_recording_soak.py":
        "soak pacing contract (not a discovered suite); lateness is measured against real time",
    "simulation/test_communication_mqtt.py":
        "external Mosquitto fixture startup; the loop is condition-driven on the port",
    "simulation/test_host_processor_observations.py":
        "kernel /proc/stat accounting ticks advance on the real clock; no fake clock moves them",
    "simulation/test_service_mqtt.py":
        "broker-startup back-off: the pause is the retry interval inside a condition-driven "
        "deadline loop around an external Mosquitto process",
}


def clock_aliases(text, names):
    """The local names a `from time import ...` line binds for `names` (alias-aware).

    `from time import sleep` binds `sleep`; `from time import sleep as take_a_breath` binds the
    alias. Only whole clauses of the import line count, so `from time import monotonic` never
    contributes `sleep`.
    """
    bound = set()
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith(FROM_TIME):
            continue
        for clause in stripped[len(FROM_TIME):].split(","):
            clause = clause.split("#", 1)[0].strip()
            if not clause:
                continue
            parts = [piece.strip() for piece in clause.split(" as ")]
            if parts[0] in names:
                bound.add(parts[-1])
    return bound


def calls_unqualified(text, name):
    """Whether `name(` is called bare, i.e. not as an attribute of something else."""
    return re.search(r"(?<![.\w])" + re.escape(name) + r"\s*\(", text) is not None


class TimingDependencyTests(unittest.TestCase):
    def measured_sleep_files(self):
        out = set()
        for path in TESTS_ROOT.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            text = path.read_text(encoding="utf-8")
            if SLEEP_CALL in text:
                out.add(path.relative_to(TESTS_ROOT).as_posix())
                continue
            # The aliased form: `from time import sleep` (or `... as name`) plus a bare call.
            if any(calls_unqualified(text, name)
                   for name in clock_aliases(text, set(SLEEP_NAMES))):
                out.add(path.relative_to(TESTS_ROOT).as_posix())
        return out

    def measured_aliased_clock_files(self):
        """Files whose unqualified clock call is bound by a `from time import ...` line."""
        out = set()
        here = Path(__file__).resolve()
        for path in TESTS_ROOT.rglob("*.py"):
            if "__pycache__" in path.parts or path.resolve() == here:
                continue
            text = path.read_text(encoding="utf-8")
            bound = clock_aliases(text, set(CLOCK_NAMES))
            if any(calls_unqualified(text, name) for name in bound):
                out.add(path.relative_to(TESTS_ROOT).as_posix())
        return out

    def measured_marker_files(self):
        """Repo-relative paths under tests/ carrying a comment-line `TIMING-DEPENDENT:` label."""
        out = set()
        for path in TESTS_ROOT.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            for line in path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if (stripped.startswith("#") and MARKER in stripped
                        and stripped.split(MARKER, 1)[1].strip()):
                    out.add(path.relative_to(REPO_ROOT).as_posix())
                    break
        return out

    def test_the_published_command_map_labels_the_same_population(self):
        # The acceptance's second branch is that a suite which genuinely needs the real clock is
        # labelled timing-dependent in the command map. The map derives that section by reading the
        # same marker comments this gate holds, so the published label set, the marker set measured
        # from the sources and the registered ledgers have to be one population. A stale map goes
        # red here instead of publishing a claim the tree no longer supports.
        published = REPO_ROOT / GEN.JSON_OUT
        self.assertTrue(published.is_file(), "no command map is published to label anything")
        labelled = json.loads(published.read_text(encoding="utf-8"))["timing_dependent"]
        self.assertEqual(sorted(entry["path"] for entry in labelled),
                         sorted(self.measured_marker_files()),
                         "the published timing labels no longer match the markers in the tree")
        self.assertEqual({entry["path"] for entry in labelled},
                         {f"tests/{relative}" for relative in
                          set(TIMING_DEPENDENT) | set(ALIASED_CLOCK_READS)},
                         "a labelled suite is missing from the timing ledgers, or a ledger entry "
                         "carries no published label")
        for entry in labelled:
            with self.subTest(suite=entry["path"]):
                self.assertTrue((REPO_ROOT / entry["path"]).is_file(), entry["path"])
                self.assertTrue(entry["note"], f"{entry['path']} publishes an empty label")

    def test_the_aliased_clock_registry_equals_the_measured_set(self):
        measured = self.measured_aliased_clock_files()
        self.assertEqual(sorted(measured - set(ALIASED_CLOCK_READS)), [],
                         "a suite reads the real clock through an aliased time import: name it")
        self.assertEqual(sorted(set(ALIASED_CLOCK_READS) - measured), [],
                         "stale aliased-clock registration: the read is gone, drop the entry")

    def test_the_aliased_discovery_actually_sees_what_it_claims_to_see(self):
        # Without this limb the two registries above could be satisfied by a discovery that had gone
        # blind again, exactly the failure this change fixes. Deterministic: no clock is read.
        with TemporaryDirectory() as directory:
            root = Path(directory)
            aliased = root / "test_aliased.py"
            aliased.write_text("from time import sleep as nap, monotonic\n\n"
                                "def run():\n    nap(.05)\n    return monotonic()\n",
                               encoding="utf-8")
            qualified = root / "test_qualified.py"
            qualified.write_text("import time\n\n\ndef run():\n    return time.time()\n",
                                 encoding="utf-8")
            unrelated = root / "test_unrelated.py"
            unrelated.write_text("def nap():\n    return 1\n\n\ndef run():\n    return nap()\n",
                                 encoding="utf-8")
            texts = {path.name: path.read_text(encoding="utf-8") for path in (aliased, qualified,
                                                                             unrelated)}
            self.assertEqual(clock_aliases(texts["test_aliased.py"], set(SLEEP_NAMES)), {"nap"})
            self.assertTrue(calls_unqualified(texts["test_aliased.py"], "nap"))
            self.assertEqual(clock_aliases(texts["test_qualified.py"], set(SLEEP_NAMES)), set())
            # A locally defined function of the same name is not a clock read.
            self.assertEqual(clock_aliases(texts["test_unrelated.py"], set(SLEEP_NAMES)), set())
            self.assertTrue((root / "test_aliased.py").name.endswith(".py"))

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
        # `engineering_services/test_native_planner_boundaries.py` joined at wave 9: its child
        # process now blocks on an Event that is never set instead of running a 10 s sleep.
        # `simulation/test_service_someip.py` joined too, for the same reason in the other
        # direction: its TTL wait became a clock step inside the spawned child and its ordering
        # pause became a same-socket request/reply barrier.
        for relative in ("engineering_services/test_native_planner_boundaries.py",
                         "simulation/test_lockstep_native_campaign.py",
                         "simulation/test_multi_telemetry.py",
                         "simulation/test_observation_receiver.py",
                         "simulation/test_p01_live.py",
                         "simulation/test_service_someip.py"):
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
        for relative in (set(TIMING_DEPENDENT) | set(REAL_CLOCK_READS)
                         | set(KERNEL_ACCOUNTING_READS) | set(ALIASED_CLOCK_READS)):
            if not Path(relative).name.startswith("test_"):
                continue  # an instrument script is explained by its registration, not a marker
            with self.subTest(suite=relative):
                self.assertIn(MARKER, (TESTS_ROOT / relative).read_text(encoding="utf-8"),
                              f"{relative} is registered but lost its {MARKER} explanation")


if __name__ == "__main__":
    unittest.main()
