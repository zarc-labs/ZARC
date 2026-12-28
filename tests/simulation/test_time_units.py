# SPDX-License-Identifier: Apache-2.0
"""Boundary tests for the one named ns/us/ms conversion family.

Expectations here are written from the unit ratios and the widths the estate declares -- 1000 ns
per us, 1_000_000 ns per ms, `uint32_t timestamp_ms` in `src/runtime/core/include/zarc/core.h:52`,
int64 accumulation at 2**63-1, and the Edition 6 maximum of 9007199254740991 ns. None of them was
read back out of `time_units.py`, and the refusal tests state the outcome the contract requires
rather than the message this module happens to print.
"""
import inspect
import re
import unittest
from pathlib import Path
from time import monotonic_ns

from engineering.simulation.diagnostic_doip import Session as DoipSession
from engineering.simulation.diagnostic_session import DiagnosticSessions
from engineering.simulation.time_units import (INT64_MAX, MICROSECONDS_PER_MILLISECOND,
                                               NANOSECONDS_PER_MICROSECOND,
                                               NANOSECONDS_PER_MILLISECOND, SAFE_NS_LIMIT,
                                               TimeUnitError, UINT32_MAX, convert,
                                               convert_with_remainder, ms_to_ns, ms_to_us,
                                               monotonic_ms, monotonic_us, ns_to_ms, ns_to_us,
                                               us_to_ms, us_to_ns, within_limit)

ROOT = Path(__file__).resolve().parents[2]
SIMULATION = ROOT / "src" / "engineering" / "simulation"


class RatiosTests(unittest.TestCase):
    def test_the_ratios_are_the_defined_ones(self):
        self.assertEqual(NANOSECONDS_PER_MICROSECOND, 1000)
        self.assertEqual(NANOSECONDS_PER_MILLISECOND, 1000 * 1000)
        self.assertEqual(MICROSECONDS_PER_MILLISECOND, 1000)

    def test_the_named_limits_are_ordered(self):
        self.assertLess(UINT32_MAX, SAFE_NS_LIMIT)
        self.assertLess(SAFE_NS_LIMIT, INT64_MAX)
        # Independent of the module: 2**53 is 2**21 times 2**32.
        self.assertEqual((UINT32_MAX + 1) * 2**21, SAFE_NS_LIMIT + 1)


class DirectionTests(unittest.TestCase):
    """Every direction, at zero, at one unit, and across a truncation boundary."""

    def test_ns_to_ms(self):
        self.assertEqual(0, ns_to_ms(0))
        self.assertEqual(0, ns_to_ms(999_999))
        self.assertEqual(1, ns_to_ms(NANOSECONDS_PER_MILLISECOND))
        self.assertEqual(1, ns_to_ms(NANOSECONDS_PER_MILLISECOND + 1))
        self.assertEqual(1, ns_to_ms(2 * NANOSECONDS_PER_MILLISECOND - 1))

    def test_ns_to_us(self):
        self.assertEqual(0, ns_to_us(0))
        self.assertEqual(0, ns_to_us(999))
        self.assertEqual(1, ns_to_us(NANOSECONDS_PER_MICROSECOND))
        self.assertEqual(1000, ns_to_us(NANOSECONDS_PER_MILLISECOND))

    def test_ms_to_ns(self):
        self.assertEqual(0, ms_to_ns(0))
        self.assertEqual(1_000_000, ms_to_ns(1))
        self.assertEqual(UINT32_MAX * 1_000_000, ms_to_ns(UINT32_MAX))

    def test_us_to_ns(self):
        self.assertEqual(0, us_to_ns(0))
        self.assertEqual(1000, us_to_ns(1))
        self.assertEqual(1_000_000, us_to_ns(MICROSECONDS_PER_MILLISECOND))

    def test_ms_to_us_and_us_to_ms(self):
        self.assertEqual(0, ms_to_us(0))
        self.assertEqual(1000, ms_to_us(1))
        self.assertEqual(0, us_to_ms(999))
        self.assertEqual(1, us_to_ms(1000))
        self.assertEqual(1, us_to_ms(1999))

    def test_remainder_reports_what_truncation_dropped(self):
        self.assertEqual((0, 999_999), convert_with_remainder(999_999, source="ns", target="ms"))
        self.assertEqual((1, 0), convert_with_remainder(1_000_000, source="ns", target="ms"))
        self.assertEqual((0, 999), convert_with_remainder(999, source="ns", target="us"))
        # Upward conversions drop nothing.
        self.assertEqual((1_000_000, 0), convert_with_remainder(1, source="ms", target="ns"))

    def test_down_then_up_never_inflates_a_duration(self):
        for ns in (0, 1, 999_999, 1_000_000, INT64_MAX // 2):
            with self.subTest(ns=ns):
                self.assertLessEqual(ns_to_ms(ns) * NANOSECONDS_PER_MILLISECOND, ns)
                self.assertEqual(ns, ns_to_us(ns) * NANOSECONDS_PER_MICROSECOND
                                 + convert_with_remainder(ns, source="ns", target="us")[1])

    def test_round_trip_is_exact_upward_then_downward(self):
        for ms in (0, 1, 49, UINT32_MAX, SAFE_NS_LIMIT // NANOSECONDS_PER_MILLISECOND):
            with self.subTest(ms=ms):
                self.assertEqual(ms, ns_to_ms(ms_to_ns(ms)))


class RefusalTests(unittest.TestCase):
    LIMIT = 1_000

    def test_upward_conversion_refuses_instead_of_wrapping(self):
        # Only an upward conversion can breach a limit; a downward one truncates to zero remainder
        # and stays inside. 1_000_000 ns -> 1000 us is exactly at the limit and must be admitted.
        self.assertEqual(self.LIMIT, ns_to_us(1_000_000, limit=self.LIMIT))
        self.assertEqual(self.LIMIT, ns_to_us(1_000_001, limit=self.LIMIT))
        with self.assertRaises(TimeUnitError):
            us_to_ns(self.LIMIT + 1, limit=NANOSECONDS_PER_MICROSECOND * self.LIMIT)
        with self.assertRaises(TimeUnitError) as caught:
            ms_to_ns(1, limit=NANOSECONDS_PER_MILLISECOND - 1)
        self.assertIn("exceeds", str(caught.exception))
        with self.assertRaises(TimeUnitError):
            ms_to_us(1, limit=999)

    def test_the_int64_domain_is_the_default_ceiling(self):
        # No limit argument means the native accumulation ceiling, so a millisecond count above
        # INT64_MAX / 1_000_000 cannot be expressed in ns and must refuse rather than wrap.
        self.assertEqual(1_000_000, ms_to_ns(1))
        self.assertEqual(INT64_MAX // NANOSECONDS_PER_MILLISECOND * NANOSECONDS_PER_MILLISECOND,
                         ms_to_ns(INT64_MAX // NANOSECONDS_PER_MILLISECOND))
        with self.assertRaises(TimeUnitError):
            ms_to_ns(INT64_MAX // NANOSECONDS_PER_MILLISECOND + 1)
        with self.assertRaises(TimeUnitError):
            ms_to_ns(UINT32_MAX, limit=UINT32_MAX)

    def test_an_epoch_instant_does_not_fit_the_edition6_duration_domain(self):
        # MEASURED, and the correction this lane owes the orchestrator: an epoch-nanosecond stamp
        # for 2026-12-28 is ~1.798e18 ns, inside int64 but about 199.66x the Edition 6 maximum of
        # 9007199254740991 ns. So the candidate `*_ns` fields carry durations, never instants.
        epoch_ms = 1_798_416_000_000
        self.assertLess(ns_to_ms(ms_to_ns(epoch_ms)), INT64_MAX)
        with self.assertRaises(TimeUnitError):
            ms_to_ns(epoch_ms, limit=SAFE_NS_LIMIT)
        ratio = ms_to_ns(epoch_ms) / SAFE_NS_LIMIT
        self.assertGreater(ratio, 199.0)
        self.assertLess(ratio, 200.0)

    def test_negative_and_non_integer_quantities_are_refused(self):
        for bad in (-1, -NANOSECONDS_PER_MILLISECOND):
            with self.subTest(bad=bad):
                with self.assertRaises(TimeUnitError):
                    ns_to_ms(bad)
        for bad in (1.0, "1000", True, False, None, 1 + 0j):
            with self.subTest(bad=bad):
                with self.assertRaises(TimeUnitError):
                    ns_to_ms(bad)
                with self.assertRaises(TimeUnitError):
                    ms_to_ns(bad)

    def test_unknown_units_and_limits_are_refused(self):
        for pair in (("ns", "s"), ("s", "ns"), ("NS", "ms"), ("", "ms")):
            with self.subTest(pair=pair):
                with self.assertRaises(TimeUnitError):
                    convert(1, source=pair[0], target=pair[1])
        for bad_limit in (0, -1, 1.5, "10", True):
            with self.subTest(bad_limit=bad_limit):
                with self.assertRaises(TimeUnitError):
                    ms_to_ns(1, limit=bad_limit)

    def test_within_limit_names_the_domain_it_refused(self):
        # 49.7 days is the whole life of a native `uint32_t timestamp_ms`; the guard is how a
        # caller says out loud that a stamp past it has wrapped rather than aged.
        self.assertEqual(UINT32_MAX, ns_to_ms(us_to_ns(ms_to_us(UINT32_MAX))))
        self.assertEqual(UINT32_MAX, within_limit(UINT32_MAX, unit="ms", limit=UINT32_MAX,
                                                  label="timestamp_ms"))
        with self.assertRaises(TimeUnitError) as caught:
            within_limit(UINT32_MAX + 1, unit="ms", limit=UINT32_MAX, label="timestamp_ms")
        self.assertIn("timestamp_ms", str(caught.exception))


class MonotonicClockTests(unittest.TestCase):
    def test_monotonic_ms_matches_the_arithmetic_it_replaced(self):
        # Deterministic bracket: the named clock must land between two raw readings of the same
        # source, which is exactly what `monotonic_ns() // 1000000` computed inline.
        before = monotonic_ns()
        value = monotonic_ms()
        after = monotonic_ns()
        self.assertIs(int, type(value))
        self.assertGreaterEqual(value, before // 1_000_000)
        self.assertLessEqual(value, after // 1_000_000 + 1)
        self.assertLessEqual(monotonic_us(), monotonic_ms() * MICROSECONDS_PER_MILLISECOND + 1_000)

    def test_monotonic_is_non_decreasing(self):
        samples = [monotonic_ms() for _ in range(64)]
        self.assertEqual(samples, sorted(samples))


class AdoptionTests(unittest.TestCase):
    """The two named inline sites now go through the family, and no inline division survives."""

    def test_diagnostic_defaults_use_the_named_converter(self):
        self.assertIs(monotonic_ms,
                      inspect.signature(DoipSession.__init__).parameters["clock"].default)
        self.assertIs(monotonic_ms,
                      inspect.signature(DiagnosticSessions.__init__).parameters["clock"].default)

    def test_no_inline_nanosecond_division_remains_in_the_simulation_package(self):
        # `time_units.py` is the single place that arithmetic is allowed to be written down; every
        # other module in the package must name the converter instead.
        pattern = re.compile(r"monotonic_ns\(\)\s*//\s*1_?000_?000")
        offenders = [path.relative_to(ROOT).as_posix()
                     for path in SIMULATION.rglob("*.py")
                     if path.name != "time_units.py"
                     and pattern.search(path.read_text(encoding="utf-8"))]
        self.assertEqual([], offenders,
                         f"inline ns->ms arithmetic came back: {offenders}")

    def test_the_converter_is_self_contained(self):
        # The family may not import a contract module: `engineering.simulation` ->
        # `engineering.integration` is not an admitted package edge.
        source = (SIMULATION / "time_units.py").read_text(encoding="utf-8")
        self.assertNotIn("engineering.integration", source)
        self.assertIn("from time import monotonic_ns", source)


if __name__ == "__main__":
    unittest.main()
