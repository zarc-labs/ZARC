# SPDX-License-Identifier: Apache-2.0
"""Unit tests for the E02 draft OAIF consumer adapters (in-process fixtures).

These tests exercise the typed observation, lifecycle and negotiation adapters
with hand-built fixtures only. They require no OAIF checkout, no network and no
installs. Every assertion concerns DRAFT, NON-NORMATIVE review behaviour; no
qualified-consumer or normative-admission claim is made or tested here.
"""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from engineering.integration.oaif_consumer import OaifConsumer, resolve_oaif_root
from engineering.integration.oaif_consumer import contracts, lifecycle, negotiation
from engineering.integration.oaif_consumer import pin_resolution
from engineering.integration.oaif_consumer.observation import (
    MAX_INTEGER, StreamSequencing, admit_envelope, admit_observation,
    classify_freshness, project_clock,
)
from engineering.integration.oaif_consumer.report import draft_markers, draft_report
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


class CandidateInputTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.surface = {"status": "AVAILABLE", "oaif_root": temporary.name}
        root = Path(temporary.name) / contracts.CANDIDATE_DIRECTORY
        root.mkdir(parents=True)
        self.manifest = root / "manifest.json"
        self.delivery = root / "delivery.json"

    def test_bad_json_shapes_are_reported_without_claiming_comparison(self):
        self.delivery.write_bytes(b"{}")
        for manifest in (None, [], {}, {"contracts": None}, {"contracts": []},
                         {"contracts": [1]}, {"contracts": {}}):
            with self.subTest(manifest=manifest):
                self.manifest.write_text(json.dumps(manifest), encoding="utf-8")
                result = contracts.candidate_comparison(self.surface)
                self.assertEqual(result["status"], "SKIPPED")
                self.assertIn("candidate unreadable", result["reason"])
        self.manifest.write_bytes(b'{"contracts":[{}]}')
        self.delivery.write_bytes(b'[]')
        self.assertEqual(contracts.candidate_comparison(self.surface)["status"], "SKIPPED")

    def test_digest_covers_original_bytes_including_line_endings(self):
        raw = b"{}\r\n"
        self.delivery.write_bytes(raw)
        entry = {"path": "delivery.json", "sha256": hashlib.sha256(raw).hexdigest()}
        self.manifest.write_text(json.dumps({"contracts": [entry]}), encoding="utf-8")
        result = contracts.candidate_comparison(self.surface)
        self.assertTrue(result["contracts"][0]["delivery_digest_matches"])
        self.delivery.write_bytes(b"{}")
        result = contracts.candidate_comparison(self.surface)
        self.assertFalse(result["contracts"][0]["delivery_digest_matches"])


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
            {"status": "SKIPPED", "reason": "absent"},
            "draft.oaif.observation-envelope/1")
        self.assertIsNone(endpoint)
        self.assertEqual(reason, "absent")
        self.assertEqual(negotiation.registry_pins({"status": "SKIPPED"}), {})


class ConsumerSkipTests(unittest.TestCase):
    def absent_root(self):
        with tempfile.TemporaryDirectory() as work:
            consumer = OaifConsumer(root=Path(work) / "no-such-oaif")
            self.assertEqual(consumer.status, "SKIPPED")
            self.assertIn("absent", consumer.skip_reason)
            result = consumer.negotiate_with_peer({"contract": "x", "revisions": []})
            record = result["record"]
            self.assertEqual(record["payload"]["status"], "SKIPPED")
            self.assertFalse(record["normative_admission"])
            self.assertFalse(record["qualified_consumer"])
            self.assertEqual(record["acceptance"], "NOT RUN")
            self.assertIn("PENDING", record["normative_approval"])
            comparison = consumer.compare_candidate()
            self.assertEqual(comparison["status"], "SKIPPED")
            review = consumer.review()
            self.assertEqual(review["record"]["payload"]["surface_status"], "SKIPPED")
            self.assertEqual(review["record_sha256"],
                             sha256_object(review["record"]))

    def test_environment_root_precedence(self):
        with mock.patch.dict(os.environ, {"OAIF_ROOT": "/nonexistent/e02-oaif"}):
            path, reason = resolve_oaif_root()
        self.assertIsNone(path)
        self.assertIn("OAIF_ROOT", reason)

    def test_default_root_is_sibling_relative(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("OAIF_ROOT", None)
            path, reason = resolve_oaif_root()
        # The sibling checkout exists in this workspace; either outcome is
        # acceptable, but the default must resolve relative to the repository.
        if path is not None:
            self.assertTrue((path / "schemas").is_dir())
        else:
            self.assertIn("default", reason)


PIN_REVISION = "932cdee7d47ff94adbf844ca27daca90bb932a30"
PIN_ARTIFACT = "schemas/interface.schema.json"


def write_pin(directory, artifacts, *, schema=pin_resolution.CANDIDATE_PIN_SCHEMA,
              revision=PIN_REVISION, digests=None):
    """Write a synthetic authority record and return its path.

    The record is hand-built here because the real pin lives on PR #1535 and is
    absent from this branch; these tests must not depend on it landing.
    """
    pin = {
        "schema": schema,
        "recorded": "2026-12-19",
        "upstream": {"repository": "zarc-labs/OAIF", "revision": revision},
        "candidate_version": "2.0.0",
        "status": "CANDIDATE_NOT_AUTHORIZED",
        "authorization": {"gates": {"consumer_cutover": "NOT_AUTHORIZED"}},
        "artifacts": artifacts,
        "contract_digests": {} if digests is None else digests,
    }
    path = Path(directory) / "candidate-pin.json"
    path.write_text(json.dumps(pin), encoding="utf-8")
    return path


def cache_artifact(directory, relative, body):
    """Write one cache file and return the artifact entry that describes it."""
    target = Path(directory) / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(body)
    return {"path": relative,
            "sha256": hashlib.sha256(body).hexdigest(),
            "size": len(body)}


class PinResolutionTests(unittest.TestCase):
    """Migration decision D3: resolve from the pin, digests verified."""

    def test_absent_pin_is_unresolved_and_never_falls_back_to_the_cache(self):
        with tempfile.TemporaryDirectory() as work:
            cache = Path(work) / "cache"
            entry = cache_artifact(cache, PIN_ARTIFACT, b'{"a": 1}')
            missing = Path(work) / "no-such-pin.json"
            result = pin_resolution.resolve_pin_verified_root(root=cache,
                                                              pin_path=missing)
            self.assertEqual(result["state"], pin_resolution.UNRESOLVED_PIN_ABSENT)
            self.assertFalse(result["resolved"])
            self.assertIs(result["pin_present"], False)
            self.assertIsNone(result["revision"])
            self.assertIn(str(missing), result["reason"])
            # The cache holds the right bytes and is still not an authority.
            self.assertEqual(entry["sha256"], hashlib.sha256(b'{"a": 1}').hexdigest())
            self.assertEqual(result["verified_paths"], [])
            self.assertEqual(result["verified_artifact_count"], 0)
            self.assertEqual(result["consumer_cutover"], "NOT_AUTHORIZED")

    def test_matching_cache_bytes_resolve(self):
        with tempfile.TemporaryDirectory() as work:
            cache = Path(work) / "cache"
            entry = cache_artifact(cache, PIN_ARTIFACT, b'{"a": 1}')
            pin_path = write_pin(work, [entry],
                                 digests={"examples/agent_catalog.yaml": "d" * 64})
            result = pin_resolution.resolve_pin_verified_root(root=cache,
                                                              pin_path=pin_path)
            self.assertEqual(result["state"], pin_resolution.RESOLVED)
            self.assertTrue(result["resolved"])
            self.assertEqual(result["revision"], PIN_REVISION)
            self.assertEqual(result["candidate_version"], "2.0.0")
            self.assertEqual(result["verified_paths"], [PIN_ARTIFACT])
            self.assertEqual(result["verified_artifact_count"], 1)
            self.assertEqual(result["artifact_count"], 1)
            self.assertEqual(result["contract_digest_count"], 1)
            # A file-digest pass is not a semantic pass; the gap is named.
            self.assertFalse(result["contract_digests_verified"])
            self.assertIn("NOT re-derived", result["contract_digests_note"])

    def test_mismatched_cache_bytes_are_a_mismatch_not_a_served_result(self):
        with tempfile.TemporaryDirectory() as work:
            cache = Path(work) / "cache"
            pinned = cache_artifact(Path(work) / "scratch", PIN_ARTIFACT, b'{"a": 1}')
            served = cache_artifact(cache, PIN_ARTIFACT, b'{"a": 2}')
            pin_path = write_pin(work, [pinned])
            result = pin_resolution.resolve_pin_verified_root(root=cache,
                                                              pin_path=pin_path)
            self.assertEqual(result["state"], pin_resolution.UNRESOLVED_DIGEST_MISMATCH)
            self.assertFalse(result["resolved"])
            self.assertEqual(result["verified_paths"], [])
            self.assertEqual(len(result["mismatches"]), 1)
            mismatch = result["mismatches"][0]
            self.assertEqual(mismatch["path"], PIN_ARTIFACT)
            self.assertEqual(mismatch["expected_sha256"], pinned["sha256"])
            self.assertEqual(mismatch["actual_sha256"], served["sha256"])
            self.assertNotEqual(mismatch["expected_sha256"], mismatch["actual_sha256"])

    def test_size_disagreement_is_a_mismatch_even_when_the_digest_agrees(self):
        with tempfile.TemporaryDirectory() as work:
            cache = Path(work) / "cache"
            entry = cache_artifact(cache, PIN_ARTIFACT, b'{"a": 1}')
            entry["size"] = entry["size"] + 1
            pin_path = write_pin(work, [entry])
            result = pin_resolution.resolve_pin_verified_root(root=cache,
                                                              pin_path=pin_path)
            self.assertEqual(result["state"], pin_resolution.UNRESOLVED_DIGEST_MISMATCH)
            self.assertEqual(result["verified_paths"], [])
            self.assertIn("reason", result["mismatches"][0])

    def test_missing_artifact_is_unresolved(self):
        with tempfile.TemporaryDirectory() as work:
            cache = Path(work) / "cache"
            first = cache_artifact(cache, PIN_ARTIFACT, b'{"a": 1}')
            second = cache_artifact(Path(work) / "scratch", "governance/baseline-2.0.0.json",
                                    b'{"b": 1}')
            pin_path = write_pin(work, [first, second])
            result = pin_resolution.resolve_pin_verified_root(root=cache,
                                                              pin_path=pin_path)
            self.assertEqual(result["state"], pin_resolution.UNRESOLVED_ARTIFACT_MISSING)
            self.assertEqual(result["missing_artifacts"],
                             ["governance/baseline-2.0.0.json"])
            self.assertEqual(result["verified_paths"], [PIN_ARTIFACT])

    def test_absent_cache_is_unresolved(self):
        with tempfile.TemporaryDirectory() as work:
            entry = cache_artifact(Path(work) / "scratch", PIN_ARTIFACT, b'{"a": 1}')
            pin_path = write_pin(work, [entry])
            result = pin_resolution.resolve_pin_verified_root(
                root=Path(work) / "no-such-cache", pin_path=pin_path)
            self.assertEqual(result["state"], pin_resolution.UNRESOLVED_CACHE_ABSENT)
            self.assertEqual(result["verified_paths"], [])

    def test_unreadable_malformed_and_unexpected_schema_pins_are_named_states(self):
        with tempfile.TemporaryDirectory() as work:
            entry = cache_artifact(Path(work) / "scratch", PIN_ARTIFACT, b'{"a": 1}')
            broken = Path(work) / "broken.json"
            broken.write_text("{not json", encoding="utf-8")
            self.assertEqual(
                pin_resolution.resolve_pin_verified_root(
                    pin_path=broken)["state"],
                pin_resolution.UNRESOLVED_PIN_MALFORMED)
            wrong_schema = write_pin(work, [entry], schema="zarc.something-else/1")
            self.assertEqual(
                pin_resolution.resolve_pin_verified_root(
                    pin_path=wrong_schema)["state"],
                pin_resolution.UNRESOLVED_PIN_SCHEMA)
            no_revision = write_pin(work, [entry], revision=None)
            self.assertEqual(
                pin_resolution.resolve_pin_verified_root(
                    pin_path=no_revision)["state"],
                pin_resolution.UNRESOLVED_PIN_MALFORMED)
            no_artifacts = write_pin(work, [])
            self.assertEqual(
                pin_resolution.resolve_pin_verified_root(
                    pin_path=no_artifacts)["state"],
                pin_resolution.UNRESOLVED_PIN_MALFORMED)

    def test_environment_override_is_honoured(self):
        with tempfile.TemporaryDirectory() as work:
            missing = Path(work) / "override-absent.json"
            with mock.patch.dict(os.environ,
                                 {pin_resolution.CANDIDATE_PIN_ENVIRONMENT: str(missing)}):
                result = pin_resolution.resolve_pin_verified_root()
            self.assertEqual(result["state"], pin_resolution.UNRESOLVED_PIN_ABSENT)
            self.assertIn(pin_resolution.CANDIDATE_PIN_ENVIRONMENT, result["reason"])
            self.assertIn(str(missing), result["reason"])

    def test_repository_default_is_reported_as_a_state_not_raised(self):
        # The real record is absent on this branch and present once PR #1535
        # lands, so the assertion is that a state is named either way.
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(pin_resolution.CANDIDATE_PIN_ENVIRONMENT, None)
            result = pin_resolution.resolve_pin_verified_root()
        self.assertIn(result["state"],
                      (pin_resolution.RESOLVED,) + pin_resolution.UNRESOLVED_STATES)
        self.assertIsInstance(result["resolved"], bool)
        if result["state"] == pin_resolution.UNRESOLVED_PIN_ABSENT:
            self.assertIn(pin_resolution.CANDIDATE_PIN_PATH, result["reason"])

    def test_describe_pin_authority_reports_the_record_alone(self):
        with tempfile.TemporaryDirectory() as work:
            entry = cache_artifact(Path(work) / "scratch", PIN_ARTIFACT, b'{"a": 1}')
            pin_path = write_pin(work, [entry],
                                 digests={"examples/agent_catalog.yaml": "d" * 64})
            described = pin_resolution.describe_pin_authority(pin_path=pin_path)
            self.assertEqual(described["state"], pin_resolution.RESOLVED)
            self.assertEqual(described["revision"], PIN_REVISION)
            self.assertEqual(described["artifact_count"], 1)
            self.assertEqual(described["contract_digest_count"], 1)
            self.assertEqual(described["pin_status"], "CANDIDATE_NOT_AUTHORIZED")
            self.assertEqual(described["consumer_cutover"], "NOT_AUTHORIZED")
            # No checkout is read to describe the record.
            self.assertIsNone(described["cache_root"])

    def test_sibling_root_resolution_behaviour_is_unchanged(self):
        # D3 is additive: resolve_oaif_root keeps its own precedence and reasons.
        with tempfile.TemporaryDirectory() as work:
            path, reason = resolve_oaif_root(Path(work) / "no-such-oaif")
        self.assertIsNone(path)
        self.assertIn("absent", reason)
        self.assertIn("explicit", reason)


class ConsumerUnresolvedTests(unittest.TestCase):
    """The facade no longer degrades on an absent authority."""

    def test_absent_authority_is_unresolved_not_a_degraded_skip(self):
        with tempfile.TemporaryDirectory() as work:
            missing = Path(work) / "no-such-pin.json"
            with mock.patch.dict(os.environ,
                                 {pin_resolution.CANDIDATE_PIN_ENVIRONMENT: str(missing)}):
                consumer = OaifConsumer(root=Path(work) / "no-such-oaif")
                self.assertEqual(consumer.status, "UNRESOLVED")
                self.assertTrue(consumer.unresolved)
                self.assertEqual(consumer.resolution_status,
                                 pin_resolution.UNRESOLVED_PIN_ABSENT)
                result = consumer.negotiate_with_peer({"contract": "x", "revisions": []})
                record = result["record"]
                self.assertEqual(record["payload"]["status"], "UNRESOLVED")
                self.assertEqual(record["payload"]["resolution_status"],
                                 pin_resolution.UNRESOLVED_PIN_ABSENT)
                self.assertIsNotNone(record["payload"]["resolution_reason"])
                self.assertFalse(record["normative_admission"])
                self.assertFalse(record["qualified_consumer"])
                self.assertEqual(record["acceptance"], "NOT RUN")
                review = consumer.review()
                payload = review["record"]["payload"]
                self.assertEqual(payload["resolution_status"],
                                 pin_resolution.UNRESOLVED_PIN_ABSENT)
                authority = payload["authority_resolution"]
                self.assertEqual(authority["state"],
                                 pin_resolution.UNRESOLVED_PIN_ABSENT)
                self.assertEqual(authority["consumer_cutover"], "NOT_AUTHORIZED")
                self.assertIs(authority["contract_digests_verified"], False)
                self.assertEqual(authority["verified_artifact_count"], 0)
                self.assertIn("PR #1535", " ".join(payload["pending_prerequisites"]))
                self.assertEqual(review["record_sha256"],
                                 sha256_object(review["record"]))

    def test_a_resolved_authority_still_reports_the_surface_state(self):
        # Positive control: UNRESOLVED is not a constant, it tracks the pin.
        with tempfile.TemporaryDirectory() as work:
            cache = Path(work) / "cache"
            entry = cache_artifact(cache, PIN_ARTIFACT, b'{"a": 1}')
            pin_path = write_pin(work, [entry])
            with mock.patch.dict(os.environ,
                                 {pin_resolution.CANDIDATE_PIN_ENVIRONMENT: str(pin_path)}):
                consumer = OaifConsumer(root=cache)
            self.assertEqual(consumer.resolution_status, pin_resolution.RESOLVED)
            self.assertFalse(consumer.unresolved)
            # The DRAFT surface is a separate question and is still a refusal
            # here, because a synthetic cache is not a legacy checkout.
            self.assertEqual(consumer.status, "SKIPPED")
            self.assertIn("PR #1535", " ".join(
                consumer.review()["record"]["payload"]["pending_prerequisites"]))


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