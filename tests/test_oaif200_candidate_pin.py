# SPDX-License-Identifier: Apache-2.0
"""Candidate-pin tests for the quarantined OAIF 2.0.0 consumer path.

These tests close the counterpart slot that ``tests/test_e02_oaif_contract_surface.py``
reserves for the retired DRAFT-era ``CandidateComparisonTests``: the retired test compared
an MIT-licensed ``0.1.0-candidate.1`` manifest against ``docs/oaif-review-pin.json`` and
asserted per-contract delivery digests. No such manifest and no such delivery digest exists
on the 2.0.0 path, so this module compares the two pin records that do exist and proves the
authority fields still refuse what upstream refuses.

Everything here reads committed data only. The 44-file artifact set and the candidate's own
``governance/release-gates.json`` are used from the vendored copies under
``src/engineering/integration/oaif_candidate/vectors/oaif200-candidate/``, so a clean clone
with no OAIF checkout anywhere on the machine produces the same verdict. The live-checkout
cross-check is deliberately not exercised as a requirement: :func:`verify_candidate_pin` is
asserted here only in its fail-closed form, with checkout resolution removed underneath it.

Nothing in this module claims, implies or records review, approval, audit, certification,
qualification or consumer cutover. Upstream gates at the pinned revision read
``normative_admission: NOT_APPROVED`` and ``consumer_cutover: NOT_AUTHORIZED``, and the
assertions below fail if the pin ever says otherwise.
"""
import copy
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

from engineering.integration.oaif_candidate import checkout as checkout_module
from engineering.integration.oaif_candidate.checkout import CANDIDATE_COMMIT
from engineering.integration.oaif_candidate.checkout import VENDORED_ROOT
from engineering.integration.oaif_candidate.checkout import artifact_set_entries
from engineering.integration.oaif_candidate.checkout import vector_index
from engineering.integration.oaif_candidate.pin import (
    ARTIFACT_SET_AGGREGATE, CANDIDATE_PIN_PATH, PIN_STATUS, REQUIRED_GATE_DISPOSITIONS,
    REVIEW_PIN_PATH, REVIEW_PIN_SCHEMA, REVIEW_PIN_STATUS,
    compare_candidate_against_review_pin, load_candidate_pin, load_review_pin, pin_consistency,
    vendored_pin_verification, verify_candidate_pin,
)

# The cross-repository aggregate supplied with the vector fixtures. It could not be
# reproduced from the frozen revision, so it is retired: recorded in the pin document as an
# explicitly unverified cross-reference and depended on by nothing. Asserted below.
RETIRED_UNVERIFIED_AGGREGATE = (
    "7e08274531d226aecbaeed39d0271da93974c1a02280490b613f775a816e56e9")
REVIEW_COMMIT = "9040bd3f0000dbefe908f42ac562205a54b2f9c0"
REVIEW_VERSION = "0.1.0-candidate.1"
# Every field whose value is an authority claim, with the breach text that must name it.
# Each flip must produce exactly this one breach: a predicate that stays silent, or that
# answers with something else, is the failure this table exists to catch.
FAIL_CLOSED_FIELDS = (
    (("status",), "APPROVED_FOR_CONSUMER_CUTOVER", "status is"),
    (("candidate_commit",), REVIEW_COMMIT, "candidate_commit does not equal"),
    (("candidate_version",), "1.9.9", "candidate_version is not 2.0.0"),
    (("normative_admission",), True, "normative_admission must be recorded false"),
    (("consumer_cutover_authorized",), True, "consumer_cutover_authorized must be recorded false"),
    (("relationship_to_review_pin", "supersedes_existing_review_pin"), True,
     "must not supersede the review pin"),
    (("relationship_to_review_pin", "existing_review_pin_status"), "SUPERSEDED",
     "review pin status must stay recorded as REVIEW_ONLY"),
    (("artifact_set_aggregate_sha256",), "0" * 64, "does not match the reproducible value"),
    (("claims", "product_acceptance"), "PASS", "product acceptance must stay NOT RUN"),
)


def _set_field(record, path, value):
    target = record
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value


class CandidateComparison200Tests(unittest.TestCase):
    """The 2.0.0 counterpart of the retired DRAFT candidate-comparison guarantee."""

    @classmethod
    def setUpClass(cls):
        cls.pin = load_candidate_pin()
        cls.review = load_review_pin()
        cls.comparison = compare_candidate_against_review_pin(cls.pin, cls.review)

    def test_candidate_pin_compares_read_only_against_the_review_pin(self):
        # Distinguishing assertions, not only substring presence: a comparison that silently
        # refused, or that reported the wrong pair of records, must fail here.
        self.assertEqual(self.comparison["status"], "COMPARED")
        self.assertEqual(self.comparison["breaches"], [])
        self.assertEqual(self.comparison["candidate_commit"], CANDIDATE_COMMIT)
        self.assertEqual(self.comparison["candidate_version"], "2.0.0")
        self.assertEqual(self.comparison["candidate_status"], PIN_STATUS)
        self.assertIs(self.comparison["candidate_normative_admission"], False)
        self.assertEqual(self.comparison["review_commit"], REVIEW_COMMIT)
        self.assertEqual(self.comparison["review_version"], REVIEW_VERSION)
        self.assertEqual(self.comparison["review_status"], REVIEW_PIN_STATUS)
        self.assertIs(self.comparison["review_normative_admission"], False)
        self.assertIs(self.comparison["supersedes_existing_review_pin"], False)
        self.assertIn("NEITHER_CARRIES_NORMATIVE_ADMISSION", self.comparison["relationship"])
        self.assertIn("PENDING", self.comparison["normative_approval"])
        self.assertEqual(self.comparison["consumer_cutover"], "NOT_AUTHORIZED")

    def test_comparison_reports_measured_rights_instead_of_a_licence_assumption(self):
        # The retired test asserted ``license == "MIT"`` for every drafted contract. The
        # candidate is Apache-2.0 with rights clearance NOT_RECORDED upstream, so the 2.0.0
        # counterpart asserts the measured gate and refuses a licence claim nobody recorded.
        self.assertEqual(self.comparison["candidate_rights_clearance"], "NOT_RECORDED")
        self.assertNotIn("MIT", json.dumps(self.comparison))
        self.assertEqual(self.pin["candidate_repository"], "zarc-labs/OAIF")

    def test_review_pin_record_stays_in_force_and_unchanged(self):
        self.assertEqual(self.review["schema"], REVIEW_PIN_SCHEMA)
        self.assertEqual(self.review["status"], REVIEW_PIN_STATUS)
        self.assertEqual(self.review["candidate_commit"], REVIEW_COMMIT)
        self.assertEqual(self.review["candidate_version"], REVIEW_VERSION)
        self.assertIs(self.review["normative_admission"], False)
        relationship = self.pin["relationship_to_review_pin"]
        self.assertEqual(relationship["existing_review_pin_path"],
                         REVIEW_PIN_PATH.relative_to(REVIEW_PIN_PATH.parents[1]).as_posix())
        self.assertEqual(relationship["existing_review_pin_schema"], REVIEW_PIN_SCHEMA)
        self.assertEqual(relationship["existing_review_pin_candidate_commit"],
                         self.review["candidate_commit"])
        self.assertEqual(relationship["existing_review_pin_candidate_version"],
                         self.review["candidate_version"])
        self.assertEqual(relationship["existing_review_pin_status"], self.review["status"])
        self.assertIs(relationship["supersedes_existing_review_pin"], False)
        self.assertIn("remain in force", relationship["disposition"])

    def test_comparison_does_not_mutate_either_committed_record(self):
        before = (CANDIDATE_PIN_PATH.read_bytes(), REVIEW_PIN_PATH.read_bytes())
        compare_candidate_against_review_pin()
        after = (CANDIDATE_PIN_PATH.read_bytes(), REVIEW_PIN_PATH.read_bytes())
        self.assertEqual(before, after)
        self.assertEqual(load_candidate_pin(), self.pin)
        self.assertEqual(load_review_pin(), self.review)

    def test_authority_claims_on_the_pin_stay_refused(self):
        claims = self.pin["claims"]
        self.assertEqual(claims["product_acceptance"], "NOT RUN")
        self.assertIs(claims["normative_admission"], False)
        self.assertIs(claims["qualified_consumer"], False)
        self.assertEqual(claims["independent_review"], "NOT_RUN")
        self.assertEqual(claims["rights_clearance"], "NOT_RECORDED")
        self.assertIs(self.pin["normative_admission"], False)
        self.assertIs(self.pin["consumer_cutover_authorized"], False)
        self.assertEqual(self.pin["status"], PIN_STATUS)
        self.assertIn("not authorized", self.pin["freeze_statement"].lower())
        self.assertEqual(self.pin["zarc_authority"]["requirements_revision"], "5.0.0")
        self.assertIs(self.pin["zarc_authority"]["production_behavior_changed"], False)

    def test_measured_gates_restate_every_upstream_refusal(self):
        measured = self.pin["measured_gates"]
        for gate, expected in sorted(REQUIRED_GATE_DISPOSITIONS.items()):
            with self.subTest(gate=gate):
                self.assertEqual(measured[gate], expected)
        # The gate set is not trimmed to the six that are interesting: every disposition the
        # candidate file carries must appear in the pin verbatim, so a silently dropped
        # "NOT_RUN" cannot narrow what the pin commits to.
        report = vendored_pin_verification()
        for gate, value in sorted(report["gates"]["gates"].items()):
            with self.subTest(upstream_gate=gate):
                self.assertEqual(measured[gate], value)

    def test_pin_consistency_is_clean_against_committed_data(self):
        result = pin_consistency()
        self.assertEqual(result["verdict"], "CONSISTENT")
        self.assertEqual(result["breaches"], [])

    def test_pin_fails_closed_when_any_authority_field_is_flipped(self):
        for path, poisoned, expected in FAIL_CLOSED_FIELDS:
            with self.subTest(field=".".join(path)):
                mutated = copy.deepcopy(self.pin)
                _set_field(mutated, path, poisoned)
                result = pin_consistency(mutated)
                self.assertEqual(result["verdict"], "INCONSISTENT")
                self.assertEqual(len(result["breaches"]), 1,
                                 f"flipping {'.'.join(path)} must produce exactly one named "
                                 f"breach, got {result['breaches']}")
                self.assertIn(expected, result["breaches"][0])

    def test_pinned_artifact_set_names_the_observation_bearing_contract(self):
        # Counterpart of the retired ``draft_surface_contracts`` assertion: the pinned set the
        # aggregate is built over must still contain the contract documents the consumer path
        # depends on, by path, at the pinned revision.
        paths = {entry["path"] for entry in artifact_set_entries()["files"]}
        self.assertEqual(len(paths), 44)
        for required in ("examples/bindings/observation.yaml", "examples/temperature.yaml",
                         "examples/temperature.json", "schemas/interface.schema.json"):
            with self.subTest(path=required):
                self.assertIn(required, paths)
        self.assertEqual(self.pin["artifact_set_file_count"], len(paths))
        ids = {vector["id"] for vector in vector_index()["vectors"]}
        self.assertIn("org.example.wire_observation", ids)


class VendoredPinVerification200Tests(unittest.TestCase):
    """The verification a clean clone can run, and the ways it must refuse."""

    @classmethod
    def setUpClass(cls):
        cls.report = vendored_pin_verification()

    def test_vendored_bytes_verify_the_pin_with_no_checkout(self):
        self.assertEqual(self.report["verdict"], "VENDORED_PIN_VERIFIED_NOT_AUTHORIZED")
        self.assertEqual(self.report["breaches"], [])
        self.assertIsNone(self.report["reason"])
        self.assertEqual(self.report["root"], str(VENDORED_ROOT))
        self.assertEqual(self.report["artifact_set"]["files_expected"], 44)
        self.assertEqual(self.report["artifact_set"]["files_verified"], 44)
        self.assertEqual(self.report["artifact_set"]["artifact_set_aggregate_sha256"],
                         ARTIFACT_SET_AGGREGATE)
        self.assertEqual(self.report["gates"]["format"], "oaif.release-gates/2")
        self.assertIs(self.report["normative_admission"], False)
        self.assertEqual(self.report["consumer_cutover"], "NOT_AUTHORIZED")

    def test_verification_still_refuses_after_the_checkout_is_withdrawn(self):
        # Stronger than "this test happens not to call resolve_candidate_root": the resolver,
        # the environment variables and every default candidate path are removed, and the
        # committed verification must still reach its verdict. If any assertion here ever
        # needs a checkout, it fails rather than skipping.
        hold = {name: os.environ.pop(name, None) for name in
                (checkout_module.CANDIDATE_ROOT_ENVIRONMENT,
                 checkout_module.LEGACY_ROOT_ENVIRONMENT)}
        defaults = checkout_module.DEFAULT_CANDIDATE_CHECKOUTS
        resolver = checkout_module.resolve_candidate_root

        def forbidden(*args, **kwargs):
            raise AssertionError("vendored pin verification consulted a live checkout")

        try:
            checkout_module.DEFAULT_CANDIDATE_CHECKOUTS = ()
            checkout_module.resolve_candidate_root = forbidden
            self.assertEqual(vendored_pin_verification()["verdict"],
                             "VENDORED_PIN_VERIFIED_NOT_AUTHORIZED")
            self.assertEqual(compare_candidate_against_review_pin()["status"], "COMPARED")
        finally:
            checkout_module.resolve_candidate_root = resolver
            checkout_module.DEFAULT_CANDIDATE_CHECKOUTS = defaults
            for name, value in hold.items():
                if value is not None:
                    os.environ[name] = value

    def test_the_optional_live_cross_check_fails_closed_without_a_checkout(self):
        # Not a substitute for the vendored verdict: proof that withdrawing the checkout turns
        # the live path red rather than quietly green.
        resolver = checkout_module.resolve_candidate_root
        try:
            checkout_module.resolve_candidate_root = lambda root=None: (
                None, "no candidate checkout is reachable in this workspace")
            result = verify_candidate_pin()
        finally:
            checkout_module.resolve_candidate_root = resolver
        self.assertEqual(result["verdict"], "PIN_BLOCKED")
        self.assertEqual(result["checkout"]["status"], "CANDIDATE_CHECKOUT_UNAVAILABLE")
        self.assertIn("no candidate checkout", result["reason"])

    def test_verification_refuses_a_pin_that_paraphrased_the_candidate(self):
        mutations = (
            ("candidate_freeze_status", "UNFROZEN", "freeze status"),
            (("measured_gates", "format"), "oaif.release-gates/1", "gate format"),
            (("measured_gates", "rights_clearance"), "RECORDED", "rights_clearance"),
            ("artifact_set_file_count", 43, "claims 43 files"),
            ("candidate_version", "2.1.0", "candidate_version"),
        )
        for path, poisoned, expected in mutations:
            with self.subTest(field=str(path)):
                mutated = copy.deepcopy(load_candidate_pin())
                _set_field(mutated, path if isinstance(path, tuple) else (path,), poisoned)
                result = vendored_pin_verification(mutated)
                self.assertEqual(result["verdict"], "VENDORED_PIN_BLOCKED")
                self.assertTrue(any(expected in breach for breach in result["breaches"]),
                                f"no breach named {expected!r}: {result['breaches']}")

    def test_verification_refuses_bytes_that_differ_from_the_pin(self):
        tampered = Path(tempfile.mkdtemp(prefix="oaif200-pin-vendor-"))
        try:
            copy_root = tampered / "oaif200-candidate"
            shutil.copytree(VENDORED_ROOT, copy_root)
            target = copy_root / "examples" / "temperature.yaml"
            # XOR one byte: the file keeps its pinned length, so only a digest can catch it.
            data = target.read_bytes()
            target.write_bytes(bytes([data[0] ^ 0x20]) + data[1:])
            result = vendored_pin_verification(root=copy_root)
            self.assertEqual(result["verdict"], "VENDORED_PIN_BLOCKED")
            self.assertIn("examples/temperature.yaml", result["reason"])
            self.assertEqual([entry["path"] for entry in result["artifact_set"]["mismatches"]],
                             ["examples/temperature.yaml"])
            # The pin itself is still consistent: the block comes from the bytes alone.
            self.assertEqual(pin_consistency()["breaches"], [])
            self.assertNotEqual(result["artifact_set"]["artifact_set_aggregate_sha256"],
                                ARTIFACT_SET_AGGREGATE)
        finally:
            shutil.rmtree(tampered, ignore_errors=True)

    def test_compare_refuses_a_candidate_that_names_the_review_commit(self):
        mutated = copy.deepcopy(load_candidate_pin())
        mutated["candidate_commit"] = REVIEW_COMMIT
        result = compare_candidate_against_review_pin(mutated, load_review_pin())
        self.assertEqual(result["status"], "COMPARISON_REFUSED")
        self.assertTrue(any("replacement" in breach for breach in result["breaches"]),
                        result["breaches"])
        # And the same flip is caught by the pin predicate on its own.
        self.assertIn("candidate_commit does not equal", pin_consistency(mutated)["breaches"][0])

    def test_compare_refuses_a_promoted_review_pin(self):
        review = copy.deepcopy(load_review_pin())
        review["status"] = "APPROVED"
        result = compare_candidate_against_review_pin(load_candidate_pin(), review)
        self.assertEqual(result["status"], "COMPARISON_REFUSED")
        self.assertIn("review pin status is 'APPROVED'", "; ".join(result["breaches"]))
        review = copy.deepcopy(load_review_pin())
        review["normative_admission"] = True
        result = compare_candidate_against_review_pin(load_candidate_pin(), review)
        self.assertEqual(result["status"], "COMPARISON_REFUSED")
        self.assertIn("review pin no longer records normative_admission false", result["breaches"])
        self.assertEqual(result["relationship"], "ONE_SIDE_CARRIES_NORMATIVE_ADMISSION")

    def test_the_unreproducible_cross_repo_aggregate_stays_quarantined(self):
        pin = load_candidate_pin()
        self.assertNotEqual(RETIRED_UNVERIFIED_AGGREGATE, ARTIFACT_SET_AGGREGATE)
        key = "artifact_set_reported_aggregate_sha256_unverified"
        self.assertEqual(pin[key], RETIRED_UNVERIFIED_AGGREGATE)
        self.assertIn("could not be reproduced", pin["artifact_set_reported_aggregate_note"])
        # Nothing on the verification path may depend on it: no shipped module, committed
        # vector or test in the candidate surface references the retired value.
        roots = [Path(__file__).resolve().parents[1] / "src" / "engineering",
                 Path(__file__).resolve().parent]
        hits = []
        for root in roots:
            for path in sorted(root.rglob("*.py")) + sorted(root.rglob("*.json")):
                if RETIRED_UNVERIFIED_AGGREGATE in path.read_text(encoding="utf-8"):
                    hits.append(str(path))
        self.assertEqual(hits, [str(Path(__file__).resolve())],
                         f"the retired aggregate must be referenced nowhere but this test: {hits}")
        self.assertNotIn(RETIRED_UNVERIFIED_AGGREGATE,
                         json.dumps(vendored_pin_verification()))


if __name__ == "__main__":
    unittest.main()
