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


def _execute(binary, directory):
    for candidate in (binary, binary.with_suffix(".exe")):
        if candidate.exists():
            break
    else:
        listing = sorted(p.name for p in directory.iterdir())
        raise AssertionError(f"linker produced no executable; directory holds {listing}")
    return subprocess.run([str(candidate)], capture_output=True, text=True, timeout=120)


def build_and_run(test_units, library_units, name, cxx=False):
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
        ran = _execute(directory / name, directory)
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


if __name__ == "__main__":
    unittest.main()
