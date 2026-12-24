"""Broader synthetic change classes and conservative evidence rules."""
# SPDX-License-Identifier: Apache-2.0
import ast
import copy
import unittest
from pathlib import Path

import engineering.local_exchange as local_exchange
from engineering.local_exchange import (benchmark_compare, evidence_validity, serialization)
from engineering.local_exchange.evidence_validity import (
    assess_dependency_change, compare_reference, inspect_evidence_package,
    record_reuse_decision)
from engineering.local_exchange.one_to_many import FIXTURES
from engineering.local_exchange.serialization import load_json, sha256_object


class EvidenceValidityTests(unittest.TestCase):
    def setUp(self):
        self.cases = load_json(FIXTURES / "dependency-impact-cases.json")["cases"]
        self.baseline = {"configuration_sha256": "a" * 64, "dependencies": {
            case["change"]: {"kind": case["kind"], "semantic_sha256": sha256_object(case["id"])}
            for case in self.cases}}
        self.checks = [
            {"check_id": "BODY", "dependencies": ["implementation.body", "requirement.body",
              "interface.gateway", "timing.body", "resource.body", "toolchain.common",
              "configuration.profile"], "mandatory": True, "source_result": "PASS",
             "source_configuration_sha256": "a" * 64, "source_evidence_sha256": "b" * 64},
            {"check_id": "GATEWAY", "dependencies": ["interface.gateway", "toolchain.common",
              "authority.gateway", "configuration.profile"], "mandatory": False,
             "source_result": "PASS", "source_configuration_sha256": "a" * 64,
             "source_evidence_sha256": "c" * 64},
        ]

    def test_reference_set_all_change_classes(self):
        for case in self.cases:
            with self.subTest(case=case["id"]):
                active = copy.deepcopy(self.baseline)
                active["dependencies"][case["change"]]["semantic_sha256"] = "d" * 64
                result = assess_dependency_change(self.baseline, active, self.checks)
                comparison = compare_reference(result, case["expected"])
                self.assertTrue(comparison["reference_matches"], comparison)
                self.assertEqual(result["required_execution"], ["BODY", "GATEWAY"])
                self.assertFalse(result["reduction_allowed"])
                self.assertFalse(result["reuse_authorized"])
                self.assertEqual(result["acceptance"], "NOT RUN")

    def test_unknown_and_missing_dependencies_fail_closed(self):
        active = copy.deepcopy(self.baseline)
        active["dependencies"]["resource.body"]["semantic_sha256"] = None
        result = assess_dependency_change(self.baseline, active, self.checks)
        self.assertEqual(result["checks"][0]["state"], "HELD")
        del active["dependencies"]["interface.gateway"]
        result = assess_dependency_change(self.baseline, active, self.checks)
        self.assertEqual(result["proposed_recheck"], ["BODY", "GATEWAY"])
        self.assertFalse(result["reuse_authorized"])

    def test_configuration_scope_and_source_result(self):
        active = copy.deepcopy(self.baseline)
        active["configuration_sha256"] = "f" * 64
        checks = copy.deepcopy(self.checks)
        result = assess_dependency_change(self.baseline, active, checks)
        self.assertEqual([r["state"] for r in result["checks"]], ["INVALIDATED"] * 2)
        checks[0]["source_result"] = "FAIL"
        result = assess_dependency_change(self.baseline, self.baseline, checks)
        self.assertEqual(result["checks"][0]["state"], "HELD")
        self.assertEqual(result["checks"][0]["source_result"], "FAIL")

    def test_reference_reports_missed_and_extra_without_waiver(self):
        result = assess_dependency_change(self.baseline, self.baseline, self.checks)
        comparison = compare_reference(result, ["BODY"])
        self.assertEqual(comparison["missed_affected_checks"], ["BODY"])
        self.assertFalse(comparison["reference_matches"])
        self.assertFalse(comparison["reduction_allowed"])
        active = copy.deepcopy(self.baseline)
        active["configuration_sha256"] = "f" * 64
        result = assess_dependency_change(self.baseline, active, self.checks)
        self.assertEqual(compare_reference(result, ["BODY"])["unnecessary_rechecks"], ["GATEWAY"])

    def test_comparison_reports_uncertainty_and_unresolved_dependencies(self):
        # A null semantic pin leaves an unresolved dependency behind.
        active = copy.deepcopy(self.baseline)
        active["dependencies"]["resource.body"]["semantic_sha256"] = None
        result = assess_dependency_change(self.baseline, active, self.checks)
        comparison = compare_reference(result, result["proposed_recheck"])
        self.assertIn("uncertainty", comparison)
        self.assertEqual(comparison["uncertainty"]["reference_authority"], "NOT VERIFIED")
        self.assertEqual(comparison["unresolved_dependencies"], ["resource.body"])
        self.assertEqual(comparison["uncertainty"]["unresolved_dependencies"], ["resource.body"])
        self.assertEqual(comparison["uncertainty"]["checks_with_unknown_dependencies"], ["BODY"])
        self.assertEqual(comparison["uncertainty"]["resolution"], "UNRESOLVED")
        # A fully pinned change leaves no open dependency uncertainty.
        pinned = copy.deepcopy(self.baseline)
        pinned["dependencies"]["interface.gateway"]["semantic_sha256"] = "d" * 64
        result = assess_dependency_change(self.baseline, pinned, self.checks)
        comparison = compare_reference(result, result["proposed_recheck"])
        self.assertEqual(comparison["unresolved_dependencies"], [])
        self.assertEqual(comparison["uncertainty"]["checks_with_unknown_dependencies"], [])
        self.assertEqual(comparison["uncertainty"]["resolution"], "NO_OPEN_DEPENDENCY_UNCERTAINTY")

    def test_comparison_flags_mandatory_waiver_without_approval(self):
        # BODY is mandatory; a proposed selection omitting it is a waiver that
        # cannot pass without recorded approval.
        result = assess_dependency_change(self.baseline, self.baseline, self.checks)
        comparison = compare_reference(result, [])
        self.assertEqual(comparison["mandatory_execution"], ["BODY"])
        self.assertEqual(comparison["mandatory_waived_without_approval"], ["BODY"])
        # The approved-reference AUTHORITY-CHANGE case omits mandatory BODY too.
        case = next(c for c in self.cases if c["id"] == "AUTHORITY-CHANGE")
        active = copy.deepcopy(self.baseline)
        active["dependencies"][case["change"]]["semantic_sha256"] = "d" * 64
        result = assess_dependency_change(self.baseline, active, self.checks)
        comparison = compare_reference(result, case["expected"])
        self.assertTrue(comparison["reference_matches"])
        self.assertEqual(comparison["mandatory_waived_without_approval"], ["BODY"])
        # When the mandatory check is proposed, no waiver is recorded.
        changed = copy.deepcopy(self.baseline)
        changed["dependencies"]["implementation.body"]["semantic_sha256"] = "d" * 64
        result = assess_dependency_change(self.baseline, changed, self.checks)
        comparison = compare_reference(result, result["proposed_recheck"])
        self.assertEqual(comparison["mandatory_waived_without_approval"], [])

    def test_duplicate_checks_and_unbound_source_refused(self):
        with self.assertRaises(ValueError):
            assess_dependency_change(self.baseline, self.baseline, self.checks + self.checks[:1])
        checks = copy.deepcopy(self.checks)
        checks[0]["source_configuration_sha256"] = "invalid"
        with self.assertRaises(ValueError):
            assess_dependency_change(self.baseline, self.baseline, checks)


class EvidencePackageInspectionTests(unittest.TestCase):
    def package(self, **overrides):
        base = {
            "schema": "zarc.evidence-package/1", "package_id": "PKG-1",
            "owner": "evidence-owner",
            "declaration": {
                "configuration_sha256": "a" * 64, "workload_sha256": "b" * 64,
                "method_id": "method-x", "method_version": "3",
                "assumptions": ["Synthetic workload only."],
                "validity_boundaries": {"temperature": "bounded window"},
                "invalidation_triggers": ["implementation.body"]},
            "files": [{"path": "evidence/run-1.json", "sha256": "c" * 64}],
        }
        base.update(overrides)
        return base

    def test_complete_package_is_inspected_without_authorizing_reuse(self):
        package = self.package()
        result = inspect_evidence_package(package)
        self.assertEqual(result["state"], "SCOPE_COMPLETE")
        self.assertEqual(result["missing_or_incompatible_fields"], [])
        self.assertEqual(result["package_sha256"], sha256_object(package))
        self.assertEqual(result["file_count"], 1)
        self.assertFalse(result["reuse_authorized"])
        self.assertEqual(result["producer_authentication"], "NOT VERIFIED")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_missing_or_incompatible_field_records_owner_and_field(self):
        package = self.package()
        del package["declaration"]["invalidation_triggers"]
        package["declaration"]["assumptions"] = []
        result = inspect_evidence_package(package)
        self.assertEqual(result["state"], "REJECTED")
        recorded = {row["field"]: row["reason"]
                    for row in result["missing_or_incompatible_fields"]}
        self.assertEqual(recorded["invalidation_triggers"], "MISSING")
        self.assertEqual(recorded["assumptions"], "INCOMPATIBLE")
        self.assertTrue(all(row["owner"] == "evidence-owner"
                            for row in result["missing_or_incompatible_fields"]))
        self.assertFalse(result["reuse_authorized"])

    def test_malformed_packages_and_files_are_refused(self):
        for bad in (self.package(schema="other"), self.package(package_id=" "),
                    self.package(owner=""), self.package(files=[]),
                    self.package(files=[{"path": "p", "sha256": "bad"}]),
                    self.package(files=[{"path": "p", "sha256": "c" * 64}] * 2),
                    ["not", "a", "package"]):
            with self.subTest(bad=str(bad)[:40]), self.assertRaises(ValueError):
                inspect_evidence_package(bad)
        absent = inspect_evidence_package(self.package(declaration=None))
        self.assertEqual(absent["state"], "REJECTED")
        self.assertEqual({row["field"] for row in absent["missing_or_incompatible_fields"]},
         {"configuration_sha256", "workload_sha256", "method_id", "method_version",
          "assumptions", "validity_boundaries", "invalidation_triggers"})
        unknown = inspect_evidence_package(
            self.package(declaration=dict(self.package()["declaration"], extra=1)))
        self.assertEqual(unknown["state"], "REJECTED")
        self.assertIn(("$declaration", "UNKNOWN_FIELDS"),
                      [(row["field"], row["reason"])
                       for row in unknown["missing_or_incompatible_fields"]])

class EvidenceReuseDecisionTests(unittest.TestCase):
    def package(self, **overrides):
        base = {
            "schema": "zarc.evidence-package/1", "package_id": "PKG-1",
            "owner": "evidence-owner",
            "declaration": {
                "configuration_sha256": "a" * 64, "workload_sha256": "b" * 64,
                "method_id": "method-x", "method_version": "3",
                "assumptions": ["Synthetic workload only."],
                "validity_boundaries": {"temperature": "bounded window"},
                "invalidation_triggers": ["implementation.body"]},
            "files": [{"path": "evidence/run-1.json", "sha256": "c" * 64}],
        }
        base.update(overrides)
        return base

    def decision(self, **overrides):
        base = {"schema": "zarc.evidence-reuse-decision/1", "package_id": "PKG-1",
                "package_sha256": "d" * 64, "recipient_organization": "recipient-org",
                "action": "ACCEPT_REUSE", "rationale": "Synthetic reuse review."}
        base.update(overrides)
        return base

    def test_recorded_decision_binds_package_and_evidence_id(self):
        package = self.package()
        pin = sha256_object(package)
        decision = self.decision(package_sha256=pin)
        result = record_reuse_decision(package, decision, expected_package_sha256=pin)
        self.assertEqual(result["schema"], "zarc.evidence-reuse-decision/1")
        self.assertEqual(result["evidence_id"], {"package_id": "PKG-1", "package_sha256": pin})
        self.assertEqual(result["recipient_organization"], "recipient-org")
        self.assertTrue(result["reuse_authorized"])
        self.assertEqual(result["independent_review"], "NOT VERIFIED")
        self.assertEqual(result["reviewer_independence"], "NOT ESTABLISHED")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_incomplete_package_refuses_decision(self):
        package = self.package()
        del package["declaration"]["invalidation_triggers"]
        with self.assertRaises(ValueError):
            record_reuse_decision(package, self.decision(),
                                  expected_package_sha256=sha256_object(package))

    def test_wrong_pin_and_mismatched_decision_refused(self):
        package = self.package()
        pin = sha256_object(package)
        for bad in (self.decision(package_sha256="e" * 64),
                    self.decision(package_id="PKG-2", package_sha256=pin),
                    self.decision(action="APPROVE", package_sha256=pin),
                    self.decision(rationale="", package_sha256=pin),
                    self.decision(recipient_organization="", package_sha256=pin),
                    {k: v for k, v in self.decision(package_sha256=pin).items() if k != "rationale"}):
            with self.subTest(bad=str(bad)[:40]), self.assertRaises(ValueError):
                record_reuse_decision(package, bad, expected_package_sha256=pin)
        with self.assertRaises(ValueError):
            record_reuse_decision(package, self.decision(package_sha256=pin),
                                  expected_package_sha256="f" * 64)

    def test_reject_and_defer_do_not_authorize(self):
        package = self.package()
        pin = sha256_object(package)
        for action in ("REJECT_REUSE", "DEFER"):
            with self.subTest(action=action):
                result = record_reuse_decision(package, self.decision(action=action, package_sha256=pin),
                                               expected_package_sha256=pin)
                self.assertFalse(result["reuse_authorized"])
                self.assertEqual(result["acceptance"], "NOT RUN")


class DigestContractTests(unittest.TestCase):
    """PRD-190: inside this package `digest` produces a digest and `is_digest` tests one.

    Two modules of `engineering.local_exchange` published a boolean hex-digest predicate
    under the name `digest`, while a third used the same name for a file-hashing producer.
    A caller importing `digest` therefore could not tell, from the name, whether it got a
    64-character string or a bool. The predicate now has the `is_*` name used elsewhere in
    `src/engineering`, one shared implementation, and this test holds the package to it.
    """

    PACKAGE = Path(local_exchange.__file__).resolve().parent

    def top_level_defs(self, name):
        """Every module in the package that defines a top-level function called `name`."""
        found = []
        for module in sorted(self.PACKAGE.glob("*.py")):
            tree = ast.parse(module.read_text(encoding="utf-8"))
            found.extend(module.name for node in tree.body
                         if isinstance(node, ast.FunctionDef) and node.name == name)
        return found

    def test_predicate_is_exposed_under_the_is_digest_name(self):
        for module in (serialization, benchmark_compare, evidence_validity):
            with self.subTest(module=module.__name__):
                self.assertTrue(callable(getattr(module, "is_digest", None)),
                                f"{module.__name__} must expose is_digest")

    def test_predicate_has_exactly_one_implementation_in_the_package(self):
        self.assertEqual(benchmark_compare.is_digest, serialization.is_digest)
        self.assertEqual(evidence_validity.is_digest, serialization.is_digest)
        self.assertEqual(self.top_level_defs("is_digest"), ["serialization.py"])

    def test_digest_no_longer_names_a_predicate_in_this_package(self):
        for module in (benchmark_compare, evidence_validity, serialization):
            with self.subTest(module=module.__name__):
                self.assertFalse(hasattr(module, "digest"),
                                 f"{module.__name__}.digest must not survive the rename")
        # Exactly one producer keeps the bare name; nothing else in the package defines it.
        self.assertEqual(self.top_level_defs("digest"), ["studio_mdf_peer.py"])

    def test_predicate_rejects_every_non_digest_shape_it_rejected_before(self):
        for good in ("a" * 64, "0123456789abcdef" * 4):
            with self.subTest(good=good[:8]):
                self.assertIs(serialization.is_digest(good), True)
        for bad in ("a" * 63, "A" * 64, "z" * 64, "", "a" * 65, None, 7, True,
                    b"ab" * 32, ["a" * 64]):
            with self.subTest(bad=repr(bad)[:16]):
                self.assertIs(serialization.is_digest(bad), False)

    def test_producer_names_are_untouched_by_the_predicate(self):
        # The contract split is only real if the producers still return hex strings.
        value = serialization.sha256_object({"a": 1})
        self.assertIsInstance(value, str)
        self.assertIs(serialization.is_digest(value), True)


if __name__ == "__main__":
    unittest.main()
