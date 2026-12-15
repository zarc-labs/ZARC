# SPDX-License-Identifier: Apache-2.0
"""Reconcile AI-generated assessment, scoped tests and accountable human review."""
from copy import deepcopy

from .acceptance_verdict import validate_verdict
from .test_category_gate import digest, pin, require, text

MAX_TESTS = 4096


def review_assessment(policy, proposal, execution, verdict, *, expected_policy_sha256,
                      expected_proposal_sha256, expected_execution_sha256,
                      expected_verdict_sha256, as_of):
    """Produce review readiness, never an engineering acceptance decision.

    External pins and actor allocations must be obtained independently of the
    AI producer. This utility cannot authenticate the records or their actors.
    """
    def fields(value, keys):
        return type(value) is dict and set(value) == set(keys)

    def pinned(value, expected):
        return pin(expected) and digest(value) == expected

    identity_keys = ("source_commit", "requirements_manifest_sha256")
    # The policy pins the configuration the assessment claims to describe. Source and
    # manifest identity alone do not establish that the tests ran under it.
    configuration_key = "configuration_sha256"
    require(fields(policy, ("schema", *identity_keys, "requirement_id", "gate",
                            "scope", "configuration_sha256", "required_test_ids",
                            "reviewer_ids", "author_ids", "author_organizations",
                            "required_competence", "required_independence"))
            and policy["schema"] == "zarc.ai-assessment-policy/1"
            and type(policy["source_commit"]) is str
            and len(policy["source_commit"]) == 40
            and all(c in "0123456789abcdef" for c in policy["source_commit"])
            and pin(policy["requirements_manifest_sha256"])
            and pin(policy["configuration_sha256"])
            and all(text(policy[k]) for k in ("requirement_id", "gate", "scope")),
            "invalid assessment policy")
    for key in ("required_test_ids", "reviewer_ids", "author_ids",
                "author_organizations", "required_competence"):
        values = policy[key]
        require(type(values) is list and 1 <= len(values) <= MAX_TESTS
                and all(text(v) for v in values) and len(set(values)) == len(values),
                "invalid policy inventory")
    require(policy["required_independence"] in ("SEPARATE_REVIEWER", "EXTERNAL_ORGANIZATION")
            and not set(policy["reviewer_ids"]).intersection(policy["author_ids"]),
            "reviewer allocation must be separate from authors")
    require(pinned(policy, expected_policy_sha256), "policy identity mismatch")
    scope_keys = (*identity_keys, "requirement_id", "gate", "scope", "configuration_sha256")
    require(fields(proposal, ("schema", *scope_keys, "producer_id", "model_sha256",
                              "input_sha256", "assessment_sha256", "recommendation"))
            and proposal["schema"] == "zarc.ai-assessment/1"
            and all(proposal[k] == policy[k] for k in scope_keys)
            and proposal["producer_id"] in policy["author_ids"]
            and all(pin(proposal[k]) for k in ("model_sha256", "input_sha256", "assessment_sha256"))
            and proposal["recommendation"] in ("PASS", "FAIL", "INCONCLUSIVE"),
            "invalid or out-of-scope AI proposal")
    require(pinned(proposal, expected_proposal_sha256), "proposal identity mismatch")
    reasons, results = [], []
    configuration_reconciled = False
    if execution is None:
        require(expected_execution_sha256 is None, "execution pin without record")
        reasons.append("EXECUTION_MISSING")
        outcomes = {}
    else:
        require(type(execution) is dict and execution.get("schema") == "zarc.unit-execution/1"
                and all(execution.get(k) == policy[k] for k in identity_keys)
                and execution.get(configuration_key) in (None, policy[configuration_key])
                and execution.get("acceptance") == "NOT RUN"
                and type(execution.get("test_outcomes")) is dict
                and pinned(execution, expected_execution_sha256), "execution identity mismatch")
        outcomes = execution["test_outcomes"]
        require(all(text(k) and v in ("PASS", "FAIL", "ERROR", "SKIPPED", "PARTIAL",
                                     "EXPECTED_FAILURE", "UNEXPECTED_SUCCESS", "INCOMPLETE")
                    for k, v in outcomes.items()), "invalid test outcomes")
        configuration_reconciled = execution.get(configuration_key) == policy[configuration_key]
        if not configuration_reconciled:
            # An execution record without the pinned configuration leaves exact
            # correspondence unestablished, so the review cannot be ready.
            reasons.append("CONFIGURATION_NOT_RECONCILED")
        if execution.get("development_verdict") != "PASS":
            reasons.append("EXECUTION_NOT_PASSING")
    for selector in policy["required_test_ids"]:
        outcome = outcomes.get(selector, "NOT RUN")
        results.append({"test_id": selector, "outcome": outcome})
        if outcome != "PASS":
            reasons.append("REQUIRED_TEST_NOT_PASSING")
    bundle = digest({"policy_sha256": expected_policy_sha256,
                     "proposal_sha256": expected_proposal_sha256,
                     "execution_sha256": expected_execution_sha256})
    gate_policy = {k: policy[k] for k in ("requirement_id", "gate", "scope",
                   "required_independence", "required_competence", "author_ids",
                   "author_organizations")}
    gate_policy["evidence_sha256"] = bundle
    if verdict is None:
        require(expected_verdict_sha256 is None, "verdict pin without record")
    else:
        require(pinned(verdict, expected_verdict_sha256), "verdict identity mismatch")
    reviewed = validate_verdict(gate_policy, verdict, as_of=as_of)
    reasons.extend(reviewed["reasons"])
    if verdict is not None and verdict["reviewer_id"] not in policy["reviewer_ids"]:
        reasons.append("REVIEWER_NOT_ALLOCATED")
    report = {"schema": "zarc.ai-assessment-review/1",
              **{k: policy[k] for k in scope_keys},
              "policy_sha256": expected_policy_sha256,
              "proposal_sha256": expected_proposal_sha256,
              "execution_sha256": expected_execution_sha256,
              "verdict_sha256": expected_verdict_sha256,
              "review_bundle_sha256": bundle,
              "configuration_reconciliation": ("MATCH" if configuration_reconciled
                                               else "NOT_ESTABLISHED"),
              "proposal": deepcopy(proposal), "tests": results,
              "human_review": deepcopy(verdict), "review_validation": reviewed,
              "decision": "OPEN" if reasons else "READY_FOR_AUTHORIZED_DECISION",
              "reasons": sorted(set(reasons)), "ai_acceptance_authority": False,
              "review_authenticity": "NOT VERIFIED", "acceptance": "NOT RUN"}
    report["report_sha256"] = digest(report)
    return report
