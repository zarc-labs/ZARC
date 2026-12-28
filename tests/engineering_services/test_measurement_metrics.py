# SPDX-License-Identifier: Apache-2.0
"""Aggregate metrics, unit discipline and timestamp-joined differencing (Z-WP11).

The statistical contract is quoted from ZARC-Studio main ``b60e3241d``
``lab/measurement.mjs:465-489``: the method string is
``"unweighted valid retained observations; population standard deviation"``, every one of the eight
quality states is counted, and the aggregate is ``null`` — never ``0`` — when nothing valid is
retained. The join discipline is ``lab/measurement.mjs:163-174`` (``compareRuns``): exact timestamp
matching, "Ambiguous duplicate timestamp" refused, and the alignment note
``"caller-declared same elapsed origin; not independently verified"``.

Numeric expectations below are arithmetic facts, computed by hand and stated as exact rationals,
not values read back out of the implementation: for the samples 1, 2, 3, 4 the mean is 5/2 and the
population variance is ((-3/2)^2 + (-1/2)^2 + (1/2)^2 + (3/2)^2)/4 = (6.25+... ) = 5/4.
"""
import unittest

from engineering.services.measurement_evidence import MeasurementRejection
from engineering.services.measurement_metrics import (METHOD, STUDIO_METHOD, aggregate,
                                                      cadence, delta_series, require_comparable)
from engineering.services.measurement_streams import QUALITY_STATES, SignalStream, signal_key

IDENTITY = {"version": 1, "workspaceId": "ws.zarc-lab", "projectId": "prj.p01",
            "sessionGeneration": 0, "sessionId": "ses.virtual-1",
            "providerId": "prov.zarc.virtual-environment", "mode": "synthetic"}
PROVENANCE = {"providerVersion": "4.0.0", "sourceRevision": None, "artifactSha256": None,
              "origin": "Synthetic simulation; no hardware observation"}
DEF = {"namespace": "zarc.virtual-environment", "schemaVersion": 1, "localId": "lvl",
       "sourceId": "src.a", "clockDomain": "sim.elapsed", "type": "integer", "unit": "permille",
       "min": 0, "max": 10000, "staleAfterMs": None}
KEY = signal_key(DEF)


def filled(values, *, definition=DEF, identity=IDENTITY, provenance=PROVENANCE,
           evidence_class="synthetic", start=10, step=10, basis=None):
    basis = basis or ("SIMULATED" if evidence_class == "synthetic" else None)
    target = SignalStream(identity, provenance, [definition], evidence_class=evidence_class,
                          capacity=100, basis=basis)
    key = signal_key(definition)
    for index, value in enumerate(values):
        quality, payload = value if isinstance(value, tuple) else ("valid", value)
        target.append_signal(signal_key_value=key, timestamp_clock_domain=definition["clockDomain"],
                             timestamp_ms=start + index * step, quality=quality, value=payload)
    return target, key


class AggregateTests(unittest.TestCase):
    def test_known_input_yields_the_expected_exact_aggregate(self):
        target, key = filled([1, 2, 3, 4])
        result = aggregate(target.series(key))
        self.assertEqual(result["schema"], "zarc.measurement-aggregate/1")
        self.assertEqual(result["method"], METHOD)
        self.assertEqual(result["frontend_method"], STUDIO_METHOD)
        self.assertEqual(result["unit"], "permille")
        self.assertEqual((result["min"], result["max"]), (1, 4))
        self.assertEqual(result["valid_samples"], 4)
        self.assertEqual(result["retained_samples"], 4)
        self.assertEqual(result["mean"]["representation"], "EXACT_RATIONAL")
        self.assertEqual((result["mean"]["numerator"], result["mean"]["denominator"]), (5, 2))
        self.assertEqual(result["mean"]["approx_float64"], 2.5)
        self.assertEqual((result["population_variance"]["numerator"],
                          result["population_variance"]["denominator"]), (5, 4))
        # An independent expression of the same fact: sqrt(5/4) = sqrt(5)/2.
        self.assertEqual(result["population_std_dev"]["approx_float64"], 5 ** 0.5 / 2)
        self.assertIs(result["missing_is_zero"], False)
        self.assertIs(result["physical_authority"], False)
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_all_eight_quality_states_are_counted(self):
        # ``filled`` reads a tuple as ``(quality, payload)`` (test_measurement_metrics.py:41), and the
        # assertions below ask for two valid samples, so the valid entries state the quality they
        # mean. The bare ``1``/``2`` first elements were values in a quality slot: they asked the
        # stream to ingest an undeclared quality, which is now refused at ingest.
        target, key = filled([("valid", 1), ("missing", None), ("valid", 2), ("stale", None)])
        counts = aggregate(target.series(key))["quality_counts"]
        # The count alone would pass for any eight keys; the census is the frontend's closed set.
        self.assertEqual(tuple(counts), QUALITY_STATES)
        self.assertEqual(len(counts), 8)
        self.assertEqual(counts["valid"], 2)
        self.assertEqual(counts["missing"], 1)
        self.assertEqual(counts["stale"], 1)
        self.assertEqual(counts["unavailable"], 0)
        self.assertEqual(sum(counts.values()), 4)

    def test_no_valid_sample_aggregates_to_null_not_zero(self):
        target, key = filled([("missing", None), ("unavailable", None)])
        result = aggregate(target.series(key))
        self.assertEqual(result["valid_samples"], 0)
        self.assertIsNone(result["min"])
        self.assertIsNone(result["max"])
        for field in ("mean", "population_variance", "population_std_dev"):
            self.assertIsNone(result[field]["value"], field)
            self.assertIsNone(result[field]["approx_float64"], field)
            self.assertEqual(result[field]["reason"], "no valid sample retained")

    def test_evictions_are_reported_separately_from_quality_counts(self):
        definition = dict(DEF, localId="evict")
        target = SignalStream(IDENTITY, PROVENANCE, [definition], evidence_class="synthetic",
                              capacity=3, basis="SIMULATED")
        key = signal_key(definition)
        for index, value in enumerate(range(1, 6)):
            target.append_signal(signal_key_value=key, timestamp_clock_domain="sim.elapsed",
                                 timestamp_ms=10 + index, quality="valid", value=value)
        result = aggregate(target.series(key))
        self.assertEqual(result["dropped_events"], 2)
        self.assertEqual(result["dropped_signal_samples"], 2)
        self.assertEqual(result["retained_samples"], 3)
        self.assertEqual((result["min"], result["max"]), (3, 5))

    def test_aggregating_a_non_numeric_signal_is_refused(self):
        flag = dict(DEF, localId="flag", type="boolean", unit="boolean", min=None, max=None)
        target = SignalStream(IDENTITY, PROVENANCE, [flag], evidence_class="synthetic",
                              capacity=10, basis="SIMULATED")
        target.append_signal(signal_key_value=signal_key(flag),
                             timestamp_clock_domain="sim.elapsed", timestamp_ms=1,
                             quality="valid", value=True)
        with self.assertRaisesRegex(ValueError, "statistics require a numeric signal"):
            aggregate(target.series(signal_key(flag)))

    def test_evidence_slot_is_enforced_at_read_time(self):
        target, key = filled([1, 2])
        series = target.series(key)
        self.assertEqual(aggregate(series, require_evidence="synthetic")["evidence_class"],
                         "synthetic")
        with self.assertRaises(MeasurementRejection):
            aggregate(series, require_evidence="live")


class UnitDisciplineTests(unittest.TestCase):
    def test_identical_declaration_is_admitted(self):
        left = {"unit": "degC", "min": -40, "max": 150}
        basis = require_comparable(left, dict(left))
        self.assertEqual(basis["basis"], "IDENTICAL_DECLARATION")
        self.assertEqual(basis["factor"], 1)

    def test_similar_spelling_is_not_equivalence(self):
        with self.assertRaisesRegex(ValueError, "equivalence is never inferred from spelling"):
            require_comparable({"unit": "rpm", "min": 0, "max": 8000},
                               {"unit": "1/min", "min": 0, "max": 8000})

    def test_same_unit_with_different_declared_range_is_refused(self):
        with self.assertRaisesRegex(ValueError, "different ranges"):
            require_comparable({"unit": "degC", "min": -40, "max": 150},
                               {"unit": "degC", "min": 0, "max": 100})

    def test_explicit_conversion_record_is_admitted_and_named(self):
        basis = require_comparable({"unit": "rpm", "min": 0, "max": 8000},
                                   {"unit": "rad/s", "min": 0, "max": 838},
                                   conversions=[{"from": "rpm", "to": "rad/s",
                                                 "factor": 0.10471975511965977, "offset": 0}])
        self.assertEqual(basis["basis"], "CALLER_DECLARED_CONVERSION")

    def test_a_conversion_record_without_an_offset_is_refused(self):
        with self.assertRaises(ValueError):
            require_comparable({"unit": "rpm", "min": 0, "max": 8000},
                               {"unit": "rad/s", "min": 0, "max": 838},
                               conversions=[{"from": "rpm", "to": "rad/s", "factor": 0.1}])


class DeltaTests(unittest.TestCase):
    def test_exact_timestamp_join_produces_expected_deltas(self):
        left, left_key = filled([1, 2], definition=dict(DEF, localId="a"))
        right, right_key = filled([4, 6], definition=dict(DEF, localId="b"))
        result = delta_series(left.series(left_key), right.series(right_key))
        self.assertEqual(result["schema"], "zarc.measurement-delta/1")
        self.assertEqual(result["method"], "exact timestamp join; no interpolation")
        self.assertEqual(result["alignment"],
                         "caller-declared same elapsed origin; not independently verified")
        self.assertEqual([row["time_ms"] for row in result["rows"]], [10, 20])
        self.assertEqual([row["delta"]["numerator"] for row in result["rows"]], [3, 4])
        self.assertEqual([row["delta"]["denominator"] for row in result["rows"]], [1, 1])

    def test_a_side_missing_at_a_timestamp_stays_explicit(self):
        left, left_key = filled([1])
        right, right_key = filled([9], start=20)
        rows = delta_series(left.series(left_key), right.series(right_key))["rows"]
        self.assertEqual(len(rows), 2)
        self.assertIsNone(rows[0]["right"])
        self.assertIsNone(rows[0]["delta"])
        self.assertIsNone(rows[1]["left"])
        self.assertIsNone(rows[1]["delta"])

    def test_ambiguous_duplicate_timestamp_is_refused(self):
        definition = dict(DEF, localId="dup")
        target = SignalStream(IDENTITY, PROVENANCE, [definition], evidence_class="synthetic",
                              capacity=10, basis="SIMULATED")
        key = signal_key(definition)
        for _ in range(2):
            target.append_signal(signal_key_value=key, timestamp_clock_domain="sim.elapsed",
                                 timestamp_ms=10, quality="valid", value=1)
        with self.assertRaisesRegex(ValueError, "Ambiguous|duplicate timestamp"):
            delta_series(target.series(key), target.series(key))

    def test_recorded_and_synthetic_streams_are_never_differenced_together(self):
        recorded_identity = dict(IDENTITY, mode="recorded", sessionId="ses.recorded-1")
        left, left_key = filled([1, 2], definition=dict(DEF, localId="a"),
                                identity=recorded_identity, evidence_class="recorded")
        right, right_key = filled([1, 2], definition=dict(DEF, localId="b"))
        with self.assertRaisesRegex(ValueError, "recorded"):
            delta_series(left.series(left_key), right.series(right_key))

    def test_provenance_mismatch_is_refused_before_any_comparison(self):
        other = dict(PROVENANCE, providerVersion="4.1.0")
        left, left_key = filled([1, 2], definition=dict(DEF, localId="a"))
        right, right_key = filled([1, 2], definition=dict(DEF, localId="b"), provenance=other)
        with self.assertRaisesRegex(ValueError, "provenance differs"):
            delta_series(left.series(left_key), right.series(right_key))


class CadenceTests(unittest.TestCase):
    def test_missing_grid_positions_are_reported_not_invented(self):
        target, key = filled([1, 3], start=10, step=20)
        result = cadence(target.series(key), 10)
        self.assertEqual(result["schema"], "zarc.measurement-cadence/1")
        self.assertEqual(result["missing_positions"], [20])
        self.assertEqual(result["retained_samples"], 2)
        self.assertEqual([row["delta_ms"] for row in result["intervals"]], [10, 10])

    def test_a_long_run_of_missing_positions_is_not_truncated(self):
        # The walk is bounded by the declared grid across the retained span, not by how many samples
        # survived. Two points 60 ms apart on a 10 ms grid hide five absent positions; before the
        # bound was corrected this reported one missing position and a single interval.
        target, key = filled([1, 7], start=10, step=60)
        result = cadence(target.series(key), 10)
        self.assertEqual(result["missing_positions"], [20, 30, 40, 50, 60])
        self.assertEqual([row["delta_ms"] for row in result["intervals"]], [10, 10, 10, 10, 10, 10])
        self.assertEqual(result["retained_samples"], 2)

    def test_an_unbounded_grid_is_refused_rather_than_walked(self):
        target, key = filled([1, 2], start=10, step=100001)
        with self.assertRaisesRegex(ValueError, "against the bound of"):
            cadence(target.series(key), 1)

    def test_a_period_must_be_declared(self):
        target, key = filled([1])
        with self.assertRaises(ValueError):
            cadence(target.series(key), 0)


if __name__ == "__main__":
    unittest.main()
