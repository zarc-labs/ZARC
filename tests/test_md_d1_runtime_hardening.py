# SPDX-License-Identifier: Apache-2.0
"""Regressions for the Phase D1 runtime proposals the owner authorized (MD-D1-02..09).

The master-directive Phase E adjudication (`phase-e-remaining-candidates-adjudication.md`)
recorded the Phase D1 runtime findings as owner proposals rather than corrections,
because each one chose between defensible behaviours. The owner authorized
implementation of that proposal set on 2026-12-17, excluding anything that needs
physical hardware. Each test below pins the disposition that was chosen.

Two vehicles are used deliberately:

* the portable core module regression tests under ``src/runtime/core/tests`` are
  compiled and executed here with the host C compiler, so a native contract
  regression is visible in the Python gate and not only under ctest. These are
  skipped when no host C compiler exists, mirroring
  ``tests/test_b02_native_contract_gate.py``.
* pure-Python structural assertions carry the cases where no fixture can reach
  the defective path (a counter that only saturates after 2**64 operations, a
  throw from a platform clock). Those assert on the shipped source contract, so
  the guard cannot be dropped silently.

No claim is made about physical timing, target execution or product acceptance.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
CORE = REPO_ROOT / "src" / "runtime" / "core"
INCLUDE_DIR = CORE / "include"
MODULE_TESTS = CORE / "tests"
MODULE_SOURCES = CORE / "src"

# The same strict flags the host CMake project uses for these targets
# (src/runtime/core/tests/CMakeLists.txt).
STRICT_FLAGS = ("-std=c11", "-Wall", "-Wextra", "-Wpedantic", "-Werror", "-UNDEBUG")
STRICT_CXX_FLAGS = ("-std=c++17", "-Wall", "-Wextra", "-Wpedantic", "-Werror", "-UNDEBUG")


def host_cc():
    for name in (shutil.which("cc"), shutil.which("gcc"), shutil.which("clang")):
        if name:
            return name
    return None


def host_cxx():
    for name in (shutil.which("c++"), shutil.which("g++"), shutil.which("clang++")):
        if name:
            return name
    return None


CC = host_cc()
CXX = host_cxx()


def _execute(binary, directory, argv=()):
    for candidate in (binary, binary.with_suffix(".exe")):
        if candidate.exists():
            break
    else:
        listing = sorted(p.name for p in directory.iterdir())
        raise AssertionError(f"linker produced no executable; directory holds {listing}")
    return subprocess.run([str(candidate), *argv], capture_output=True, text=True,
                          timeout=120)


def build_and_run(test_units, library_units, name, cxx=False, argv=()):
    """Compile the given units into one host executable and run it.

    Returns (returncode, stdout + stderr). A compilation failure is reported as a
    failed run with the compiler diagnostics, never as a skip.
    """
    compiler = (CXX if cxx else CC) or (host_cxx() if cxx else host_cc())
    flags = STRICT_CXX_FLAGS if cxx else STRICT_FLAGS
    with tempfile.TemporaryDirectory(prefix="md-d1-") as raw:
        directory = Path(raw)
        command = [compiler, *flags, "-I", str(INCLUDE_DIR), "-I", str(MODULE_TESTS)]
        command += [str(path) for path in test_units]
        command += [str(path) for path in library_units]
        command += ["-o", str(directory / name)]
        linked = subprocess.run(command, capture_output=True, text=True, timeout=300)
        if linked.returncode != 0:
            return linked.returncode, linked.stdout + linked.stderr
        ran = _execute(directory / name, directory, argv)
        return ran.returncode, ran.stdout + ran.stderr


def build_mixed_and_run(c_units, cxx_units, name, argv=()):
    """Compile C units and C++ units separately, link with the C++ driver.

    This is the shape src/runtime/core/tests/CMakeLists.txt uses for the
    host_execution_c target (test_execution_c.c plus src/execution_c.cpp), and it
    is the only way to exercise the zarc_exec C ABI on a host toolchain.
    Returns (returncode, combined output); a compile or link failure surfaces as
    a non-zero result with the toolchain diagnostics, never as a skip.
    """
    if not CC or not CXX:
        return None, "no host C and C++ compiler pair available"
    with tempfile.TemporaryDirectory(prefix="md-d1-mixed-") as raw:
        directory = Path(raw)
        includes = ["-I", str(INCLUDE_DIR), "-I", str(MODULE_TESTS)]
        objects = []
        for unit in c_units:
            object_path = directory / (unit.stem + ".c.o")
            linked = subprocess.run(
                [CC, *STRICT_FLAGS, *includes, "-c", str(unit), "-o", str(object_path)],
                capture_output=True, text=True, timeout=300)
            if linked.returncode != 0:
                return linked.returncode, linked.stdout + linked.stderr
            objects.append(object_path)
        for unit in cxx_units:
            object_path = directory / (unit.stem + ".cxx.o")
            linked = subprocess.run(
                [CXX, *STRICT_CXX_FLAGS, *includes, "-c", str(unit), "-o", str(object_path)],
                capture_output=True, text=True, timeout=300)
            if linked.returncode != 0:
                return linked.returncode, linked.stdout + linked.stderr
            objects.append(object_path)
        binary = directory / name
        linked = subprocess.run(
            [CXX, "-o", str(binary), *[str(o) for o in objects], "-lpthread"],
            capture_output=True, text=True, timeout=300)
        if linked.returncode != 0:
            return linked.returncode, linked.stdout + linked.stderr
        ran = _execute(binary, directory, argv)
        return ran.returncode, ran.stdout + ran.stderr


def module_test(module):
    """The registered portable-module regression pair for one core module."""
    test = MODULE_TESTS / f"test_{module}.c"
    source = MODULE_SOURCES / f"{module}.c"
    if not test.is_file() or not source.is_file():
        raise unittest.SkipTest(f"{module} regression pair is not present")
    return [test], [source]


class RoutingMapConversionTests(unittest.TestCase):
    """MD-D1-02: SCALE_OFFSET clamps and a stale drop publishes a defined output."""

    @unittest.skipUnless(CC, "no host C compiler available")
    def test_routing_map_module_regression_passes(self):
        code, output = build_and_run(*module_test("routing_map"), name="test_routing_map")
        self.assertEqual(code, 0, output)
        self.assertIn("ZARC-ROUTING-MAP PASS", output)

    def test_scale_saturation_vectors(self):
        test = (MODULE_TESTS / "test_routing_map.c").read_text(encoding="utf-8")
        for needle in (
            "CHECK(out == INT32_MAX);",
            "CHECK(out == INT32_MIN);",
            "CHECK(map.conversions_clamped == 2u);",
        ):
            self.assertIn(needle, test, f"missing clamp vector {needle!r}")

    def test_conversion_source_saturates_instead_of_truncating(self):
        source = (MODULE_SOURCES / "routing_map.c").read_text(encoding="utf-8")
        self.assertIn("INT32_MAX", source)
        self.assertIn("INT32_MIN", source)
        # The truncating form the finding reported must not come back.
        self.assertNotIn("(int32_t)(scaled + (int64_t)route->offset)", source)

    def test_stale_drop_writes_a_defined_output(self):
        source = (MODULE_SOURCES / "routing_map.c").read_text(encoding="utf-8")
        header = (INCLUDE_DIR / "zarc" / "routing_map.h").read_text(encoding="utf-8")
        self.assertIn("conversions_clamped", header)
        drop_block = source.split("if (now_ms - observed_ms > route->freshness_ms)")[1]
        drop_block = drop_block.split("bool clamped")[0]
        self.assertEqual(drop_block.count("*out = 0;"), 3,
                         "every stale-drop path must define the output")
        self.assertIn("ZARC_ROUTE_LAST_KNOWN", drop_block)


class ServiceGraphCycleTests(unittest.TestCase):
    """MD-D1-03: an add-time dependency cycle is a conflict, not silent not-ready."""

    @unittest.skipUnless(CC, "no host C compiler available")
    def test_service_descriptor_module_regression_passes(self):
        code, output = build_and_run(*module_test("service_descriptor"),
                                     name="test_service_descriptor")
        self.assertEqual(code, 0, output)
        self.assertIn("ZARC-SERVICE-DESCRIPTOR PASS", output)

    def test_cycle_vectors_are_pinned_in_the_module_test(self):
        test = (MODULE_TESTS / "test_service_descriptor.c").read_text(encoding="utf-8")
        for needle in (
            "static void test_cycle_rejection(void)",
            "CHECK(zarc_registry_add(&registry, &service) == ZARC_CONFLICT);",
            "CHECK(registry.cycles == 1u);",
        ):
            self.assertIn(needle, test, f"missing cycle vector {needle!r}")

    def test_self_dependency_stays_invalid(self):
        """The pre-existing self-loop disposition must not migrate to CONFLICT."""
        test = (MODULE_TESTS / "test_service_descriptor.c").read_text(encoding="utf-8")
        self.assertIn(
            "CHECK(zarc_registry_add(&registry, &service) == ZARC_INVALID);",
            test)

    def test_depth_guard_is_retained_for_cycles_built_outside_the_api(self):
        """The fail-safe depth guard stays; add-time rejection is additive."""
        source = (MODULE_SOURCES / "service_descriptor.c").read_text(encoding="utf-8")
        self.assertIn("if (depth > ZARC_DESCRIPTOR_MAX) return false;", source)
        self.assertIn("closes_cycle(registry, service)", source)
        self.assertIn("registry->cycles++;", source)


# Header-only portable fixture: compiled by this harness rather than by the host
# CMake project, following the inline-driver precedent of
# tests/test_b02_native_contract_gate.py. campaign_capture.h exposes no clearing
# API for its fault latch ("All counters and the fault latch survive draining"),
# so the ordinal-attribution case re-arms the latch by field assignment; that is
# the only way to observe which release a completed sample is credited to.
CAMPAIGN_DRIVER = r"""
/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/campaign_capture.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static void drain_numbering(void)
{
    struct zarc_campaign_capture c = {0};
    struct zarc_campaign_sample row = {0};
    for (unsigned n = 0; n < ZARC_CAMPAIGN_CAPACITY; ++n) {
        zarc_campaign_release(&c, 2u * n);
        zarc_campaign_complete(&c, 2u * n + 1u, true);
    }
    for (unsigned n = 0; n < ZARC_CAMPAIGN_CAPACITY; ++n) {
        CHECK(zarc_campaign_read(&c, &row));
        CHECK(row.sequence == n);
    }
    CHECK(!zarc_campaign_read(&c, &row));
    CHECK(c.released == ZARC_CAMPAIGN_CAPACITY);
}

static void refused_release_keeps_accepted_ordinal(void)
{
    struct zarc_campaign_capture d = {0};
    struct zarc_campaign_sample row = {0};
    zarc_campaign_release(&d, 10u);       /* accepted, ordinal 0 */
    zarc_campaign_release(&d, 20u);       /* overlapping, refused after counting */
    CHECK(d.released == 2u);
    CHECK(d.fault == true);
    CHECK(d.active == true);
    CHECK(d.release_tick == 10u);
    d.fault = false;                      /* caller re-arms without resetting */
    zarc_campaign_complete(&d, 21u, true);
    CHECK(zarc_campaign_read(&d, &row));
    CHECK(row.sequence == 0u);            /* not the refused release's ordinal */
    CHECK(row.release_tick == 10u);
    CHECK(row.completion_tick == 21u);
}

static void clock_refusal_ordinal_after_reaccept(void)
{
    struct zarc_campaign_capture e = {0};
    struct zarc_campaign_sample row = {0};
    zarc_campaign_release(&e, 10u);
    zarc_campaign_complete(&e, 11u, true);
    CHECK(zarc_campaign_read(&e, &row));
    CHECK(row.sequence == 0u);
    zarc_campaign_release(&e, 9u);        /* clock regression, refused */
    CHECK(e.released == 2u && e.lost == 1u && e.fault == true);
    e.fault = false;
    zarc_campaign_release(&e, 12u);       /* accepted, ordinal 2 */
    zarc_campaign_complete(&e, 13u, true);
    CHECK(zarc_campaign_read(&e, &row));
    CHECK(row.sequence == 2u);
    CHECK(row.release_tick == 12u);
}

int main(void)
{
    drain_numbering();
    refused_release_keeps_accepted_ordinal();
    clock_refusal_ordinal_after_reaccept();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-CAMPAIGN-ORDINAL PASS\n");
    return 0;
}
"""


class CampaignOrdinalTests(unittest.TestCase):
    """MD-D1-04: a completed sample is credited to the accepted release."""

    @unittest.skipUnless(CC, "no host C compiler available")
    def test_campaign_capture_header_driver_passes(self):
        from pathlib import Path
        import tempfile as temporary

        with temporary.TemporaryDirectory(prefix="md-d1-04-") as raw:
            directory = Path(raw)
            driver = directory / "campaign_driver.c"
            driver.write_text(CAMPAIGN_DRIVER, encoding="utf-8")
            command = [CC, *STRICT_FLAGS, "-I", str(INCLUDE_DIR), str(driver),
                       "-o", str(directory / "campaign_driver")]
            linked = subprocess.run(command, capture_output=True, text=True, timeout=300)
            self.assertEqual(linked.returncode, 0, linked.stdout + linked.stderr)
            ran = _execute(directory / "campaign_driver", directory)
            self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
            self.assertIn("ZARC-CAMPAIGN-ORDINAL PASS", ran.stdout)

    def test_header_does_not_derive_identity_from_the_release_counter(self):
        header = (INCLUDE_DIR / "zarc" / "campaign_capture.h").read_text(encoding="utf-8")
        self.assertNotIn("c->released-1,", header.replace(" ", ""))
        self.assertIn("release_sequence", header)
        self.assertIn("c->samples[index]=(struct zarc_campaign_sample){\n"
                      "        c->release_sequence,c->release_tick,tick,ok};", header)


class SchedulingEvidenceCounterTests(unittest.TestCase):
    """Phase D1 scheduling.h observation: evidence counters saturate, never wrap."""

    @unittest.skipUnless(CC, "no host C compiler available")
    def test_portable_core_scheduling_case_passes(self):
        code, output = build_and_run(
            [MODULE_TESTS / "test_core.c"], [MODULE_SOURCES / "core.c"],
            name="test_core_scheduling")
        self.assertEqual(code, 0, output)
        self.assertIn("ZARC-CORE PASS", output)

    @unittest.skipUnless(CC, "no host C compiler available")
    def test_scheduling_case_runs_selected(self):
        code, output = build_and_run(
            [MODULE_TESTS / "test_core.c"], [MODULE_SOURCES / "core.c"],
            name="test_core_one", argv=["independent_supervision_test"])
        self.assertEqual(code, 0, output)

    def test_saturation_vectors_are_pinned(self):
        test = (MODULE_TESTS / "test_periodic_supervision.h").read_text(encoding="utf-8")
        self.assertIn("saturated.deadline_misses=UINT32_MAX;", test)
        self.assertIn("saturated.samples==a.samples+1u", test)
        header = (INCLUDE_DIR / "zarc" / "scheduling.h").read_text(encoding="utf-8")
        self.assertIn("if (missed && e->deadline_misses!=UINT32_MAX)", header)
        self.assertIn("if (overrun && e->execution_overruns!=UINT32_MAX)", header)
        self.assertNotIn("if (missed) ++e->deadline_misses;", header)


class ExecQueueEvidenceTests(unittest.TestCase):
    """MD-D1-05: the queue-evidence saturation disclosure crosses the C ABI."""

    @unittest.skipUnless(CC and CXX, "no host C and C++ compiler pair available")
    def test_execution_c_abi_regression_passes(self):
        code, output = build_mixed_and_run(
            [MODULE_TESTS / "test_execution_c.c"],
            [MODULE_SOURCES / "execution_c.cpp"], name="test_execution_c")
        self.assertEqual(code, 0, output)

    def test_disclosure_field_is_exposed_and_populated(self):
        header = (INCLUDE_DIR / "zarc" / "execution_c.h").read_text(encoding="utf-8")
        bridge = (MODULE_SOURCES / "execution_c.cpp").read_text(encoding="utf-8")
        struct = header.split("struct zarc_exec_queue_evidence {", 1)[1].split("};", 1)[0]
        self.assertIn("int counter_precision_lost;", struct)
        # Appended last so no existing field offset moves (additive ABI).
        self.assertGreater(struct.index("int counter_precision_lost;"),
                           struct.index("size_t queued, high_water;"))
        self.assertNotIn("counter_precision_lost", struct.split("int counter_precision_lost;")[0])
        self.assertIn("q.queued,q.high_water,q.counter_precision_lost?1:0", bridge)

    def test_module_test_pins_the_disclosure_contract(self):
        test = (MODULE_TESTS / "test_execution_c.c").read_text(encoding="utf-8")
        for needle in (
            "ZARC_TEST_CHECK(zarc_exec_queue_evidence_read(e,1,&q)==ZARC_EXEC_OK"
            " && !q.counter_precision_lost);",
            "q.counter_precision_lost=1;",
            "zarc_exec_queue_evidence_read(e,99,&q)==ZARC_EXEC_UNAVAILABLE"
            " && q.counter_precision_lost==1",
            "offsetof(struct zarc_exec_queue_evidence,counter_precision_lost)",
        ):
            self.assertIn(needle, test, f"missing disclosure vector {needle!r}")

    def test_cpp_side_disclosure_is_unchanged(self):
        """The C++ QueueEvidence bit is the source of truth; the C field mirrors it."""
        source = (INCLUDE_DIR / "zarc" / "execution.hpp").read_text(encoding="utf-8")
        self.assertIn("bool counter_precision_lost{}; // conservative lifetime or"
                      " aggregate overflow", source)


class UpdateHealthPendingTests(unittest.TestCase):
    """MD-D1-06: HEALTH_PENDING is an accepted input state, never a produced one.

    The adjudicated choice for a dead state is either honest removal or wiring it
    with a test. Removal was rejected because this enum is the published unit
    state vocabulary: dropping the middle enumerator renumbers ACCEPTED, FAILED and
    RECOVERED for no behavioural gain, and producing it would duplicate ACTIVATED.
    The retained disposition is pinned instead - the module never assigns it, the
    two resolution paths accept it, and the ordinals do not move.
    """

    UPDATE_DRIVER = r"""
/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/update_admission.h"

#include <stdio.h>

_Static_assert(ZARC_UPDATE_EMPTY == 0, "unit state ordinals are published");
_Static_assert(ZARC_UPDATE_INSTALLED == 1, "unit state ordinals are published");
_Static_assert(ZARC_UPDATE_ACTIVATED == 2, "unit state ordinals are published");
_Static_assert(ZARC_UPDATE_HEALTH_PENDING == 3, "unit state ordinals are published");
_Static_assert(ZARC_UPDATE_ACCEPTED == 4, "unit state ordinals are published");
_Static_assert(ZARC_UPDATE_FAILED == 5, "unit state ordinals are published");
_Static_assert(ZARC_UPDATE_RECOVERED == 6, "unit state ordinals are published");

int main(void)
{
    printf("ZARC-UPDATE-STATE-ORDINAL PASS\n");
    return 0;
}
"""

    @unittest.skipUnless(CC, "no host C compiler available")
    def test_update_admission_module_regression_passes(self):
        code, output = build_and_run(*module_test("update_admission"),
                                     name="test_update_admission")
        self.assertEqual(code, 0, output)
        self.assertIn("ZARC-UPDATE-ADMISSION PASS", output)

    @unittest.skipUnless(CC, "no host C compiler available")
    def test_published_state_ordinals_are_unchanged(self):
        from pathlib import Path
        import tempfile as temporary

        with temporary.TemporaryDirectory(prefix="md-d1-06-") as raw:
            directory = Path(raw)
            driver = directory / "update_state_driver.c"
            driver.write_text(self.UPDATE_DRIVER, encoding="utf-8")
            command = [CC, *STRICT_FLAGS, "-I", str(INCLUDE_DIR), str(driver),
                       "-o", str(directory / "update_state_driver")]
            linked = subprocess.run(command, capture_output=True, text=True, timeout=300)
            self.assertEqual(linked.returncode, 0, linked.stdout + linked.stderr)
            ran = _execute(directory / "update_state_driver", directory)
            self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
            self.assertIn("ZARC-UPDATE-STATE-ORDINAL PASS", ran.stdout)

    def test_no_transition_produces_the_pending_state(self):
        source = (MODULE_SOURCES / "update_admission.c").read_text(encoding="utf-8")
        for needle in ("unit->state = ZARC_UPDATE_INSTALLED;",
                       "unit->state = ZARC_UPDATE_ACTIVATED;",
                       "unit->state = ZARC_UPDATE_ACCEPTED;",
                       "unit->state = ZARC_UPDATE_FAILED;",
                       "unit->state = ZARC_UPDATE_RECOVERED;"):
            self.assertIn(needle, source, f"missing produced state {needle!r}")
        # The dead-state form the finding reported must not come back silently.
        self.assertNotIn("state = ZARC_UPDATE_HEALTH_PENDING", source)

    def test_both_resolution_paths_accept_the_state(self):
        source = (MODULE_SOURCES / "update_admission.c").read_text(encoding="utf-8")
        self.assertEqual(
            source.count("unit->state != ZARC_UPDATE_ACTIVATED && "
                         "unit->state != ZARC_UPDATE_HEALTH_PENDING"), 2,
            "zarc_update_health and zarc_update_restart must both accept it")
        self.assertIn("ZARC_UPDATE_HEALTH_PENDING",
                      (INCLUDE_DIR / "zarc" / "update_admission.h").read_text(encoding="utf-8"))

    def test_input_state_vectors_are_pinned_in_the_module_test(self):
        test = (MODULE_TESTS / "test_update_admission.c").read_text(encoding="utf-8")
        for needle in (
            "static void test_health_pending_input_state(void)",
            "unit.state = ZARC_UPDATE_HEALTH_PENDING;",
            "CHECK(zarc_update_install(&unit, &policy, &artifact, &log) == ZARC_CONFLICT);",
            "CHECK(zarc_update_restart(&unit, \"previous-image\", &log) == ZARC_OK);",
            "test_health_pending_input_state();",
        ):
            self.assertIn(needle, test, f"missing pending vector {needle!r}")


# Header-only portable fixture: the MD-D1-07 clock edge. zarc::Execution's only
# constructor is noexcept and its construction-time steady_clock read is the
# origin for the reported callback instants, so a throwing now() would be a
# terminate edge rather than an error value. The property cannot be forced from
# the outside (the standard requires it only from C++20), so the driver proves it
# holds for the toolchain building the candidate and that the clock origin is
# actually in the reported statistics.
EXECUTION_CLOCK_DRIVER = r"""
/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/execution.hpp"

#include <chrono>
#include <cstdio>
#include <type_traits>

using namespace zarc;
namespace {
struct ClockPeer : Provider {
    std::uint32_t capabilities() const noexcept override { return cap_all; }
    bool configure(std::uint32_t, std::uint64_t) noexcept override { return true; }
    bool initialize() noexcept override { return true; }
    bool receive(const Message&) noexcept override { return true; }
    bool step(std::uint64_t) noexcept override { return true; }
    bool reset() noexcept override { return true; }
    bool shutdown() noexcept override { return true; }
};
}

int main()
{
    static_assert(std::is_nothrow_constructible<Execution, Limits>::value,
                  "Execution must be constructible in a noexcept context (MD-D1-07)");
    static_assert(noexcept(std::chrono::steady_clock::now()),
                  "the host steady clock read must not throw (MD-D1-07)");
    /* Constructed exactly as the runtime constructs it: no propagate path. If the
     * clock read inside the class were able to throw, the header static_assert
     * would have stopped this translation unit from compiling at all. */
    static Execution execution{Limits{2, 8, 0, false, 0}};
    static ClockPeer peer;
    int failures = 0;
    if (execution.health().state != State::stopped) {
        std::fprintf(stderr, "FAIL initial state\n"); ++failures;
    }
    if (execution.add(1, 0, peer) != Result::ok) {
        std::fprintf(stderr, "FAIL add\n"); ++failures;
    }
    if (execution.start() != Result::ok) {
        std::fprintf(stderr, "FAIL start\n"); ++failures;
    }
    if (execution.advance(5) != Result::ok) {
        std::fprintf(stderr, "FAIL advance\n"); ++failures;
    }
    ProviderStats stats{};
    if (execution.provider_stats(1, stats) != Result::ok) {
        std::fprintf(stderr, "FAIL stats\n"); ++failures;
    } else {
        /* The reported instants are durations since construction: ordered and
         * bounded by this test's own runtime, never a raw clock epoch. */
        constexpr std::uint64_t ten_minutes_ns = 600ull * 1000ull * 1000ull * 1000ull;
        if (stats.last_begin_ns > stats.last_end_ns ||
            stats.last_end_ns >= ten_minutes_ns) {
            std::fprintf(stderr, "FAIL instant range %llu %llu\n",
                         static_cast<unsigned long long>(stats.last_begin_ns),
                         static_cast<unsigned long long>(stats.last_end_ns));
            ++failures;
        }
    }
    if (execution.shutdown() != Result::ok) {
        std::fprintf(stderr, "FAIL shutdown\n"); ++failures;
    }
    if (failures != 0) return 1;
    std::printf("ZARC-EXECUTION-CLOCK PASS\n");
    return 0;
}
"""


class ExecutionClockNoexceptTests(unittest.TestCase):
    """MD-D1-07: the noexcept constructor cannot inherit a throwing clock read."""

    @unittest.skipUnless(CXX, "no host C++ compiler available")
    def test_execution_clock_driver_passes(self):
        from pathlib import Path
        import tempfile as temporary

        with temporary.TemporaryDirectory(prefix="md-d1-07-") as raw:
            directory = Path(raw)
            driver = directory / "execution_clock_driver.cpp"
            driver.write_text(EXECUTION_CLOCK_DRIVER, encoding="utf-8")
            command = [CXX, *STRICT_CXX_FLAGS, "-pthread", "-I", str(INCLUDE_DIR),
                       str(driver), "-o", str(directory / "execution_clock_driver")]
            linked = subprocess.run(command, capture_output=True, text=True, timeout=300)
            self.assertEqual(linked.returncode, 0, linked.stdout + linked.stderr)
            ran = _execute(directory / "execution_clock_driver", directory)
            self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
            self.assertIn("ZARC-EXECUTION-CLOCK PASS", ran.stdout)

    def test_header_asserts_the_clock_property(self):
        header = (INCLUDE_DIR / "zarc" / "execution.hpp").read_text(encoding="utf-8")
        self.assertIn(
            'static_assert(noexcept(std::chrono::steady_clock::now()),', header)
        member = "const std::chrono::steady_clock::time_point created_=" \
                 "std::chrono::steady_clock::now();"
        self.assertIn(member, header)
        # The assertion has to precede the initializer it is guarding.
        self.assertLess(header.index("static_assert(noexcept(std::chrono::steady_clock"),
                        header.index(member),
                        "the compile-time gate must guard the clock read")
        self.assertIn("LWG 2992", header)
        self.assertIn("explicit Execution(Limits limits) noexcept", header)


class DelegationRegrantTests(unittest.TestCase):
    """MD-D1-08: the delegation re-grant path is an authority guard by design.

    The finding asked for the intent to be recorded rather than the behaviour
    changed. The (principal, capability) conflict refuses a wider scope over an
    existing grant and, because the match ignores `active`, makes revocation
    terminal for the table. Both properties are current behaviour; they are
    pinned so a future relaxation has to be deliberate.
    """

    @unittest.skipUnless(CC, "no host C compiler available")
    def test_host_services_module_regression_passes(self):
        code, output = build_and_run(*module_test("host_services"),
                                     name="test_host_services")
        self.assertEqual(code, 0, output)
        self.assertIn("ZARC-HOST-SERVICES PASS", output)

    def test_intent_is_recorded_at_the_guard(self):
        source = (MODULE_SOURCES / "host_services.c").read_text(encoding="utf-8")
        header = (INCLUDE_DIR / "zarc" / "host_services.h").read_text(encoding="utf-8")
        self.assertIn("MD-D1-08", source)
        self.assertIn("a wider scope cannot be smuggled in over an existing grant",
                      source)
        self.assertIn("Revocation cannot be undone by re-granting the same", source)
        self.assertIn("A grant is one-shot per (principal, capability) pair", header)
        self.assertIn("the same (principal, capability) pair cannot be granted again",
                      header)

    def test_conflict_match_still_ignores_active(self):
        """The terminal-revocation property depends on the match not filtering
        inactive entries; if that changes, the re-grant path stops being a guard."""
        source = (MODULE_SOURCES / "host_services.c").read_text(encoding="utf-8")
        guard = (
            "for (i = 0; i < table->count && i < ZARC_DELEGATIONS; i++)\n"
            "        if (table->entries[i].principal == principal &&\n"
            "            table->entries[i].capability == capability) return ZARC_CONFLICT;"
        )
        self.assertIn(guard, source)
        self.assertNotIn("active", guard)
        # Only an unreviewed grant is a denial; a conflict is a refusal of the
        # caller's request, not an authority decision against a claimant.
        denial_block = source[source.index("if (!reviewed) {"):
                              source.index("if (!reviewed) {") + 90]
        self.assertIn("table->denials++;", denial_block)
        self.assertIn("return ZARC_DENIED;", denial_block)

    def test_regrant_vectors_are_pinned_in_the_module_test(self):
        test = (MODULE_TESTS / "test_host_services.c").read_text(encoding="utf-8")
        for needle in (
            "static void test_delegation_regrant_is_terminal(void)",
            "test_delegation_regrant_is_terminal();",
            "CHECK(table.entries[0].scope == 0x1u);",
            "CHECK(zarc_delegation_grant(&table, 7u, 0x10u, 0x1u, true) == ZARC_CONFLICT);",
            "CHECK(zarc_delegation_check(&table, 7u, 0x10u, 0x7u) == ZARC_DENIED);",
            "CHECK(zarc_delegation_grant(&table, 99u, 0x80u, 0x1u, true) == ZARC_FULL);",
        ):
            self.assertIn(needle, test, f"missing re-grant vector {needle!r}")


class TransportReviewNoteTests(unittest.TestCase):
    """MD-D1-09: two recorded transport observations, pinned rather than changed.

    DoIP: with routing activation optional, one inbound diagnostic frame is
    authorized twice by the policy callback (a connection-creation pre-gate plus
    the mandatory per-message re-check). ISO 13400-2 makes the second one
    non-optional, so the observation is recorded and the call counts are pinned -
    a stateful policy is charged twice per accepted frame, once per pre-refused
    frame, and once per frame on an activation-gated connection.

    ISO-TP: the flow-control separation byte quantizes the sub-millisecond band
    0xF1..0xF9 UP to one millisecond, because the module's time base is whole
    milliseconds; rounding down would let the sender outrun a receiver that asked
    for spacing. Reserved/out-of-range bytes abort the transfer. Cited to
    ISO 15765-2 in the source and pinned across all bands.
    """

    @unittest.skipUnless(CC, "no host C compiler available")
    def test_doip_module_regression_passes(self):
        code, output = build_and_run(*module_test("doip"), name="test_doip")
        self.assertEqual(code, 0, output)
        self.assertIn("ZARC-DOIP PASS", output)

    @unittest.skipUnless(CC, "no host C compiler available")
    def test_contract_path_regression_passes(self):
        """test_contract_path is the registered ISO-TP target (four sources)."""
        code, output = build_and_run(
            [MODULE_TESTS / "test_contract_path.c"],
            [MODULE_SOURCES / name for name in
             ("cyclic_exchange.c", "packed_signals.c", "isotp.c",
              "observation_freshness.c")],
            name="test_contract_path")
        self.assertEqual(code, 0, output)
        self.assertIn("ZARC-CONTRACT PASS", output)

    def test_doip_admit_counts_are_pinned(self):
        test = (MODULE_TESTS / "test_doip.c").read_text(encoding="utf-8")
        for needle in (
            "static int test_admit_reevaluation(void)",
            "if (test_admit_reevaluation()) return 1;",
            "CHECK(admit_calls == 2u);",   # optional activation: pre-gate + re-check
            "CHECK(admit_calls == 4u);",   # per frame, not per connection
            "CHECK(admit_calls == 5u);",   # a pre-refused frame is charged once
            "CHECK(admit_calls == 1u);",   # activation request alone
            "CHECK(admit_calls == 3u);",   # gated connection: one per frame
        ):
            self.assertIn(needle, test, f"missing admit-accounting vector {needle!r}")
        source = (MODULE_SOURCES / "doip.c").read_text(encoding="utf-8")
        self.assertIn("MD-D1-09", source)
        self.assertIn("ISO 13400-2", source)
        self.assertIn("test_admit_reevaluation", source)
        self.assertEqual(
            source.count("node->config.admit(node->config.context, source)"), 2,
            "the pre-gate and the per-frame re-check are the two documented sites")

    def test_isotp_separation_bands_are_pinned(self):
        test = (MODULE_TESTS / "test_contract_path.c").read_text(encoding="utf-8")
        for needle in (
            "static int isotp_separation_time_test(void)",
            "isotp_separation_time_test() ||",
            "{0x7Fu, 127u},",
            "{0xF1u, 1u}, {0xF5u, 1u}, {0xF9u, 1u}",
            "static const uint8_t refused[] = {0x80u, 0xB3u, 0xF0u, 0xFAu, 0xFFu};",
            "CHECK(sender.failure == ZARC_ISOTP_FAIL_FLOW_CONTROL);",
            "CHECK(quantized.stmin_ms == 1u && quantized.next_ms == 301u);",
        ):
            self.assertIn(needle, test, f"missing STmin vector {needle!r}")
        source = (MODULE_SOURCES / "isotp.c").read_text(encoding="utf-8")
        self.assertIn("ISO 15765-2", source)
        self.assertIn("MD-D1-09", source)
        # The quantization and the refusal band must stay exactly as documented.
        self.assertIn("if (frame[2] <= 0x7Fu) separation = frame[2];", source)
        self.assertIn("else if (frame[2] >= 0xF1u && frame[2] <= 0xF9u) separation = 1u;",
                      source)
        self.assertIn("sender_fail(sender, ZARC_ISOTP_FAIL_FLOW_CONTROL, ZARC_DENIED)",
                      source)


class OrphanModuleRegressionPairTests(unittest.TestCase):
    """Wire the two portable-module regression pairs that had no executor.

    ``src/runtime/core/tests/test_broker_quota.c`` and
    ``src/runtime/core/tests/test_model_deploy.c`` are self-contained suites with
    their own ``main()`` (unlike the ``*.h`` files under that directory, which
    ``test_core.c`` includes and therefore runs transitively). Nothing in
    ``.github/workflows``, ``src/runtime/core/**/CMakeLists.txt`` or any
    ``tests/*.py`` named either file, so their 216 assertions could not fail a
    gate: the suites were decaying unobserved while the modules they cover kept
    changing. This class makes this file the executor, which is the same vehicle
    ``DelegationRegrantTests`` uses for ``test_host_services.c``.

    The requirements each suite serves are credited in
    ``docs/design/engineering-services/candidate-implementation-links.json``:
    ``ZARC-HOST-003``/``ZARC-HOST-010`` for the broker quota and reviewed
    delegation surface (``broker_quota.h`` names both at line 10; the map row
    ZARC-HOST-010 cites ``test_broker_quota.c`` as covering the broker delegate
    path), and ``ZARC-ADOPT-061``/``ZARC-ADOPT-062`` for staged admission and
    rollback recovery (``model_deploy.h`` names both; the map row ZARC-ADOPT-062
    carries three ``workflow_test_refs`` selectors into ``test_model_deploy.c``,
    which are pinned below verbatim so the map's claim and the executed fixture
    cannot drift apart).

    Executing the suite is not an endorsement of what it proves. In particular
    ``test_authenticity_marker`` pins that a *nonzero signature marker alone*
    admits a candidate: no signature is verified anywhere in this module, and a
    green ``ZARC-MODEL-DEPLOY PASS`` must not be read as authenticated deployment.
    """

    @unittest.skipUnless(CC, "no host C compiler available")
    def test_broker_quota_module_regression_passes(self):
        code, output = build_and_run(*module_test("broker_quota"),
                                     name="test_broker_quota")
        self.assertEqual(code, 0, output)
        self.assertIn("ZARC-BROKER-QUOTA PASS", output)

    @unittest.skipUnless(CC, "no host C compiler available")
    def test_model_deploy_module_regression_passes(self):
        code, output = build_and_run(*module_test("model_deploy"),
                                     name="test_model_deploy")
        self.assertEqual(code, 0, output)
        self.assertIn("ZARC-MODEL-DEPLOY PASS", output)

    def test_broker_quota_vectors_are_pinned_in_the_module_test(self):
        """The delegation-authority vectors behind ZARC-HOST-010 stay in the fixture.

        Each needle is a decision, not a value a refactor could move: a repeat
        delegation of the same pair is a conflict, sealing is terminal, an
        unsealed table admits nothing, and a principal's scope is exactly the set
        of services delegated to it.
        """
        test = (MODULE_TESTS / "test_broker_quota.c").read_text(encoding="utf-8")
        for needle in (
            "static void test_quota_and_delegation(void)",
            "test_quota_and_delegation();",
            "CHECK(zarc_broker_delegate(&accounting, 100u, 1u, 2u) == ZARC_CONFLICT);",
            "CHECK(zarc_broker_seal(&accounting) == ZARC_CONFLICT);",
            "CHECK(zarc_broker_admit(&accounting, 300u, 1u, 1u) == ZARC_DENIED);",
            "CHECK(zarc_broker_admit(&accounting, 100u, 1u, 1u) == ZARC_UNAVAILABLE);",
            "CHECK(zarc_broker_scope(&accounting, 100u) == 0x5u);",
            "CHECK(zarc_broker_scope(&accounting, 300u) == 0u);",
            'printf("ZARC-BROKER-QUOTA PASS\\n");',
        ):
            self.assertIn(needle, test, f"missing broker quota vector {needle!r}")
        header = (INCLUDE_DIR / "zarc" / "broker_quota.h").read_text(encoding="utf-8")
        self.assertIn("ZARC-HOST-010", header)
        self.assertIn("Delegation is a separate, reviewed act", header)

    def test_model_deploy_vectors_are_pinned_in_the_module_test(self):
        """The rollback-recovery vectors the traceability map cites stay in the fixture."""
        test = (MODULE_TESTS / "test_model_deploy.c").read_text(encoding="utf-8")
        for needle in (
            "static void test_authenticity_marker(void)",
            "test_authenticity_marker();",
            # The three selectors ZARC-ADOPT-062 publishes as workflow_test_refs.
            "CHECK(deploy.active == 0u && deploy.disabled && !deploy.staged);",
            "CHECK(zarc_deploy_rollback(&deploy, &reason) == ZARC_INCOMPATIBLE);",
            "CHECK(zarc_deploy_interrupt(&deploy) == ZARC_OK);",
            # Authenticity is its own reason code with its own counter, and the
            # marker is sufficient on its own -- see the class docstring.
            "CHECK(reason == ZARC_DEPLOY_AUTHENTICITY);",
            "CHECK(deploy.authenticity_failures == 1u);",
            "CHECK(deploy.active == 10u);",
            'printf("ZARC-MODEL-DEPLOY PASS\\n");',
        ):
            self.assertIn(needle, test, f"missing deploy vector {needle!r}")
        header = (INCLUDE_DIR / "zarc" / "model_deploy.h").read_text(encoding="utf-8")
        self.assertIn("ZARC-ADOPT-062", header)
        self.assertIn("four checks are deliberately separate", header)
        # The limit of what this suite can prove is stated at the surface it is
        # read from, so a PASS token cannot be quoted as authenticated deployment.
        self.assertIn("This module verifies no cryptographic signature", header)


if __name__ == "__main__":
    unittest.main()
