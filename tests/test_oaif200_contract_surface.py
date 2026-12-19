# SPDX-License-Identifier: Apache-2.0
"""OAIF 2.0.0 candidate surface tests: the 2.0.0 counterpart of the retired E02
DRAFT surface assertions (read-only, in-process, no network, no installs).

Each class here replaces one of the legacy guarantee classes refused in
``tests/test_e02_oaif_contract_surface.py`` and exercises the same kind of
claim against real OAIF 2.0.0 artifacts:

* ``SurfaceProvenance200Tests`` replaces ``SurfaceProvenanceTests``,
* ``AdmissionVector200Tests`` replaces ``ObservationVectorTests``,
* ``StatefulObligation200Tests`` replaces ``StatefulVectorTests``,
* ``AdmissionNegotiation200Tests`` replaces ``NegotiatedAdmissionVectorTests``,
* ``ConsumerAgainstCandidate200Tests`` replaces ``ConsumerAgainstDraftProfileTests``.

Agreement with the candidate's own examples shows that ZARC reads the pinned
declaration consistently with the pinned revision that produced it. It is
illustrative semantic consistency only: no runtime conformance, interoperability,
hardware qualification, normative admission or consumer-cutover authority is
demonstrated, and the candidate's release gates still read
``normative_admission: NOT_APPROVED`` and ``consumer_cutover: NOT_AUTHORIZED``.
"""
import re
import unittest

from engineering.integration.oaif_candidate.capabilities import BLOCKED
from engineering.integration.oaif_candidate.capabilities import advertise
from engineering.integration.oaif_candidate.checkout import (
    CANDIDATE_MARKERS, artifact_set_entries, checkout_report, resolve_candidate_root,
    vector_index, verify_artifact_set,
)
from engineering.integration.oaif_candidate.contract import (
    MEMBER_KINDS, PROFILES, inspect_candidate, load_candidate_contract, validate_contract,
)
from engineering.integration.oaif_candidate.representation import (
    canonical_bytes, canonical_digest, canonical_length,
)

CANDIDATE_ROOT, CANDIDATE_REASON = resolve_candidate_root()
CANDIDATE = checkout_report(CANDIDATE_ROOT) if CANDIDATE_ROOT else None
VECTORS = vector_index()["vectors"]
TWIN_PATHS = {"examples/temperature.json", "examples/temperature.yaml"}

requires_candidate = unittest.skipUnless(
    CANDIDATE_ROOT is not None,
    "NOT_RUN: no OAIF 2.0.0 candidate checkout is reachable, so no digest below is reproduced. "
    f"Measured reason: {CANDIDATE_REASON}. A skipped test is not a passed test.")


def _document(relative_path):
    return load_candidate_contract(CANDIDATE_ROOT / relative_path)


def _by_path(path):
    return next(vector for vector in VECTORS if vector["path"] == path)


@requires_candidate
class SurfaceProvenance200Tests(unittest.TestCase):
    def test_candidate_checkout_provenance_and_digests(self):
        artifact = CANDIDATE["artifact_set"]
        self.assertEqual(artifact["files_expected"], 44)
        self.assertEqual(artifact["verdict"], "ARTIFACT_SET_MATCHES")
        self.assertEqual(artifact["files_verified"], artifact["files_expected"])
        self.assertEqual(artifact["mismatches"], [])
        self.assertTrue(re.fullmatch(r"[a-f0-9]{64}", artifact["artifact_set_aggregate_sha256"]))
        for marker in CANDIDATE_MARKERS:
            self.assertTrue((CANDIDATE_ROOT / marker).is_file(), marker)

    def test_candidate_provenance_never_claims_authority(self):
        self.assertEqual(CANDIDATE["status"], "CANDIDATE_PRESENT_NOT_AUTHORIZED")
        self.assertIs(CANDIDATE["normative_admission"], False)
        self.assertIs(CANDIDATE["consumer_cutover"], False)
        gates = CANDIDATE["gates"]["gates"]
        self.assertEqual(gates["normative_admission"], "NOT_APPROVED")
        self.assertEqual(gates["consumer_cutover"], "NOT_AUTHORIZED")
        self.assertEqual(gates["release_authorization"], "NOT_GRANTED")
        self.assertEqual(gates["independent_review"], "NOT_RUN")
        self.assertEqual(gates["rights_clearance"], "NOT_RECORDED")
        self.assertEqual(CANDIDATE["gates"]["release_status"], "FROZEN_REVIEW_CANDIDATE")

    def test_all_fifteen_contract_vectors_are_present_and_loaded(self):
        self.assertEqual(len(VECTORS), 15)
        kinds = {kind for vector in VECTORS for kind in vector["kinds"]}
        profiles = {profile for vector in VECTORS for profile in vector["profiles"]}
        self.assertEqual(kinds, set(MEMBER_KINDS))
        self.assertEqual(profiles, set(PROFILES))
        for vector in VECTORS:
            with self.subTest(path=vector["path"]):
                document = _document(vector["path"])
                self.assertEqual(document["id"], vector["id"])
                self.assertEqual(document["version"], vector["version"])
                self.assertEqual(inspect_candidate(document)["status"], "VALID_CANDIDATE",
                                 vector["path"])
                declared = {member["kind"] for member in document["members"].values()}
                self.assertEqual(declared, set(vector["kinds"]))
                self.assertEqual(sorted(document.get("profiles", [])), vector["profiles"])


@requires_candidate
class AdmissionVector200Tests(unittest.TestCase):
    def test_digests_reproduce_from_the_pinned_checkout(self):
        for vector in VECTORS:
            with self.subTest(path=vector["path"]):
                document = _document(vector["path"])
                self.assertEqual(canonical_digest(document), vector["digest"])
                self.assertEqual(canonical_length(document), vector["canonical_bytes"])
                self.assertTrue(re.fullmatch(r"[a-f0-9]{64}", vector["digest"]))

    def test_yaml_and_json_twins_digest_identically(self):
        twin = sorted(path for path in TWIN_PATHS)
        documents = [_document(path) for path in twin]
        digests = {canonical_digest(document) for document in documents}
        self.assertEqual(len(digests), 1, f"controlled YAML and JSON disagree: {digests}")
        self.assertEqual(digests.pop(), _by_path("examples/temperature.json")["digest"])
        self.assertEqual(digests, set())

    def test_wire_observation_is_the_pinned_plan_bearing_contract(self):
        document = _document("examples/bindings/observation.yaml")
        self.assertEqual(canonical_digest(document),
                         "4964737d97b5caaec665d6aae0b31da6e8339c22a0d124573c8409649ed23225")
        plans = sorted(path.name for path in (CANDIDATE_ROOT / "examples" / "bindings").iterdir()
                       if path.name.endswith(".plan.json"))
        self.assertEqual(plans, ["observation.protobuf.plan.json"],
                         "the plan-bearing example the pin relies on is gone")


@requires_candidate
class StatefulObligation200Tests(unittest.TestCase):
    """State is a facet in 2.0.0, so the obligation is read from facets.state."""

    def test_stateful_and_stateless_declarations_are_distinguishable(self):
        stateful = _document("examples/stateful_config.yaml")
        self.assertIn("stateful", stateful["profiles"])
        self.assertEqual(stateful["facets"]["state"]["mode"], "stateful")
        state = stateful["facets"]["state"]
        self.assertIn(state["initial"], state["states"])
        self.assertIn("persistence", state)
        self.assertIn("recovery", state)

    def test_state_is_never_a_member_kind(self):
        for vector in VECTORS:
            document = _document(vector["path"])
            for name, member in document["members"].items():
                self.assertNotIn(member["kind"], ("state", "stateful", "stateless"),
                                 f"{vector['path']}:{name} reads state as a member kind")
        with self.assertRaises(Exception) as refused:
            validate_contract({"format": "oaif/2.0.0", "id": "org.example.state",
                               "version": "1.0.0", "description": "refusal probe",
                               "members": {"thing": {"kind": "state", "type": "uint8"}}})
        self.assertIn("closed set", str(refused.exception))

    def test_streaming_profile_requires_a_stream_member(self):
        document = _document("examples/embedded_speed.yaml")
        self.assertIn("streaming", document["profiles"])
        self.assertTrue(any(member["kind"] == "stream" for member in document["members"].values()))
        stripped = {"format": "oaif/2.0.0", "id": "org.example.streamless", "version": "1.0.0",
                    "description": "streaming without a stream member", "profiles": ["streaming"],
                    "facets": {"delivery": {"reliability": "reliable", "ordering": "per_source",
                                            "queue_depth": 8, "history": 0, "overflow": "reject",
                                            "deduplication": "none"}},
                    "members": {"tick": {"kind": "event", "type": "uint8"}}}
        with self.assertRaises(Exception) as refused:
            validate_contract(stripped)
        self.assertIn("requires a stream member", str(refused.exception))

    def test_clock_and_sequence_obligations_stay_zarc_authority(self):
        # The retired DRAFT clock-quality and record-sequence vectors have no 2.0.0
        # equivalent, so the replacement coverage is the obligation record itself:
        # timing is declared against a named clock domain and refused if inconsistent.
        document = _document("examples/robot_observation.yaml")
        timing = document["facets"]["timing"]
        self.assertIn(timing["clock"]["kind"], ("monotonic", "utc", "simulation", "external"))
        self.assertTrue(timing["clock"]["id"])
        self.assertNotEqual(document["facets"].get("state", {}).get("mode"), "stateful")


@requires_candidate
class AdmissionNegotiation200Tests(unittest.TestCase):
    def test_admission_refuses_a_provider_missing_a_required_member(self):
        document = _document("examples/stateful_config.yaml")
        required = [name for name, member in document["members"].items()
                    if member.get("availability", "required") == "required"]
        self.assertTrue(required)
        outcome = advertise(document, [name for name in document["members"] if name != required[0]])
        self.assertEqual(outcome["status"], BLOCKED)
        self.assertEqual(outcome["blocked_required_members"], [required[0]])
        self.assertIs(outcome["partial_conformance"], False)
        self.assertEqual(outcome["conformance_claim"], "NONE")

    def test_full_support_still_refuses_a_conformance_claim(self):
        document = _document("examples/temperature.json")
        outcome = advertise(document, sorted(document["members"]))
        self.assertEqual(outcome["status"], "SUPPORTED_DECLARATION")
        self.assertEqual(outcome["runtime_conformance"], "NOT_ASSESSED")
        self.assertEqual(outcome["release_eligibility"], "BLOCKED")
        self.assertIs(outcome["partial_conformance"], False)

    def test_unknown_member_claim_is_refused_not_dropped(self):
        document = _document("examples/temperature.json")
        outcome = advertise(document, sorted(document["members"]) + ["not_declared"])
        self.assertEqual(outcome["status"], "INVALID_MEMBER_DECLARATION")
        self.assertEqual(outcome["unknown_members"], ["not_declared"])
        self.assertEqual(outcome["conformance_claim"], "NONE")

    def test_digest_pinned_admission_context_matches_the_loaded_contract(self):
        document = _document("examples/temperature.json")
        registry = {(document["id"], document["version"]): canonical_digest(document)}
        digest = registry[(document["id"], document["version"])]
        self.assertEqual(digest, _by_path("examples/temperature.json")["digest"])
        # A stale revision claim is a different identity, never a tolerated match.
        self.assertNotEqual(canonical_digest({**document, "version": "2.0.0"}), digest)


@requires_candidate
class ConsumerAgainstCandidate200Tests(unittest.TestCase):
    def test_consumer_reads_the_candidate_digest_and_never_infers_status(self):
        document = _document("examples/temperature.json")
        self.assertEqual(document["id"], "org.example.cabin_temperature")
        record = inspect_candidate(document)
        self.assertEqual(record["status"], "VALID_CANDIDATE")
        self.assertEqual(record["release_eligibility"], "BLOCKED")
        self.assertEqual(record["qualification"], "NOT_ASSESSED_BY_REFERENCE_TOOL")
        self.assertEqual(record["runtime_conformance"], "NOT_ASSESSED")
        self.assertIs(record["normative_admission"], False)
        self.assertEqual(record["consumer_cutover"], "NOT_AUTHORIZED")

    def test_artifact_set_verification_refuses_a_changed_byte(self):
        pinned = next(entry for entry in artifact_set_entries()["files"]
                      if entry["path"] == "examples/temperature.json")
        tampered = dict(pinned, sha256="0" * 64)
        entries = {"files": [tampered]}
        verdict = verify_artifact_set(CANDIDATE_ROOT, entries)
        self.assertEqual(verdict["verdict"], "ARTIFACT_SET_DIFFERS")
        self.assertEqual(verdict["mismatches"][0]["path"], "examples/temperature.json")

    def test_canonical_bytes_are_the_single_zarc_implementation(self):
        from engineering.local_exchange import serialization

        self.assertIs(canonical_bytes, serialization.canonical_bytes)


if __name__ == "__main__":
    unittest.main()
