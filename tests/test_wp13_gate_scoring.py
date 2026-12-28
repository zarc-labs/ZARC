# SPDX-License-Identifier: Apache-2.0
"""WP13 paired-acceptance legs h and f, scored by the product instead of pinned as a gap.

`tests/test_wp13_semantic_cases.py` records that two published pairs were not scoreable through any
ZARC entry point: the binding pair R10 turned on a contract pin that `model.binding_disposition`
cannot see, and the gate pair R12 turned on a format token the declaration path refuses. The suite
handed those off with the missing evidence named rather than passing them, and
`docs/governance/wp13-paired-matrix-2026-12-28.json` rows h and f carried the PARTIAL.

This file closes the engineering half of that hand-off through
`src/engineering/integration/oaif/release_gates.py`. Every expectation is still read from the
digest-pinned corpus bytes at run time; nothing here is generated from the implementation, and every
leg is paired with a control that would fail if the scorer were vacuous. The refusal of
`oaif.contract-release/1` by the *declaration* path is asserted to stay a refusal, because a
governance record admitted as a declaration would be the same category error in the other direction.
"""
from __future__ import annotations

import copy
import importlib
import json
import pathlib
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

A = importlib.import_module("engineering.integration.oaif.authority")
C = importlib.import_module("engineering.integration.oaif.conformance")
K = importlib.import_module("engineering.integration.oaif.canonical")
M = importlib.import_module("engineering.integration.oaif.model")
S = importlib.import_module("engineering.integration.oaif.contracts")
RG = importlib.import_module("engineering.integration.oaif.release_gates")

CONTRACT = REPO / "src" / "engineering" / "integration" / "oaif" / "contract"
CASES = (json.loads((CONTRACT / "conformance" / "semantic-cases.json").read_text("utf-8")))
CASES = CASES["cases"] if isinstance(CASES, dict) else CASES
BY_ID = {case["id"]: case for case in CASES}
BASELINE = BY_ID["R1-positive"]["input"]


def corpus_digests() -> set[str]:
    """Every digest the pinned release actually publishes, computed the package's own way."""
    digests: set[str] = set()
    for path in sorted(list(CONTRACT.rglob("*.json")) + list(CONTRACT.rglob("*.yaml"))):
        rel = path.relative_to(CONTRACT).as_posix()
        try:
            value = C.read_source(path.read_text(encoding="utf-8"),
                                  "strict-json" if rel.endswith(".json") else "restricted-yaml")
        except Exception:
            continue
        if isinstance(value, dict):
            digests.add(K.digest(value))
    return digests


class ReleaseGateScoringTests(unittest.TestCase):
    def test_the_published_gate_pair_is_scored_not_pinned_as_a_gap(self) -> None:
        positive = RG.release_gate_review(BY_ID["R12-positive"]["input"])
        negative = RG.release_gate_review(BY_ID["R12-negative"]["input"])
        for case, result in ((BY_ID["R12-positive"], positive), (BY_ID["R12-negative"], negative)):
            self.assertEqual({"ACCEPT": "GATE_RECORD_CONSISTENT",
                              "REFUSE": "GATE_RECORD_REFUSED"}[case["result"]], result["status"],
                             f"{case['id']}: the gate leg no longer reproduces its published verdict")
        self.assertEqual(positive["findings"], [])
        self.assertEqual(negative["design_baseline_freeze"], "LOCAL_PASS")
        self.assertIn("$.gates", " ".join(negative["findings"]),
                      "the refusal must name the gate map it compared, not a generic mismatch")

    def test_the_vendored_gate_record_itself_passes_the_scorer(self) -> None:
        """Positive control: the refusal above is about the payload, not about a broken read."""
        review = RG.release_gate_review(A.release_gates())
        self.assertEqual(review["status"], "GATE_RECORD_CONSISTENT", review["findings"])
        self.assertEqual(review["design_baseline_freeze"], "FROZEN")

    def test_the_schema_is_read_from_the_pinned_bytes_not_a_constant(self) -> None:
        """Relocating the const into the module would keep every test above green and be a lie."""
        self.assertEqual(RG.RELEASE_GATES_SCHEMA, "schemas/release-gates.schema.json")
        schema = A.document(RG.RELEASE_GATES_SCHEMA)
        self.assertEqual(schema["properties"]["gates"]["const"]
                         ["design_baseline_freeze"], "FROZEN")
        self.assertEqual(schema["properties"]["format"]["const"], RG.RELEASE_GATES_FORMAT)
        tampered = copy.deepcopy(schema)
        tampered["properties"]["gates"]["const"]["design_baseline_freeze"] = "LOCAL_PASS"
        self.assertEqual(RG.release_gate_findings(BY_ID["R12-negative"]["input"],
                                                 schema_doc=tampered), [],
                         "control: with the const moved, the negative must read as consistent")

    def test_a_gate_record_that_drops_a_required_key_is_refused(self) -> None:
        incomplete = copy.deepcopy(BY_ID["R12-positive"]["input"])
        del incomplete["non_claims"]
        self.assertTrue(RG.release_gate_findings(incomplete),
                        "a gate record missing a mandatory section was scored as consistent")

    def test_scoring_a_gate_record_grants_zarc_nothing(self) -> None:
        """The whole point of the leg: an upstream `FROZEN` is not a ZARC state."""
        for case_id in ("R12-positive", "R12-negative"):
            review = RG.release_gate_review(BY_ID[case_id]["input"])
            self.assertEqual(review["zarc_effect"], "NONE", case_id)
            self.assertEqual(review["conformance_claim"], "NONE", case_id)
            self.assertEqual(review["overlapping_gate_names"], [],
                             f"{case_id}: the two gate vocabularies now share a name; re-read what "
                             "that agreement would mean before quoting this figure")
            self.assertEqual(review["zarc_authorization"],
                             {key: A.REQUIRED_AUTHORIZATION[key]
                              for key in sorted(A.REQUIRED_AUTHORIZATION)}, case_id)

    def test_the_declaration_path_still_refuses_a_governance_record(self) -> None:
        """Category guard: `oaif.contract-release/1` is not a document kind and must not become one."""
        self.assertIsNone(S.FORMAT_KINDS.get(RG.RELEASE_GATES_FORMAT))
        for case_id in ("R12-positive", "R12-negative"):
            disposition = S.validate_declaration(BY_ID[case_id]["input"])
            self.assertEqual(disposition["status"], "REFUSED", case_id)
            self.assertIn("unmapped format token", disposition["reason"], case_id)


class BindingPinScoringTests(unittest.TestCase):
    def test_the_published_binding_pair_is_separated_by_the_pin_leg(self) -> None:
        known = corpus_digests()
        positive = RG.binding_review(BASELINE, BY_ID["R10-positive"]["input"], resolved_digests=known)
        negative = RG.binding_review(BASELINE, BY_ID["R10-negative"]["input"], resolved_digests=known)
        self.assertTrue(positive["contract_pin"]["resolved"])
        self.assertFalse(negative["contract_pin"]["resolved"])
        self.assertNotEqual(positive["status"], negative["status"],
                            "binding_review returns the same status for both published cases")
        self.assertEqual({"R10-positive": "ACCEPT", "R10-negative": "REFUSE"},
                         {case: {"VALID_REVIEW_RECORD": "ACCEPT",
                                 "CONTRACT_PIN_UNRESOLVED": "REFUSE"}[result["status"]]
                          for case, result in (("R10-positive", positive), ("R10-negative", negative))})

    def test_an_unresolved_pin_is_not_reported_as_a_graded_mapping(self) -> None:
        """The mapping was graded against a contract this build cannot identify, so say that only."""
        unresolved = RG.binding_review(BASELINE, BY_ID["R10-negative"]["input"],
                                       resolved_digests=corpus_digests())
        self.assertEqual(unresolved["blocked_required_members"], [])
        self.assertEqual(unresolved["degraded_optional_members"], [])
        self.assertIn("cannot identify", unresolved["reason"])

    def test_the_disposition_keeps_its_own_limits_on_both_legs(self) -> None:
        for case_id in ("R10-positive", "R10-negative"):
            review = RG.binding_review(BASELINE, BY_ID[case_id]["input"],
                                       resolved_digests=corpus_digests())
            self.assertEqual(review["wire_equivalence"], "NOT_ASSESSED", case_id)
            self.assertNotIn("approved", json.dumps(review).lower(), case_id)

    def test_control_removing_the_baseline_digest_flips_the_positive_leg(self) -> None:
        without = {d for d in corpus_digests() if d != K.digest(BASELINE)}
        self.assertNotEqual(without, corpus_digests(), "control premise: the baseline is not published")
        review = RG.binding_review(BASELINE, BY_ID["R10-positive"]["input"], resolved_digests=without)
        self.assertEqual(review["status"], "CONTRACT_PIN_UNRESOLVED")

    def test_the_digest_set_has_no_default(self) -> None:
        """A defaulted pin answer would decide the published pair by assumption."""
        with self.assertRaises(TypeError):
            RG.binding_review(BASELINE, BY_ID["R10-positive"]["input"])

    def test_the_recommended_mapping_leg_is_unchanged_by_the_pin(self) -> None:
        """`binding_review` composes rather than re-implements: member grading stays in the model."""
        direct = M.binding_disposition(BASELINE, BY_ID["R10-positive"]["input"])
        review = RG.binding_review(BASELINE, BY_ID["R10-positive"]["input"],
                                   resolved_digests=corpus_digests())
        for key in ("status", "disposition", "blocked_required_members",
                    "degraded_optional_members", "wire_equivalence"):
            self.assertEqual(review[key], direct[key], key)
        self.assertEqual(direct["blocked_required_members"], ["temperature"])


if __name__ == "__main__":
    unittest.main()
