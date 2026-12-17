# SPDX-License-Identifier: Apache-2.0
"""Integration tests for the E02 draft OAIF consumer against the sibling OAIF
checkout's DRAFT contracts and review vectors (read-only, in-process).

These tests consume the OAIF review vectors and schema digests directly from
the sibling checkout resolved through ``OAIF_ROOT`` (default candidates
``../OAIF`` then ``../../OAIF`` relative to the repository root).
When the checkout is absent every test SKIPs with an explicit reason; nothing
is fabricated and no network or install is used. Agreement with OAIF review
vectors demonstrates illustrative semantic consistency only, not independent
organizational review, normative admission or qualified-consumer status.
"""
import hashlib
import json
import re
import unittest
from pathlib import Path

from engineering.integration.oaif_consumer import OaifConsumer
from engineering.integration.oaif_consumer.contracts import (
    ENVELOPE_CONTRACT, OBSERVATION_CONTRACT, resolve_oaif_root,
)
from engineering.integration.oaif_consumer import lifecycle, negotiation
from engineering.integration.oaif_consumer.observation import (
    admit_envelope, admit_observation,
)

OAIF_ROOT, OAIF_REASON = resolve_oaif_root()
requires_oaif = unittest.skipUnless(
    OAIF_ROOT is not None, f"OAIF sibling checkout unavailable: {OAIF_REASON}")


def _vectors(name):
    return json.loads((OAIF_ROOT / "test-vectors" / name).read_text(encoding="utf-8"))


@requires_oaif
class SurfaceProvenanceTests(unittest.TestCase):
    def test_surface_available_with_digests(self):
        consumer = OaifConsumer()
        surface = consumer.surface
        self.assertEqual(surface["status"], "AVAILABLE")
        # Git may use SHA-1 (40 hex) or SHA-256 (64 hex) object names.
        self.assertTrue(re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})",
                                     surface["oaif_commit"]),
                        f"unexpected oaif_commit: {surface['oaif_commit']!r}")
        for contract, files in surface["contracts"].items():
            for role, described in files.items():
                self.assertTrue(described["exists"], f"{contract}:{role}")
                self.assertTrue(re.fullmatch(r"[a-f0-9]{64}", described["sha256"]))
        self.assertEqual(surface["contracts"][OBSERVATION_CONTRACT]["vectors"]["vector_count"], 38)
        self.assertEqual(surface["contracts"][ENVELOPE_CONTRACT]["vectors"]["vector_count"], 10)
        self.assertEqual(surface["contracts"]["draft.oaif.negotiated-admission/1"]["vectors"]["vector_count"], 5)
        self.assertEqual(surface["stateful"]["status"], "AVAILABLE")
        ids = {entry["id"] for entry in surface["registry_entries"]}
        self.assertIn(OBSERVATION_CONTRACT, ids)
        self.assertIn(ENVELOPE_CONTRACT, ids)

    def test_review_report_is_marked_draft(self):
        review = OaifConsumer().review()
        record = review["record"]
        self.assertEqual(record["schema"], "zarc.oaif-draft-consumer-report/1")
        self.assertIs(record["normative_admission"], False)
        self.assertIs(record["qualified_consumer"], False)
        self.assertEqual(record["acceptance"], "NOT RUN")
        self.assertEqual(record["network"], "NOT_USED")
        self.assertIn("PENDING", record["normative_approval"])
        self.assertTrue(record["payload"]["endpoint_declared"])
        self.assertEqual(record["payload"]["candidate_comparison"]["status"], "COMPARED")


@requires_oaif
class ObservationVectorTests(unittest.TestCase):
    def test_observation_vectors_agree(self):
        fixture = _vectors("draft-observation-v1.json")
        checked = 0
        for vector in fixture["vectors"]:
            self.assertEqual(admit_observation(vector["record"]), vector["expected"],
                             vector["id"])
            checked += 1
        self.assertEqual(checked, 38)

    def test_envelope_vectors_agree(self):
        fixture = _vectors("draft-observation-envelope-v1.json")
        checked = 0
        for vector in fixture["vectors"]:
            self.assertEqual(admit_envelope(vector["record"]), vector["expected"],
                             vector["id"])
            checked += 1
        self.assertEqual(checked, 10)


@requires_oaif
class StatefulVectorTests(unittest.TestCase):
    def test_clock_quality_vectors_agree(self):
        fixture = _vectors("draft-stateful-v1.json")
        for vector in fixture["clock"]:
            domain, epoch, local, reference, base, source, drift, accuracy, holdover = vector["anchor"]
            clock = lifecycle.new_anchor(domain, epoch, local, reference, base,
                                         source, drift, accuracy, holdover)
            for step in vector["steps"]:
                clock, outcome = lifecycle.project_reading(
                    clock, step["input"][0],
                    *(step["input"][1:2]))
                quality, timestamp, uncertainty = outcome
                self.assertEqual([quality, timestamp, uncertainty], step["expected"],
                                 vector["id"])

    def test_record_sequence_vectors_agree(self):
        fixture = _vectors("draft-stateful-v1.json")
        base = _vectors("draft-observation-v1.json")["vectors"][0]["record"]
        for vector in fixture["sequence"]:
            scope = lifecycle.begin_scope(base["producer"], base["epoch"],
                                          base["clock_domain"])
            for step in vector["steps"]:
                scope, status = lifecycle.observe_sequence(scope, {**base, **step["changes"]})
                self.assertEqual(status, step["expected"], vector["id"])

    def test_service_lifecycle_vectors_agree(self):
        fixture = _vectors("draft-stateful-v1.json")
        for vector in fixture["service"]:
            states = lifecycle.service_registry(vector["dependencies"])
            for step in vector["steps"]:
                service, target, preconditions, elapsed, deadline = step["input"]
                states, status = lifecycle.transition(
                    vector["dependencies"], states, service, target,
                    preconditions, elapsed, deadline)
                self.assertEqual(status, step["expected"], vector["id"])
                self.assertEqual(states, step["states"], vector["id"])

    def test_compatibility_vectors_agree(self):
        fixture = _vectors("draft-stateful-v1.json")
        for vector in fixture["compatibility"]:
            status, selection = negotiation.negotiate_compatibility(vector["left"],
                                                                    vector["right"])
            expected = vector["expected"]
            if expected[0] == "OK":
                self.assertEqual(status, "OK", vector["id"])
                self.assertEqual(selection, expected[1], vector["id"])
            else:
                self.assertEqual(status, expected[0], vector["id"])
                self.assertIsNone(selection, vector["id"])


@requires_oaif
class NegotiatedAdmissionVectorTests(unittest.TestCase):
    def test_vectors_agree(self):
        fixture = _vectors("draft-negotiated-admission-v1.json")
        for vector in fixture["vectors"]:
            registry = {(vector["left"]["contract"], "1.0.0"): fixture["digest"]}
            status, context = negotiation.negotiate_admission(vector["left"],
                                                              vector["right"], registry)
            self.assertEqual(status, vector["expected"], vector["id"])
            if context is not None:
                self.assertEqual(context.revision, "1.0.0")
                self.assertEqual(context.representation, "parsed-json")

    def test_registry_bound_admission(self):
        digest = hashlib.sha256((OAIF_ROOT / "specifications" /
                                 "draft-observation-envelope-profile.md").read_bytes()).hexdigest()
        row = {"revision": "1.0.0", "digest": digest,
               "representations": ["parsed-json"], "offered": [], "required": []}
        endpoint = {"contract": ENVELOPE_CONTRACT, "revisions": [row]}
        registry = {(ENVELOPE_CONTRACT, "1.0.0"): digest}
        status, context = negotiation.negotiate_admission(endpoint, endpoint, registry)
        self.assertEqual(status, "OK")
        record = _vectors("draft-observation-envelope-v1.json")["vectors"][0]["record"]
        self.assertEqual(negotiation.admit_with_context(context, record, registry), "OK")
        self.assertEqual(negotiation.admit_with_context(
            context, dict(record, revision="2.0.0"), registry), "INVALID")
        self.assertEqual(negotiation.admit_with_context(context, record, {}),
                         "INCOMPATIBLE")


@requires_oaif
class CandidateComparisonTests(unittest.TestCase):
    def test_mit_candidate_compared_read_only(self):
        comparison = OaifConsumer().compare_candidate()
        self.assertEqual(comparison["status"], "COMPARED")
        self.assertEqual(comparison["candidate_version"], "0.1.0-candidate.1")
        self.assertEqual(comparison["candidate_status"], "REVIEW_CANDIDATE")
        self.assertIs(comparison["candidate_normative_admission"], False)
        self.assertTrue(all(entry["license"] == "MIT"
                            for entry in comparison["contracts"]))
        self.assertTrue(all(entry["delivery_digest_matches"]
                            for entry in comparison["contracts"]))
        self.assertIn("NEITHER_CARRIES_NORMATIVE_ADMISSION",
                      comparison["relationship"])
        self.assertIn("PENDING", comparison["normative_approval"])
        self.assertIn(OBSERVATION_CONTRACT, comparison["draft_surface_contracts"])


@requires_oaif
class ConsumerAgainstDraftProfileTests(unittest.TestCase):
    def test_consumer_negotiates_against_its_own_draft_surface(self):
        consumer = OaifConsumer()
        endpoint, reason = consumer.declare_endpoint()
        self.assertIsNone(reason)
        # A peer declaring the same schema digest and representation negotiates OK.
        status = consumer.negotiate_with_peer(endpoint)["record"]["payload"]["status"]
        self.assertEqual(status, "OK")
        # A peer with a mismatched digest is INCOMPATIBLE, never fabricated OK.
        mismatched = {"contract": endpoint["contract"], "revisions": [{
            "revision": "1.0.0", "digest": "f" * 64,
            "representations": ["parsed-json"], "offered": [], "required": []}]}
        self.assertEqual(
            consumer.negotiate_with_peer(mismatched)["record"]["payload"]["status"],
            "INCOMPATIBLE")


if __name__ == "__main__":
    unittest.main()