# SPDX-License-Identifier: Apache-2.0
"""B10 software quality checks: advisory decision integrity, approved-input
refusals and integrity-record validation for the owned engineering services.

These are synthetic defensive fixtures. None of the results here grants
acceptance, transfer, deletion or physical authority, and none of them is
automotive safety assurance evidence.
"""
import hashlib
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.services.assurance_review import STAGES, build, fingerprint
from engineering.services.conformance_appeals import project_appeals
from engineering.services.policy import gate, review_external_ai_inputs

REV = "a" * 40
RAW = b"synthetic scoped evidence"
DIGEST = hashlib.sha256(RAW).hexdigest()


def proposal(**overrides):
    base = dict(model_id="m1", model_sha256="a" * 64, input_sha256="b" * 64,
                kind="recommend-test", created_ms=10, expires_ms=20,
                confidence_permille=900, domain="bench", target="body",
                proposed_value="repeat")
    return dict(base, **overrides)


REGISTRY = {"m1": {"digest": "a" * 64, "domain": "bench"}}


class AdvisoryDecisionIntegrityTests(unittest.TestCase):
    def test_decision_record_is_integrity_bound_and_authority_free(self):
        result = gate(proposal(), REGISTRY, now_ms=15, authorized=True)
        self.assertEqual(result["schema"], "zarc.advisory-decision/1")
        self.assertEqual(result["proposal_sha256"], sha256_object(proposal()))
        self.assertFalse(result["execution_authority"])
        self.assertFalse(result["acceptance_authority"])
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result["reasons"], [])

    def test_malformed_proposal_shapes_are_refused(self):
        for change in ({"proposed_value": 7}, {"proposed_value": "x" * 257},
                       {"model_sha256": "A" * 64}, {"input_sha256": "c" * 63},
                       {"model_id": ""}, {"confidence_permille": 1001}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                gate(proposal(**change), REGISTRY, now_ms=15, authorized=True)

    def test_all_boundary_reasons_accumulate_without_granting_anything(self):
        result = gate(proposal(kind="actuate", model_id="unknown",
                               confidence_permille=100),
                      REGISTRY, now_ms=15, authorized=False)
        self.assertEqual(result["decision"], "REJECT")
        for reason in ("UNAUTHORIZED", "MODEL_NOT_ADMITTED",
                       "FORBIDDEN_AUTHORITY", "LOW_CONFIDENCE"):
            self.assertIn(reason, result["reasons"])
        self.assertFalse(result["execution_authority"])

    def test_confidence_floor_and_time_window_boundaries(self):
        at_floor = gate(proposal(confidence_permille=800), REGISTRY,
                        now_ms=15, authorized=True, minimum_confidence_permille=800)
        self.assertEqual(at_floor["decision"], "REVIEW_CANDIDATE")
        created = gate(proposal(created_ms=16), REGISTRY, now_ms=15, authorized=True)
        self.assertIn("STALE_OR_FUTURE", created["reasons"])


def eligibility_policy():
    return dict(schema="zarc.external-ai-policy/1", tool="fixture-ai",
                tool_version="v1", locations=["EU"], purposes=["review"],
                permitted_classes=["PUBLIC"], reviewers=["owner"],
                retention_limit_days=0, training_allowed=False)


def eligibility_request():
    return dict(schema="zarc.external-ai-request/1", tool="fixture-ai",
                tool_version="v1", location="EU", purpose="review",
                requester="engineer", retention_days=0, training=False,
                items=[dict(id="artifact", sha256="a" * 64,
                            classification="INTERNAL", owner="supplier")])


def eligibility_approval(policy, request):
    return dict(schema="zarc.external-ai-review/1",
                policy_sha256=sha256_object(policy),
                request_sha256=sha256_object(request),
                reviewer="owner", decision="ALLOW_REVIEW",
                created_ms=100, expires_ms=200)


class ApprovedInputEligibilityTests(unittest.TestCase):
    def review(self, policy=None, request=None, approval=None, *, now_ms=150):
        policy = eligibility_policy() if policy is None else policy
        request = eligibility_request() if request is None else request
        approval = (eligibility_approval(policy, request) if approval is None
                    else approval)
        return review_external_ai_inputs(
            policy, request, approval,
            expected_policy_sha256=sha256_object(policy),
            expected_request_sha256=sha256_object(request),
            expected_approval_sha256=(None if approval is None
                                      else sha256_object(approval)),
            now_ms=now_ms)

    def test_classified_but_unallocated_input_is_excluded(self):
        report = self.review()
        self.assertEqual(report["decision"], "HOLD")
        self.assertEqual(report["items"][0]["eligibility"], "EXCLUDED")
        self.assertIn("RESTRICTED_OR_UNALLOCATED_DATA", report["reasons"])
        self.assertFalse(report["transfer_authority"])

    def test_restricted_class_cannot_even_enter_an_approved_policy(self):
        policy = dict(eligibility_policy(), permitted_classes=["PUBLIC", "RESTRICTED"])
        with self.assertRaisesRegex(ValueError, "invalid AI data policy"):
            self.review(policy=policy)

    def test_public_only_input_keeps_advisory_semantics(self):
        request = eligibility_request()
        request["items"][0]["classification"] = "PUBLIC"
        report = self.review(request=request)
        self.assertEqual(report["decision"], "ELIGIBLE_FOR_AUTHORIZED_REVIEW")
        self.assertEqual(report["items"][0]["eligibility"], "CANDIDATE")
        self.assertEqual(report["acceptance"], "NOT RUN")


SCHEME = dict(schema="zarc.conformance-scheme/1", specification="a" * 64,
              harness="b" * 64, oracle="c" * 64, case="d" * 64,
              qualification_policy="e" * 64)
SCHEME_PIN = sha256_object(SCHEME)


def event(kind, actor, tick, observation, *, result=None, previous=None):
    return dict(schema="zarc.conformance-review/1", kind=kind, case="case-1",
                configuration="1" * 64, scheme=SCHEME_PIN, actor=actor,
                tick=tick, previous=previous, result=result,
                observation=observation, rationale="fixture discrepancy")


class ConformanceWithdrawalRefusalTests(unittest.TestCase):
    def project(self, rows):
        return project_appeals(rows, expected_head=sha256_object(rows[-1]),
                               schemes={SCHEME_PIN: SCHEME},
                               assessors=frozenset({"first", "second"}),
                               appellants=frozenset({"recipient"}))

    def chain(self):
        original = event("OBSERVE", "first", 1, "2" * 64, result="FAIL")
        appeal = event("APPEAL", "recipient", 2, sha256_object(original),
                       previous=sha256_object(original))
        return [original, appeal]

    def test_valid_withdrawal_closes_the_chain_without_recognition(self):
        original = event("OBSERVE", "first", 1, "2" * 64, result="FAIL")
        appeal = event("APPEAL", "recipient", 2, sha256_object(original),
                       previous=sha256_object(original))
        withdrawn = event("WITHDRAW", "first", 3, sha256_object(original),
                          previous=sha256_object(appeal))
        report = self.project([original, appeal, withdrawn])
        self.assertEqual(report["status"], "WITHDRAWN")
        self.assertIsNone(report["current"])
        self.assertIsNone(report["appeal"])
        self.assertFalse(report["recognition_authority"])
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_unallocated_or_unbound_withdrawals_are_refused(self):
        original = event("OBSERVE", "first", 1, "2" * 64, result="FAIL")
        appeal = event("APPEAL", "recipient", 2, sha256_object(original),
                       previous=sha256_object(original))
        with self.assertRaises(ValueError):
            self.project([original, appeal,
                          event("WITHDRAW", "recipient", 3,
                                sha256_object(original),
                                previous=sha256_object(appeal))])
        with self.assertRaises(ValueError):
            self.project([original, appeal,
                          event("WITHDRAW", "first", 3, "3" * 64,
                                previous=sha256_object(appeal))])


class AssuranceReportIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.item = dict(id="fixture", owner="owner", due_gate="G4")
        self.config = dict(id="config",
                           tools=[dict(self.item, version="1.0", tool_sha256="b" * 64)],
                           functions=[dict(self.item, kind="perception")],
                           lifecycle_items=[dict(self.item)])
        self.records = [self.record("tool", "assessment", dict(
                            impact="POSSIBLE", detection="SUPPORTED",
                            qualification="NOT_REQUIRED", rationale="selected tool assessment",
                            assessment_evidence=DIGEST, validation_result="NOT REQUIRED",
                            validation_evidence=None)),
                        self.record("function", "assessment", dict(
                            operating_domain="bench only", insufficiencies="limited observations",
                            misuse_applicability="NOT_APPLICABLE", misuse_rationale="fixture boundaries",
                            interface_evidence=DIGEST, diagnostic_evidence=DIGEST,
                            unresolved_risks=[]))]
        self.records += [self.record("lifecycle", stage, dict(
                            hazard_analysis="allocated hazard", fault_response="allocated response",
                            evidence=DIGEST, unresolved_risks=[])) for stage in STAGES]

    def record(self, kind, stage, details):
        return dict(kind=kind, id="fixture", stage=stage, source_commit=REV,
                    configuration_sha256=fingerprint(self.config), details=details)

    def evaluate(self):
        return build(self.config, self.records, {DIGEST: RAW},
                     source_commit=REV,
                     expected_configuration_sha256=fingerprint(self.config))

    def test_report_fingerprint_is_recomputable_and_never_approving(self):
        report = self.evaluate()
        self.assertEqual(report["report_sha256"],
                         fingerprint({k: v for k, v in report.items() if k != "report_sha256"}))
        self.assertFalse(report["authority_granted"])
        self.assertEqual(report["independent_review"], "NOT RUN")
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertTrue(all(row["state"] in ("REVIEW_REQUIRED", "HOLD", "MISSING")
                            for row in report["rows"]))

    def test_identical_inputs_produce_identical_integrity_records(self):
        first, second = self.evaluate(), self.evaluate()
        self.assertEqual(first["report_sha256"], second["report_sha256"])
        first["rows"][0]["state"] = "tampered"
        self.assertNotEqual(first, self.evaluate())


if __name__ == "__main__":
    unittest.main()