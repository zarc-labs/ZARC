# SPDX-License-Identifier: Apache-2.0
"""OAIF 2.0.0 candidate surface tests: the 2.0.0 counterpart of the retired E02
DRAFT surface assertions (read-only, in-process, no network, no installs, no checkout).

Each class here replaces one of the legacy guarantee classes refused in
``tests/test_e02_oaif_contract_surface.py`` and exercises the same kind of
claim against real OAIF 2.0.0 artifacts:

* ``SurfaceProvenance200Tests`` replaces ``SurfaceProvenanceTests``,
* ``AdmissionVector200Tests`` replaces ``ObservationVectorTests``,
* ``StatefulObligation200Tests`` replaces ``StatefulVectorTests``,
* ``AdmissionNegotiation200Tests`` replaces ``NegotiatedAdmissionVectorTests``,
* ``ConsumerAgainstCandidate200Tests`` replaces ``ConsumerAgainstDraftProfileTests``.

What the artifacts are, and why it matters
------------------------------------------
Everything below is measured against the bytes committed in
``src/engineering/integration/oaif_candidate/vectors/oaif200-candidate/``, vendored
verbatim from OAIF ``932cdee7d47ff94adbf844ca27daca90bb932a30`` by
``python -m engineering.tooling.verification.oaif200_pin_vectors --write``. Not one of
these tests asks for a sibling checkout, because a checkout is mutable: the sibling in
this workspace sits at ``0a8e1cdb108b6a89eef13372de7278141ea7b12d`` and drifts from the
pin in 7 of 44 paths, so a checkout-dependent assertion reports upstream movement as a
ZARC failure and cannot run in ZARC's CI at all. The vendored tree is reproducible, and
`resolve_candidate_root` survives only as the optional cross-check at the end of this
file.

Agreement with the candidate's own examples shows that ZARC reads the pinned
declaration consistently with the pinned revision that produced it. It is illustrative
semantic consistency only: no runtime conformance, interoperability, hardware
qualification, normative admission or consumer-cutover authority is demonstrated, and the
candidate's release gates at that revision read ``normative_admission: NOT_APPROVED`` and
``consumer_cutover: NOT_AUTHORIZED``.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import unittest

from engineering.integration.oaif_candidate import checkout as checkout_module
from engineering.integration.oaif_candidate.capabilities import BLOCKED
from engineering.integration.oaif_candidate.capabilities import advertise
from engineering.integration.oaif_candidate.checkout import (
    CANDIDATE_COMMIT, CANDIDATE_MARKERS, VENDOR_MANIFEST, VENDORED_RELEASE_GATES,
    VENDORED_ROOT, artifact_set_entries, classify_checkout, read_release_gates,
    resolve_candidate_root, vendor_manifest, vendored_report, vector_index,
    verify_artifact_set,
)
from engineering.integration.oaif_candidate.contract import (
    MEMBER_KINDS, PROFILES, inspect_candidate, load_candidate_contract, validate_contract,
)
from engineering.integration.oaif_candidate.pin import ARTIFACT_SET_AGGREGATE
from engineering.integration.oaif_candidate.representation import (
    canonical_bytes, canonical_digest, canonical_length,
)

VECTORS = vector_index()["vectors"]
TWIN_PATHS = {"examples/temperature.json", "examples/temperature.yaml"}
PROMOTED_ROOT_ENVIRONMENT = "OAIF_CANDIDATE_ROOT"
LEGACY_ROOT_ENVIRONMENT = "OAIF_ROOT"

# The authoritative per-contract digests, produced by running OAIF's own
# ``oaif.contract.digest()`` at the frozen revision 932cdee7d47ff94adbf844ca27daca90bb932a30.
# They are written here independently of vectors/oaif200-vector-index.json so that a change
# to the committed index cannot quietly redefine what "correct" means.
AUTHORITATIVE_CONTRACT_DIGESTS = {
    "examples/adaptive_provider.yaml": ("org.example.synthetic_adaptive",
                                        "9d84ef1d0d7418faf2f0026f938236ada83ff08a385ab4f22dd63dd8470762b4"),
    "examples/agent_catalog.yaml": ("org.example.agent_catalog",
                                    "1341e6eef21db3c74463586f03fdf372c18947f1787a5178dc7359aa22adac66"),
    "examples/ai_perception.yaml": ("org.example.synthetic_detection",
                                    "c3b60578bdddcf7da0d78b103b3d6fec3f0f99947e339de5d98f3a7cf5cb0dd4"),
    "examples/bindings/observation.yaml": ("org.example.wire_observation",
                                           "4964737d97b5caaec665d6aae0b31da6e8339c22a0d124573c8409649ed23225"),
    "examples/embedded_speed.yaml": ("org.example.bench_wheel_speed",
                                     "b52e6c7563361118fbf346f2c8326c93e4cb4848a75152fe530dbae7aec8aefc"),
    "examples/external_observation.yaml": ("org.example.external_observation",
                                           "f5754a2cdfb2caf75f5eeeace854ac036549872101019ce6d9c361839a25498b"),
    "examples/fleet_events.yaml": ("org.example.fleet_events",
                                   "997a402658ba4638b05189a1cb9d7af2a899a306e76a49fce9575d89b03dec14"),
    "examples/iot_offline.yaml": ("org.example.offline_sensor",
                                  "3cc736b8ab98c726d1609f4de62d0b73f1386f2d3eb0c0c72332ddbfec56c65d"),
    "examples/robot_observation.yaml": ("org.example.robot_pose",
                                        "3bd714a6220d11819213f5b064b2c61e7536a2545529f71aaf83895869f23709"),
    "examples/safety_observation.yaml": ("org.example.safety_review",
                                         "da7a7eb6802e4b9a7361186c78b9770da54517ab76fa614ed3e92e0c34fb3649"),
    "examples/simulator.yaml": ("org.example.simulation_job",
                                "8d246962eff7947e599a64bc81fea9766bf73101daf45e2a98cda7c6fcc6ca9a"),
    "examples/stateful_config.yaml": ("org.example.configuration",
                                      "3347eae922d5b173f3507db27cded670fb70e39ae27500cdf06d2d4b9158a6a1"),
    "examples/structured_data.yaml": ("org.example.structured_data",
                                      "7044d9989d2245357867628d2d27ba8e60e908d46bda30290adb78025d167848"),
    "examples/temperature.json": ("org.example.cabin_temperature",
                                  "aa8a6ea7aef95749215713ea8e322f894f0a59082eae647356cb52f6d09fad03"),
    "examples/temperature.yaml": ("org.example.cabin_temperature",
                                  "aa8a6ea7aef95749215713ea8e322f894f0a59082eae647356cb52f6d09fad03"),
}


def _document(relative_path):
    return load_candidate_contract(VENDORED_ROOT / relative_path)


def _by_path(path):
    return next(vector for vector in VECTORS if vector["path"] == path)


class SurfaceProvenance200Tests(unittest.TestCase):
    """The provenance of the candidate is now a committed fact, not a filesystem guess."""

    def test_candidate_checkout_provenance_and_digests(self):
        report = vendored_report()
        artifact = report["artifact_set"]
        self.assertEqual(artifact["files_expected"], 44)
        self.assertEqual(artifact["files_verified"], 44)
        self.assertEqual(artifact["mismatches"], [],
                         f"vendored bytes drift from the pin: {artifact['mismatches']}")
        self.assertEqual(artifact["verdict"], "ARTIFACT_SET_MATCHES")
        self.assertEqual(artifact["artifact_set_aggregate_sha256"], ARTIFACT_SET_AGGREGATE)
        self.assertEqual(report["revision"], CANDIDATE_COMMIT)
        self.assertEqual(report["status"], "VENDORED_CANDIDATE_BYTES_NOT_AUTHORIZED")
        for marker in CANDIDATE_MARKERS:
            if marker == "specification/core.md":
                # The vendored set is schemas/ plus examples/, so the specification tree
                # is intentionally absent; saying so beats widening the assertion.
                self.assertFalse((VENDORED_ROOT / marker).exists())
                continue
            self.assertTrue((VENDORED_ROOT / marker).is_file(), marker)

    def test_every_pinned_file_reproduces_sha256_bytes_and_git_blob(self):
        pinned = sorted(artifact_set_entries()["files"], key=lambda entry: entry["path"])
        self.assertEqual(len(pinned), 44, "the artifact set must be measured, not assumed")
        for entry in pinned:
            target = VENDORED_ROOT / entry["path"]
            with self.subTest(path=entry["path"]):
                self.assertTrue(target.is_file(), f"{entry['path']} was never vendored")
                data = target.read_bytes()
                self.assertEqual(len(data), entry["bytes"])
                self.assertEqual(hashlib.sha256(data).hexdigest(), entry["sha256"])
                self.assertEqual(hashlib.sha1(b"blob %d\0" % len(data) + data,
                                              usedforsecurity=False).hexdigest(),
                                 entry["git_blob"])

    def test_vendor_manifest_proves_the_vendored_origin(self):
        manifest = vendor_manifest()
        self.assertEqual(manifest["origin_repository"], "zarc-labs/OAIF")
        self.assertEqual(manifest["origin_commit"], CANDIDATE_COMMIT)
        self.assertEqual(manifest["file_count"], 44)
        self.assertEqual(len(manifest["files"]), 44)
        self.assertEqual(manifest["aggregate_sha256"], ARTIFACT_SET_AGGREGATE)
        self.assertIs(manifest["claims"]["normative_admission"], False)
        self.assertIs(manifest["claims"]["consumer_cutover_authorized"], False)
        self.assertEqual(manifest["claims"]["product_acceptance"], "NOT RUN")
        # A record of where the bytes came from is worthless if it can point anywhere.
        self.assertIn("git show", manifest["extraction_method"])
        recorded = {entry["path"] for entry in manifest["files"]}
        self.assertEqual(recorded, {entry["path"] for entry in artifact_set_entries()["files"]})

    def test_candidate_provenance_never_claims_authority(self):
        report = vendored_report()
        self.assertIs(report["normative_admission"], False)
        self.assertIs(report["consumer_cutover"], False)
        gates = report["gates"]["gates"]
        self.assertEqual(gates["normative_admission"], "NOT_APPROVED")
        self.assertEqual(gates["consumer_cutover"], "NOT_AUTHORIZED")
        self.assertEqual(gates["release_authorization"], "NOT_GRANTED")
        self.assertEqual(gates["independent_review"], "NOT_RUN")
        self.assertEqual(gates["rights_clearance"], "NOT_RECORDED")
        self.assertEqual(report["gates"]["release_status"], "FROZEN_REVIEW_CANDIDATE")
        self.assertEqual(report["gates"]["format"], "oaif.release-gates/2")
        self.assertEqual(report["gates"]["candidate_version"], "2.0.0")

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

    def test_verification_names_the_tampered_file(self):
        """Negative control: a one-byte edit must be attributable to exactly one path."""
        with tempfile.TemporaryDirectory() as tmp:
            mirror = Path(tmp) / "candidate"
            shutil.copytree(VENDORED_ROOT, mirror)
            victim = mirror / "examples" / "temperature.json"
            victim.write_bytes(victim.read_bytes().replace(b"float32", b"uint32"))
            self.assertTrue(victim.is_file())
            verdict = verify_artifact_set(mirror)
            self.assertEqual(verdict["verdict"], "ARTIFACT_SET_DIFFERS")
            self.assertEqual([entry["path"] for entry in verdict["mismatches"]],
                             ["examples/temperature.json"],
                             f"a single edit must not implicate other paths: {verdict['mismatches']}")
            self.assertIn("sha256", verdict["mismatches"][0]["issue"])
            self.assertIn("git_blob", verdict["mismatches"][0]["issue"])
            self.assertNotEqual(verdict["artifact_set_aggregate_sha256"], ARTIFACT_SET_AGGREGATE)
            # And the untouched mirror still verifies, proving the refusal came from the
            # edit rather than from the temporary directory itself.
            self.assertEqual(verify_artifact_set(VENDORED_ROOT)["verdict"],
                             "ARTIFACT_SET_MATCHES")

    def test_missing_pinned_path_is_reported_and_leaves_the_aggregate_undefined(self):
        with tempfile.TemporaryDirectory() as tmp:
            mirror = Path(tmp) / "candidate"
            shutil.copytree(VENDORED_ROOT, mirror)
            (mirror / "schemas" / "value.schema.json").unlink()
            verdict = verify_artifact_set(mirror)
            self.assertEqual(verdict["verdict"], "ARTIFACT_SET_DIFFERS")
            self.assertEqual(verdict["mismatches"],
                             [{"path": "schemas/value.schema.json", "issue": "missing"}])
            self.assertIsNone(verdict["artifact_set_aggregate_sha256"])
            self.assertIn("1 of 44 pinned paths are absent",
                          verdict["aggregate_undefined_because"])


class AdmissionVector200Tests(unittest.TestCase):
    def test_digests_reproduce_from_the_pinned_bytes(self):
        self.assertEqual(len(VECTORS), 15)
        for vector in VECTORS:
            with self.subTest(path=vector["path"]):
                document = _document(vector["path"])
                self.assertEqual(canonical_digest(document), vector["digest"])
                self.assertEqual(canonical_length(document), vector["canonical_bytes"])
                self.assertTrue(re.fullmatch(r"[a-f0-9]{64}", vector["digest"]))
                # The index records the size of the source too, so an incomplete vendored
                # copy cannot pass by digesting a truncated document it failed to load.
                raw = (VENDORED_ROOT / vector["path"]).read_bytes()
                self.assertEqual(len(raw), vector["source_bytes"])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),
                                 vector["canonical_sha256_of_source"])

    def test_digests_equal_the_authoritative_upstream_values(self):
        """Compared with OAIF's own digest(), not with a ZARC restatement of it."""
        self.assertEqual(len(AUTHORITATIVE_CONTRACT_DIGESTS), 15)
        self.assertEqual({path for path, (contract, _digest)
                          in AUTHORITATIVE_CONTRACT_DIGESTS.items()},
                         {vector["path"] for vector in VECTORS})
        diverging = []
        for path, (contract_id, digest) in sorted(AUTHORITATIVE_CONTRACT_DIGESTS.items()):
            document = _document(path)
            with self.subTest(path=path):
                if document["id"] != contract_id:
                    diverging.append(f"{path}: id {document['id']} != {contract_id}")
                computed = canonical_digest(document)
                if computed != digest:
                    diverging.append(f"{path}: digest {computed} != {digest}")
                if _by_path(path)["digest"] != digest:
                    diverging.append(f"{path}: committed index {_by_path(path)['digest']} "
                                     f"!= {digest}")
        self.assertEqual(diverging, [], "15/15 must reproduce; divergences: " + "; ".join(diverging))

    def test_yaml_and_json_twins_digest_identically(self):
        twin = sorted(TWIN_PATHS)
        documents = [_document(path) for path in twin]
        digests = {canonical_digest(document) for document in documents}
        self.assertEqual(len(digests), 1, f"controlled YAML and JSON disagree: {digests}")
        self.assertEqual(digests.pop(), _by_path("examples/temperature.json")["digest"])
        self.assertEqual(digests, set())

    def test_wire_observation_is_the_pinned_plan_bearing_contract(self):
        document = _document("examples/bindings/observation.yaml")
        self.assertEqual(canonical_digest(document),
                         "4964737d97b5caaec665d6aae0b31da6e8339c22a0d124573c8409649ed23225")
        plans = sorted(path.name for path in (VENDORED_ROOT / "examples" / "bindings").iterdir()
                       if path.name.endswith(".plan.json"))
        self.assertEqual(plans, ["observation.protobuf.plan.json"],
                         "the plan-bearing example the pin relies on is gone")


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
        verdict = verify_artifact_set(VENDORED_ROOT, {"files": [tampered]})
        self.assertEqual(verdict["verdict"], "ARTIFACT_SET_DIFFERS")
        self.assertEqual(verdict["mismatches"][0]["path"], "examples/temperature.json")

    def test_canonical_bytes_are_the_single_zarc_implementation(self):
        from engineering.local_exchange import serialization

        self.assertIs(canonical_bytes, serialization.canonical_bytes)

    def test_the_vendored_tree_is_not_mistaken_for_a_checkout(self):
        """Provenance is honest: a partial artifact set is incomplete, not a candidate."""
        self.assertEqual(classify_checkout(VENDORED_ROOT)["layout"], "incomplete")
        self.assertTrue(VENDORED_RELEASE_GATES.is_file())
        self.assertTrue(VENDOR_MANIFEST.is_file())
        self.assertEqual(read_release_gates(VENDORED_ROOT)["release_status"],
                         "FROZEN_REVIEW_CANDIDATE")

    def test_no_assertion_above_depends_on_a_sibling_checkout(self):
        """The suite must pass on a clean clone with no OAIF anywhere on the machine."""
        with tempfile.TemporaryDirectory() as tmp:
            root, reason = resolve_candidate_root(root=Path(tmp) / "absent")
            self.assertIsNone(root, f"an explicit non-checkout directory resolved as a "
                                    f"candidate: {root}")
            self.assertIn("not in the 2.0.0 candidate layout", reason)
        # With every default suppressed, the resolver reports "no candidate source
        # configured" while the committed bytes still verify end to end.
        hold = {name: os.environ.pop(name, None)
                for name in (PROMOTED_ROOT_ENVIRONMENT, LEGACY_ROOT_ENVIRONMENT)}
        defaults = checkout_module.DEFAULT_CANDIDATE_CHECKOUTS
        checkout_module.DEFAULT_CANDIDATE_CHECKOUTS = ()
        try:
            root, reason = resolve_candidate_root()
            self.assertIsNone(root, f"a checkout was resolved with no source configured: {root}")
            self.assertIn("no candidate source configured", reason)
            self.assertEqual(vendored_report()["artifact_set"]["verdict"],
                             "ARTIFACT_SET_MATCHES")
            self.assertEqual(canonical_digest(_document("examples/temperature.json")),
                             AUTHORITATIVE_CONTRACT_DIGESTS["examples/temperature.json"][1])
        finally:
            checkout_module.DEFAULT_CANDIDATE_CHECKOUTS = defaults
            for name, value in hold.items():
                if value is not None:
                    os.environ[name] = value


if __name__ == "__main__":
    unittest.main()
