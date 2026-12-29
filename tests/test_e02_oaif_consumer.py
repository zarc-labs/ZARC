# SPDX-License-Identifier: Apache-2.0
"""Unit tests for the E02 OAIF 6.0.0 consumer adapters (in-process fixtures).

These tests exercise the typed observation, lifecycle, negotiation and release-comparison
adapters with hand-built fixtures only. They require no OAIF checkout, no network, no install
and no environment variable. Every assertion concerns DRAFT, NON-NORMATIVE review behaviour; no
qualified-consumer or normative-admission claim is made or tested here.

Two subjects that used to live in this file are gone, and they are gone from the product rather
than from the test: `resolve_oaif_root` scanned sibling directories for a live OAIF checkout and
`pin_resolution` resolved a moving dependency at run time by hunting a candidate pin file. Under
the single-contract 6.0.0 posture neither route exists -- `authority.json` beside the package is
the only statement of what is consumed -- so the classes built on them were deleted rather than
renamed. The capability in them that was worth keeping, digest verification of the pinned bytes,
is carried by `engineering.integration.oaif.authority.verify_corpus()` and
`engineering.integration.oaif.conformance.verify_pinned_bytes()`, and is asserted -- with a
tamper control -- in `tests/test_oaif6_conformance_corpus.py`. What the facade does with a
verified versus an unverified authority is asserted in
`tests/test_e02_oaif_contract_surface.py`.
"""
import unittest

from engineering.integration.oaif import contracts, lifecycle, negotiation
from engineering.integration.oaif.observation import (
    MAX_INTEGER, MAX_UNCERTAINTY_US, StreamSequencing, admit_envelope, admit_observation,
    classify_freshness, project_clock,
)
from engineering.integration.oaif.report import draft_markers, draft_report
from engineering.local_exchange.serialization import sha256_object


def observation_record(**changes):
    record = {
        "contract": "draft.oaif.observation/1", "major": 1, "minor": 0,
        "producer": "lab.source", "epoch": "boot.1", "sequence": 0,
        "clock_domain": "lab.clock", "timestamp_ms": 100,
        "quality": "synchronized", "uncertainty_us": 10,
        "status": "available", "unit": "1", "value_ppm": 500000,
        "mandatory": [],
    }
    record.update(changes)
    return record


def envelope_record(**changes):
    record = {
        "contract": "draft.oaif.observation-envelope/1", "revision": "1.0.0",
        "producer": "producer.a", "stream": "stream.a", "quantity": "ratio.a",
        "build": "build.a", "configuration": "config.a", "epoch": "epoch.a",
        "clock_domain": "clock.a", "sequence": 1,
        "clock": {"quality": "synchronized", "timestamp_ms": 100, "uncertainty_us": 4},
        "status": "available", "unit": "1", "value_ppm": 500000,
    }
    record.update(changes)
    return record


class CandidateComparisonTests(unittest.TestCase):
    """`contracts.candidate_comparison` compares two surface reports, not two checkouts.

    The retired form of this class built a candidate directory on disk with a `manifest.json` and a
    `delivery.json` and digested the files it found, because the consumer's job then was to tell one
    sibling checkout from another. The single 6.0.0 package ships its bytes beside the code, so the
    comparison is over the edition axes a surface report states: release, interface format, profile
    version. Byte-level provenance moved to `conformance.verify_pinned_bytes()` and
    `authority.verify_corpus()`, which are pinned with a tamper control in
    `tests/test_oaif6_conformance_corpus.py`.
    """

    def surface(self, **changes):
        report = {
            "schema": contracts.SURFACE_SCHEMA,
            "status": "AVAILABLE",
            "release": "6.0.0",
            "interface_format": "oaif/3.0.0",
            "profile": {"id": "oaif-canonical-json/1", "version": "4.0.0"},
            "source": {"repository": "zarc-labs/OAIF", "commit": "f" * 40},
            "authorization": {"consumer_cutover": "NOT_AUTHORIZED"},
        }
        report.update(changes)
        return report

    def test_a_missing_axis_is_not_an_agreement(self):
        """Two empty reports used to compare `compatible: True`: the check passed vacuously.

        A peer that states nothing cannot be shown to see the same release, so the absent axis is
        named in `missing_axes` and the pair is incompatible -- the facade has one honest answer
        for "both say 6.0.0" and another for "neither said".
        """
        blank = {"schema": contracts.SURFACE_SCHEMA, "status": "UNRESOLVED"}
        result = contracts.candidate_comparison(blank, blank)
        self.assertFalse(result["compatible"])
        self.assertEqual(result["mismatched_axes"], [])
        self.assertEqual(result["missing_axes"], ["release", "interface_format", "profile.version"])
        for axis in ("release", "interface_format"):
            with self.subTest(axis=axis):
                one_sided = contracts.candidate_comparison(
                    self.surface(), self.surface(**{axis: None}))
                self.assertFalse(one_sided["compatible"])
                self.assertEqual(one_sided["missing_axes"], [axis])
        profile_missing = contracts.candidate_comparison(
            self.surface(), self.surface(profile={"id": "oaif-canonical-json/1", "version": None}))
        self.assertFalse(profile_missing["compatible"])
        self.assertEqual(profile_missing["missing_axes"], ["profile.version"])
        self.assertEqual(profile_missing["profile_version"], {"left": "4.0.0", "right": None})

    def test_the_same_edition_axes_compare_clean_and_claim_nothing(self):
        result = contracts.candidate_comparison(self.surface(), self.surface())
        self.assertTrue(result["compatible"])
        self.assertEqual(result["mismatched_axes"], [])
        self.assertEqual(result["missing_axes"], [])
        self.assertEqual(result["profile_version"], {"left": "4.0.0", "right": "4.0.0"})
        self.assertEqual(result["left"], {"release": "6.0.0", "commit": "f" * 40})
        self.assertEqual(result["conformance_claim"], "NONE")
        # Authorization axes are reported side by side rather than collapsed into a verdict, so a
        # reader still sees a NOT_AUTHORIZED gate instead of only "compatible".
        self.assertEqual(result["authorization"]["consumer_cutover"],
                         {"left": "NOT_AUTHORIZED", "right": "NOT_AUTHORIZED"})

    def test_a_differing_release_or_interface_format_is_named_as_an_incompatibility(self):
        for axis, value in (("release", "5.0.1"), ("interface_format", "oaif/4.0.0")):
            with self.subTest(axis=axis):
                result = contracts.candidate_comparison(
                    self.surface(), self.surface(**{axis: value}))
                self.assertFalse(result["compatible"])
                self.assertEqual(result["mismatched_axes"], [axis])
                self.assertEqual(result["conformance_claim"], "NONE")

    def test_a_differing_profile_version_is_incompatible_without_an_axis_claim(self):
        # The profile version changes what a digest means, so it breaks compatibility even though it
        # is not one of the two identity axes and must not be reported as though it were.
        result = contracts.candidate_comparison(
            self.surface(), self.surface(profile={"id": "oaif-canonical-json/1",
                                                  "version": "5.0.0"}))
        self.assertFalse(result["compatible"])
        self.assertEqual(result["mismatched_axes"], [])
        self.assertEqual(result["profile_version"], {"left": "4.0.0", "right": "5.0.0"})

    def test_an_absent_axis_is_reported_as_missing_not_as_a_mismatch(self):
        # A report that does not state an axis cannot *disagree* about it, so no mismatch is
        # fabricated -- but it also cannot be shown to see the same release. The old posture read
        # the silence as compatibility, which is how two empty reports came out `compatible: True`.
        result = contracts.candidate_comparison(self.surface(release=None), self.surface())
        self.assertEqual(result["mismatched_axes"], [])
        self.assertEqual(result["missing_axes"], ["release"])
        self.assertFalse(result["compatible"])
        self.assertIsNone(result["left"]["release"])

    def test_the_pinned_surface_agrees_with_itself(self):
        loaded = contracts.load_surface()
        result = contracts.candidate_comparison(loaded, loaded)
        self.assertTrue(result["compatible"], f"reason: {loaded.get('reason')}")
        self.assertEqual(loaded["release"], "6.0.0")
        self.assertEqual(loaded["interface_format"], "oaif/3.0.0")
        self.assertEqual(loaded["conformance_claim"], "NONE")


class ObservationAdmissionTests(unittest.TestCase):
    def test_valid_record_admitted(self):
        self.assertTrue(admit_observation(observation_record()))
        local = {k: v for k, v in observation_record(quality="local").items()
                 if k != "uncertainty_us"}
        self.assertTrue(admit_observation(local))

    def test_unavailable_record_admitted_without_value(self):
        record = {k: v for k, v in observation_record(status="unavailable").items()
                  if k != "value_ppm"}
        self.assertTrue(admit_observation(record))

    def test_optional_metadata_must_be_object(self):
        self.assertTrue(admit_observation(observation_record(optional={"note": "x"})))
        self.assertFalse(admit_observation(observation_record(optional="x")))

    def test_refusals(self):
        refusals = [
            observation_record(contract="draft.oaif.observation/2"),
            observation_record(major=True),
            observation_record(major=2),
            observation_record(minor=1),
            observation_record(value_ppm=0.5),
            observation_record(value_ppm=True),
            observation_record(unknown_field=1),
            observation_record(producer=""),
            observation_record(epoch="9bad"),
            observation_record(clock_domain="bad domain"),
            observation_record(sequence=-1),
            observation_record(sequence=MAX_INTEGER + 1),
            observation_record(timestamp_ms=-1),
            observation_record(unit="m"),
            observation_record(mandatory=["feature"]),
            observation_record(quality="holdover"),
            observation_record(quality="synchronized", uncertainty_us=None),
            observation_record(quality="local", uncertainty_us=5),
            observation_record(status="unavailable"),
            None,
            [],
            True,
        ]
        # Available without value_ppm, and unavailable WITH a value.
        refusals.append({k: v for k, v in observation_record(status="available").items()
                         if k != "value_ppm"})
        for record in refusals:
            self.assertFalse(admit_observation(record), record)


class EnvelopeAdmissionTests(unittest.TestCase):
    def test_valid_envelope_admitted(self):
        self.assertTrue(admit_envelope(envelope_record()))
        self.assertTrue(admit_envelope(envelope_record(
            correlation="corr.1",
            clock={"quality": "holdover", "timestamp_ms": 100, "uncertainty_us": 9})))

    def test_lost_clock_only_with_unavailable(self):
        lost = envelope_record(clock={"quality": "lost"}, status="unavailable")
        del lost["value_ppm"]
        self.assertTrue(admit_envelope(lost))
        self.assertFalse(admit_envelope(envelope_record(clock={"quality": "lost"})))

    def test_refusals(self):
        refusals = [
            envelope_record(revision="2.0.0"),
            envelope_record(unit="m"),
            envelope_record(sequence=-1),
            envelope_record(producer="producer.a", stream=""),
            envelope_record(quantity="bad quantity"),
            envelope_record(build="9build"),
            envelope_record(unknown=1),
            envelope_record(correlation="bad correlation"),
            envelope_record(clock={"quality": "synchronized", "timestamp_ms": 1}),
            envelope_record(clock={"quality": "local", "timestamp_ms": 1,
                                   "uncertainty_us": 2}),
            envelope_record(clock={"quality": "lost", "timestamp_ms": 1}),
            envelope_record(status="available", value_ppm=1000001),
            envelope_record(status="unavailable"),
            envelope_record(status="unavailable", value_ppm=None),
            None,
            "record",
        ]
        refusals.append({k: v for k, v in envelope_record(status="available").items()
                         if k != "value_ppm"})
        for record in refusals:
            self.assertFalse(admit_envelope(record), record)


class ClockProjectionTests(unittest.TestCase):
    def test_mapping(self):
        self.assertEqual(project_clock(("SYNCHRONIZED", 100, 4)),
                         {"quality": "synchronized", "timestamp_ms": 100,
                          "uncertainty_us": 4})
        self.assertEqual(project_clock(("HOLDOVER", 100, 4)),
                         {"quality": "holdover", "timestamp_ms": 100,
                          "uncertainty_us": 4})
        self.assertEqual(project_clock(("LOST", None, None)), {"quality": "lost"})
        self.assertIsNone(project_clock(("INVALID", None, None)))
        self.assertIsNone(project_clock(("LOST", 5, None)))
        self.assertIsNone(project_clock(None))
        self.assertIsNone(project_clock(("SYNCHRONIZED", -1, 4)))


class FreshnessTests(unittest.TestCase):
    def test_classifications(self):
        record = envelope_record(clock={"quality": "synchronized",
                                        "timestamp_ms": 100, "uncertainty_us": 4})
        self.assertEqual(classify_freshness(record, "clock.a", "epoch.a", 150, 100), "OK")
        self.assertEqual(classify_freshness(record, "clock.a", "epoch.a", 99, 100), "FUTURE")
        self.assertEqual(classify_freshness(record, "clock.a", "epoch.a", 400, 100), "STALE")
        self.assertEqual(classify_freshness(record, "clock.b", "epoch.a", 150, 100),
                         "INCOMPATIBLE")
        self.assertEqual(classify_freshness(record, "clock.a", "epoch.b", 150, 100),
                         "INCOMPATIBLE")
        lost = {k: v for k, v in envelope_record(
            clock={"quality": "lost"}, status="unavailable").items() if k != "value_ppm"}
        self.assertEqual(classify_freshness(lost, "clock.a", "epoch.a", 150, 100),
                         "UNAVAILABLE")
        self.assertEqual(classify_freshness("nope", "clock.a", "epoch.a", 150, 100),
                         "INVALID")
        self.assertEqual(classify_freshness(record, "clock.a", "epoch.a", -1, 100),
                         "INVALID")

    def test_native_uint32_wrap_is_not_reported_as_future(self):
        # Independent expectation from `src/runtime/core/include/zarc/core.h:52`, which declares
        # `uint32_t epoch, sequence, timestamp_ms`: that counter wraps at 2**32 ms (49.7 days).
        # A sample stamped just below the modulus, read by a now-clock that has already wrapped,
        # subtracts to a large negative -- so it is *fresh* and would be reported FUTURE. The
        # same bytes with the modulus added land inside the budget, so no verdict is safe.
        modulus = 2**32
        stamp = modulus - 500
        record = envelope_record(clock={"quality": "synchronized",
                                        "timestamp_ms": stamp, "uncertainty_us": 4})
        # now = 10 -> age = 10 - (2**32 - 500) = -4294966792; wrapped = 510 > 500 -> FUTURE holds.
        self.assertEqual(classify_freshness(record, "clock.a", "epoch.a", 10, 500), "FUTURE")
        # now = 10 -> wrapped age = 510; widen the budget to 600 and FUTURE/OK both fit -> INVALID.
        self.assertEqual(classify_freshness(record, "clock.a", "epoch.a", 10, 600), "INVALID")
        # Exact boundary: wrapped age equals the budget, so the reading is inside it -> INVALID.
        self.assertEqual(classify_freshness(record, "clock.a", "epoch.a", 10, 510), "INVALID")
        # A small regression is still a regression: not a modulus artefact, still FUTURE.
        recent = envelope_record(clock={"quality": "synchronized",
                                         "timestamp_ms": 1000, "uncertainty_us": 4})
        self.assertEqual(classify_freshness(recent, "clock.a", "epoch.a", 999, 600), "FUTURE")

    def test_wrap_guard_does_not_reach_a_host_epoch_clock(self):
        # now_ms above the uint32 width is a host epoch-millisecond reading, which cannot have
        # come from the native counter, so the guard must not fire and the ordinary verdict holds.
        record = envelope_record(clock={"quality": "synchronized",
                                        "timestamp_ms": 2**32 + 10, "uncertainty_us": 4})
        self.assertEqual(classify_freshness(record, "clock.a", "epoch.a", 2**32 + 5, 100),
                         "FUTURE")


class ObservationUncertaintyCeilingTests(unittest.TestCase):
    """One field name gets one ceiling across both draft surfaces.

    The values are measured, not read back from the implementation: `admit_observation` has always
    bounded `uncertainty_us` with MAX_UNCERTAINTY_US (2**32 - 1) while `_valid_clock` bounded the
    same field name with MAX_INTEGER (2**53 - 1), i.e. 2**21 = 2,097,152 times wider. 2**40 =
    1099511627776 sits strictly between the two, so it used to be refused on a
    `draft.oaif.observation/1` record and admitted on a `draft.oaif.observation-envelope/1` clock.
    """

    MID = 2**40

    def test_the_two_ceilings_are_2_to_the_8_apart_and_ordered(self):
        self.assertEqual(MAX_INTEGER, 2**53 - 1)
        self.assertEqual(MAX_UNCERTAINTY_US, 2**32 - 1)
        self.assertEqual(MAX_INTEGER + 1, (MAX_UNCERTAINTY_US + 1) * 2**21)
        self.assertLess(MAX_UNCERTAINTY_US, self.MID)

    def test_uncertainty_above_the_uint32_ceiling_is_refused_on_both_surfaces(self):
        self.assertFalse(admit_observation(observation_record(uncertainty_us=self.MID)))
        envelope = envelope_record(clock={"quality": "synchronized",
                                          "timestamp_ms": 100, "uncertainty_us": self.MID})
        self.assertFalse(admit_envelope(envelope))
        self.assertIsNone(project_clock(("SYNCHRONIZED", 100, self.MID)))

    def test_the_uint32_ceiling_itself_is_still_admitted_on_both_surfaces(self):
        self.assertTrue(admit_observation(observation_record(uncertainty_us=MAX_UNCERTAINTY_US)))
        envelope = envelope_record(clock={"quality": "synchronized", "timestamp_ms": 100,
                                          "uncertainty_us": MAX_UNCERTAINTY_US})
        self.assertTrue(admit_envelope(envelope))
        self.assertEqual(project_clock(("HOLDOVER", 100, MAX_UNCERTAINTY_US)),
                         {"quality": "holdover", "timestamp_ms": 100,
                          "uncertainty_us": MAX_UNCERTAINTY_US})
        self.assertFalse(admit_observation(observation_record(uncertainty_us=MAX_UNCERTAINTY_US + 1)))
        self.assertFalse(admit_envelope(envelope_record(
            clock={"quality": "synchronized", "timestamp_ms": 100,
                   "uncertainty_us": MAX_UNCERTAINTY_US + 1})))

    def test_timestamp_ms_keeps_its_own_wider_domain(self):
        # The tightening is on uncertainty_us only. An epoch-millisecond stamp above 2**32 is a
        # legitimate host reading and must stay admissible; MAX_INTEGER still bounds it.
        big = 1_798_416_000_000          # 2026-12-28 in epoch milliseconds
        self.assertTrue(admit_observation(observation_record(timestamp_ms=big)))
        self.assertTrue(admit_envelope(envelope_record(
            clock={"quality": "synchronized", "timestamp_ms": big, "uncertainty_us": 4})))
        self.assertFalse(admit_observation(observation_record(timestamp_ms=MAX_INTEGER + 1)))


class StreamSequencingTests(unittest.TestCase):
    def test_register_and_duplicate(self):
        seq = StreamSequencing()
        seq, status = seq.register(envelope_record())
        self.assertEqual(status, "OK")
        _, status = seq.register(envelope_record())
        self.assertEqual(status, "REFUSED")
        _, status = seq.register(envelope_record(sequence=-1))
        self.assertEqual(status, "INVALID")

    def test_epoch_replacement_is_explicit(self):
        seq, _ = StreamSequencing().register(envelope_record())
        next_seq, status = seq.replace_epoch(envelope_record(epoch="epoch.b"))
        self.assertEqual(status, "OK")
        self.assertIn("epoch.a", next_seq.streams[("producer.a", "stream.a")].retired)
        _, status = seq.replace_epoch(envelope_record(epoch="epoch.a"))
        self.assertEqual(status, "REFUSED")
        _, status = next_seq.replace_epoch(envelope_record(epoch="epoch.a"))
        self.assertEqual(status, "REFUSED")
        _, status = next_seq.replace_epoch(envelope_record(epoch="epoch.b"))
        self.assertEqual(status, "REFUSED")

    def test_consume_ordering_and_state_preservation(self):
        seq, _ = StreamSequencing().register(envelope_record(sequence=5,
                                                              clock={"quality": "local",
                                                                     "timestamp_ms": 100}))
        seq, status = seq.consume(envelope_record(sequence=6,
                                                  clock={"quality": "local",
                                                         "timestamp_ms": 100}))
        self.assertEqual(status, "OK")
        self.assertEqual(seq.streams[("producer.a", "stream.a")].sequence, 6)
        # Regression preserves prior state.
        seq, status = seq.consume(envelope_record(sequence=7,
                                                  clock={"quality": "local",
                                                         "timestamp_ms": 99}))
        self.assertEqual(status, "OUT_OF_ORDER")
        self.assertEqual(seq.streams[("producer.a", "stream.a")].sequence, 6)
        # Duplicate sequence refused.
        _, status = seq.consume(envelope_record(sequence=6,
                                                clock={"quality": "local",
                                                       "timestamp_ms": 101}))
        self.assertEqual(status, "OUT_OF_ORDER")
        # Unregistered stream is incompatible; identity mismatch too.
        empty = StreamSequencing()
        _, status = empty.consume(envelope_record())
        self.assertEqual(status, "INCOMPATIBLE")
        other, _ = empty.register(envelope_record(quantity="ratio.b"))
        _, status = other.consume(envelope_record(quantity="ratio.a"))
        self.assertEqual(status, "INCOMPATIBLE")
        # A valid advance after the refusals still works; state was preserved.
        seq, status = seq.consume(envelope_record(sequence=7,
                                                  clock={"quality": "local",
                                                         "timestamp_ms": 100}))
        self.assertEqual(status, "OK")


class ClockQualityTests(unittest.TestCase):
    def anchor(self, **changes):
        base = dict(domain="d", epoch="e", local=100, reference=500, base=10,
                    source=5, drift=1000, accuracy=15, holdover=20)
        base.update(changes)
        return lifecycle.new_anchor(**base)

    def test_invalid_anchor_refused(self):
        for changes in ({"base": 4}, {"accuracy": 0}, {"holdover": 0},
                        {"drift": 1_000_001}, {"domain": "9d"}, {"local": -1}):
            with self.assertRaises(ValueError):
                self.anchor(**changes)

    def test_synchronized_then_holdover_then_lost(self):
        clock = self.anchor()
        clock, (q, ts, unc) = lifecycle.project_reading(clock, 100)
        self.assertEqual((q, ts, unc), ("SYNCHRONIZED", 500, 10))
        clock, (q, ts, unc) = lifecycle.project_reading(clock, 106)
        self.assertEqual((q, ts, unc), ("HOLDOVER", 506, 16))
        clock, (q, ts, unc) = lifecycle.project_reading(clock, 120)
        self.assertEqual((q, ts, unc), ("HOLDOVER", 520, 30))
        clock, outcome = lifecycle.project_reading(clock, 121)
        self.assertEqual(outcome, ("LOST", None, None))
        self.assertTrue(clock.lost)
        clock, outcome = lifecycle.project_reading(clock, 500)
        self.assertEqual(outcome, ("LOST", None, None))

    def test_source_loss_is_sticky(self):
        clock = self.anchor()
        clock, (q, ts, unc) = lifecycle.project_reading(clock, 101, source_lost=True)
        self.assertEqual((q, ts, unc), ("HOLDOVER", 501, 11))
        clock, (q, ts, unc) = lifecycle.project_reading(clock, 102)
        self.assertEqual((q, ts, unc), ("HOLDOVER", 502, 12))

    def test_regression_latches_lost(self):
        clock = self.anchor()
        clock, _ = lifecycle.project_reading(clock, 101)
        clock, outcome = lifecycle.project_reading(clock, 100)
        self.assertEqual(outcome, ("LOST", None, None))
        self.assertTrue(clock.lost)

    def test_invalid_sample_preserves_state(self):
        clock = self.anchor()
        same, outcome = lifecycle.project_reading(clock, -1)
        self.assertEqual(outcome, ("INVALID", None, None))
        self.assertIs(same, clock)
        same, outcome = lifecycle.project_reading(clock, 101, source_lost="yes")
        self.assertEqual(outcome, ("INVALID", None, None))
        self.assertIs(same, clock)

    def test_overflow_latches_lost(self):
        clock = lifecycle.new_anchor("d", "e", 0, MAX_INTEGER, 1, 1, 0, 2, 20)
        clock, outcome = lifecycle.project_reading(clock, 1)
        self.assertEqual(outcome, ("LOST", None, None))
        self.assertTrue(clock.lost)

    def test_ceil_drift_growth(self):
        clock = lifecycle.new_anchor("d", "e", 0, 0, 1, 1, 1, 2, 20)
        clock, (q, ts, unc) = lifecycle.project_reading(clock, 1)
        self.assertEqual((q, ts, unc), ("SYNCHRONIZED", 1, 2))


class RecordSequenceTests(unittest.TestCase):
    def test_scope_validation(self):
        with self.assertRaises(ValueError):
            lifecycle.begin_scope("9bad", "e", "d")

    def test_ordering(self):
        scope = lifecycle.begin_scope("lab.source", "boot.1", "lab.clock")
        scope, status = lifecycle.observe_sequence(scope, observation_record(sequence=3,
                                                                             timestamp_ms=100))
        self.assertEqual(status, "OK")
        scope, status = lifecycle.observe_sequence(scope, observation_record(sequence=4,
                                                                             timestamp_ms=100))
        self.assertEqual(status, "OK")
        scope, status = lifecycle.observe_sequence(scope, observation_record(sequence=5,
                                                                             timestamp_ms=99))
        self.assertEqual(status, "OUT_OF_ORDER")
        self.assertEqual(scope.sequence, 4)
        scope, status = lifecycle.observe_sequence(scope, observation_record(sequence=4,
                                                                             timestamp_ms=100))
        self.assertEqual(status, "OUT_OF_ORDER")
        # Gap allowed.
        scope, status = lifecycle.observe_sequence(scope, observation_record(sequence=9,
                                                                             timestamp_ms=200))
        self.assertEqual(status, "OK")

    def test_incompatible_and_invalid(self):
        scope = lifecycle.begin_scope("lab.source", "boot.1", "lab.clock")
        _, status = lifecycle.observe_sequence(scope, observation_record(epoch="other"))
        self.assertEqual(status, "INCOMPATIBLE")
        _, status = lifecycle.observe_sequence(scope, observation_record(clock_domain="other"))
        self.assertEqual(status, "INCOMPATIBLE")
        _, status = lifecycle.observe_sequence(scope, observation_record(sequence=-1))
        self.assertEqual(status, "INVALID")
        self.assertIsNone(scope.sequence)


class ServiceLifecycleTests(unittest.TestCase):
    dependencies = {"a": [], "b": ["a"], "c": ["b"]}

    def test_registry_validation(self):
        states = lifecycle.service_registry(self.dependencies)
        self.assertEqual(states, {"a": "STOPPED", "b": "STOPPED", "c": "STOPPED"})
        for bad in ({}, {"a": ["a"]}, {"a": ["missing"]}, {"a": ["x", "x"]},
                    {"a": ["b"], "b": ["a"]}, {"a": "not-a-list"}):
            with self.assertRaises(ValueError):
                lifecycle.service_registry(bad)

    def test_dependency_gated_ready_and_deadline(self):
        states = lifecycle.service_registry(self.dependencies)
        states, status = lifecycle.transition(self.dependencies, states, "b",
                                              "STARTING", True, 0, 10)
        self.assertEqual((status, states["b"]), ("OK", "STARTING"))
        states, status = lifecycle.transition(self.dependencies, states, "b",
                                              "READY", True, 0, 10)
        self.assertEqual(status, "REFUSED")
        self.assertEqual(states["b"], "STARTING")
        states, status = lifecycle.transition(self.dependencies, states, "a",
                                              "STARTING", True, 0, 10)
        self.assertEqual(status, "OK")
        states, status = lifecycle.transition(self.dependencies, states, "a",
                                              "READY", True, 11, 10)
        self.assertEqual(status, "REFUSED")
        states, status = lifecycle.transition(self.dependencies, states, "a",
                                              "READY", True, 10, 10)
        self.assertEqual((status, states["a"]), ("OK", "READY"))
        states, status = lifecycle.transition(self.dependencies, states, "b",
                                              "READY", True, 0, 10)
        self.assertEqual((status, states["b"]), ("OK", "READY"))

    def test_preconditions_and_transitions(self):
        states = lifecycle.service_registry(self.dependencies)
        states, status = lifecycle.transition(self.dependencies, states, "a",
                                              "STARTING", False, 0, 10)
        self.assertEqual(status, "REFUSED")
        states, status = lifecycle.transition(self.dependencies, states, "a",
                                              "READY", True, 0, 10)
        self.assertEqual(status, "REFUSED")  # STOPPED->READY is not a valid transition
        states, status = lifecycle.transition(self.dependencies, states, "a",
                                              "STARTING", True, 0, 0)
        self.assertEqual(status, "REFUSED")  # zero deadline invalid
        states, status = lifecycle.transition(self.dependencies, states, "a",
                                              "STARTING", True, 0, 10)
        self.assertEqual((status, states["a"]), ("OK", "STARTING"))
        states, status = lifecycle.transition(self.dependencies, states, "a",
                                              "FAILED", True, 0, 10)
        self.assertEqual((status, states["a"]), ("OK", "FAILED"))
        states, status = lifecycle.transition(self.dependencies, states, "a",
                                              "STOPPED", True, 0, 10)
        self.assertEqual((status, states["a"]), ("OK", "STOPPED"))

    def test_degradation_cascades_transitively(self):
        states = lifecycle.service_registry(self.dependencies)
        for service, target in (("a", "STARTING"), ("a", "READY"),
                                ("b", "STARTING"), ("b", "READY"),
                                ("c", "STARTING"), ("c", "READY")):
            states, status = lifecycle.transition(self.dependencies, states,
                                                  service, target, True, 0, 10)
            self.assertEqual(status, "OK")
        states, status = lifecycle.transition(self.dependencies, states, "a",
                                              "STOPPED", True, 0, 10)
        self.assertEqual(status, "OK")
        self.assertEqual(states, {"a": "STOPPED", "b": "DEGRADED", "c": "DEGRADED"})

    def test_unknown_service_refused_without_mutation(self):
        states = lifecycle.service_registry(self.dependencies)
        same, status = lifecycle.transition(self.dependencies, states, "z",
                                            "STARTING", True, 0, 10)
        self.assertEqual(status, "REFUSED")
        self.assertIs(same, states)


class CompatibilityNegotiationTests(unittest.TestCase):
    def endpoint(self, contract="draft.x/1", revisions=((1, 0), (1, 1)),
                 offered=("a", "b"), required=("a",)):
        return {"contract": contract,
                "revisions": [list(r) for r in revisions],
                "offered": list(offered), "required": list(required)}

    def test_greatest_common_revision_and_intersection(self):
        left = self.endpoint()
        right = self.endpoint(revisions=((1, 0), (1, 1)), offered=("a", "c"), required=())
        status, selection = negotiation.negotiate_compatibility(left, right)
        self.assertEqual(status, "OK")
        self.assertEqual(selection, {"revision": [1, 1], "features": ["a"]})

    def test_no_common_revision(self):
        right = self.endpoint(revisions=((3, 0),))
        status, _ = negotiation.negotiate_compatibility(self.endpoint(), right)
        self.assertEqual(status, "INCOMPATIBLE")

    def test_missing_required_feature(self):
        right = self.endpoint(offered=("c",), required=())
        self.assertEqual(negotiation.negotiate_compatibility(self.endpoint(), right)[0],
                         "INCOMPATIBLE")

    def test_wrong_contract(self):
        right = self.endpoint(contract="draft.y/1")
        self.assertEqual(negotiation.negotiate_compatibility(self.endpoint(), right)[0],
                         "INCOMPATIBLE")

    def test_invalid_endpoints(self):
        for bad in (None, {}, {"contract": "", "revisions": [[1, 0]],
                               "offered": [], "required": []},
                    self.endpoint(revisions=((1, 0), (1, 0))),
                    self.endpoint(required=("z",)),
                    self.endpoint(revisions=((1, 0), (70000, 0)))):
            self.assertEqual(negotiation.negotiate_compatibility(bad, self.endpoint())[0],
                             "INVALID")


class AdmissionNegotiationTests(unittest.TestCase):
    digest = "a" * 64

    def endpoint(self, contract="draft.oaif.observation-envelope/1", revision="1.0.0",
                 digest=None, representations=("parsed-json",), offered=(), required=()):
        return {"contract": contract,
                "revisions": [{"revision": revision,
                               "digest": digest or self.digest,
                               "representations": list(representations),
                               "offered": list(offered), "required": list(required)}]}

    def registry(self, contract="draft.oaif.observation-envelope/1"):
        return {(contract, "1.0.0"): self.digest}

    def test_exact_selection(self):
        status, context = negotiation.negotiate_admission(
            self.endpoint(), self.endpoint(), self.registry())
        self.assertEqual(status, "OK")
        self.assertEqual((context.contract, context.revision, context.digest,
                          context.representation, context.features),
                         ("draft.oaif.observation-envelope/1", "1.0.0", self.digest,
                          "parsed-json", ()))

    def test_greatest_revision_and_first_representation(self):
        high = "b" * 64
        registry = {( "draft.oaif.observation-envelope/1", "1.0.1"): high}
        left = {"contract": "draft.oaif.observation-envelope/1", "revisions": [
            {"revision": "1.0.0", "digest": self.digest,
             "representations": ["parsed-json"], "offered": [], "required": []},
            {"revision": "1.0.1", "digest": high,
             "representations": ["parsed-json", "canonical-envelope-json"],
             "offered": [], "required": []}]}
        right = {"contract": "draft.oaif.observation-envelope/1", "revisions": [
            {"revision": "1.0.1", "digest": high,
             "representations": ["canonical-envelope-json", "parsed-json"],
             "offered": [], "required": []}]}
        status, context = negotiation.negotiate_admission(left, right, registry)
        self.assertEqual(status, "OK")
        self.assertEqual((context.revision, context.representation),
                         ("1.0.1", "canonical-envelope-json"))

    def test_refusals(self):
        self.assertEqual(negotiation.negotiate_admission(
            self.endpoint(digest="b" * 64), self.endpoint(), self.registry())[0],
            "INCOMPATIBLE")
        self.assertEqual(negotiation.negotiate_admission(
            self.endpoint(), self.endpoint(representations=("other",)),
            self.registry())[0], "INCOMPATIBLE")
        self.assertEqual(negotiation.negotiate_admission(
            self.endpoint(), self.endpoint(offered=("f",), required=("f",)),
            self.registry())[0], "INCOMPATIBLE")
        self.assertEqual(negotiation.negotiate_admission(
            self.endpoint(), self.endpoint(contract="draft.other/1"),
            self.registry())[0], "CONTRACT")
        self.assertEqual(negotiation.negotiate_admission(
            self.endpoint(revision="01.0.0"), self.endpoint(), self.registry())[0],
            "INVALID")
        self.assertEqual(negotiation.negotiate_admission(
            None, self.endpoint(), self.registry())[0], "INVALID")

    def test_admit_with_context(self):
        status, context = negotiation.negotiate_admission(
            self.endpoint(), self.endpoint(), self.registry())
        record = envelope_record()
        self.assertEqual(negotiation.admit_with_context(context, record,
                                                        self.registry()), "OK")
        self.assertEqual(negotiation.admit_with_context(
            context, dict(record, revision="2.0.0"), self.registry()), "INVALID")
        self.assertEqual(negotiation.admit_with_context(context, record, {}),
                         "INCOMPATIBLE")
        featured = negotiation.NegotiatedAdmission(
            "draft.oaif.observation-envelope/1", "1.0.0", self.digest,
            "parsed-json", ("f",))
        self.assertEqual(negotiation.admit_with_context(
            featured, record, self.registry()), "UNSUPPORTED")
        self.assertEqual(negotiation.admit_with_context(
            None, record, self.registry()), "INCOMPATIBLE")


class SurfaceDeclarationTests(unittest.TestCase):
    def surface(self, schema_digest="c" * 64, exists=True):
        return {"status": "AVAILABLE", "contracts": {
            "draft.oaif.observation-envelope/1": {
                "schema": {"exists": exists, "sha256": schema_digest}}}}

    def test_endpoint_declared_from_schema_digest(self):
        endpoint, reason = negotiation.consumer_endpoint(
            self.surface(), "draft.oaif.observation-envelope/1")
        self.assertIsNone(reason)
        self.assertEqual(endpoint["revisions"][0]["digest"], "c" * 64)
        self.assertEqual(endpoint["revisions"][0]["representations"], ["parsed-json"])
        pins = negotiation.registry_pins(self.surface())
        self.assertEqual(pins, {("draft.oaif.observation-envelope/1", "1.0.0"): "c" * 64})

    def test_missing_schema_refuses(self):
        endpoint, reason = negotiation.consumer_endpoint(
            self.surface(exists=False), "draft.oaif.observation-envelope/1")
        self.assertIsNone(endpoint)
        self.assertIn("no schema digest", reason)
        endpoint, reason = negotiation.consumer_endpoint(
            {"status": "UNRESOLVED", "reason": "absent"},
            "draft.oaif.observation-envelope/1")
        self.assertIsNone(endpoint)
        self.assertEqual(reason, "absent")
        self.assertEqual(negotiation.registry_pins({"status": "UNRESOLVED"}), {})


class ReportMarkerTests(unittest.TestCase):
    def test_markers(self):
        markers = draft_markers()
        self.assertIs(markers["normative_admission"], False)
        self.assertIs(markers["qualified_consumer"], False)
        self.assertEqual(markers["acceptance"], "NOT RUN")
        self.assertIn("PENDING", markers["normative_approval"])

    def test_digest_covers_record(self):
        result = draft_report("subject", {"a": 1})
        self.assertEqual(result["record_sha256"], sha256_object(result["record"]))
        self.assertEqual(result["record"]["subject"], "subject")


if __name__ == "__main__":
    unittest.main()
