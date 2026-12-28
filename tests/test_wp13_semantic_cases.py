# SPDX-License-Identifier: Apache-2.0
"""WP13 paired-acceptance leg one: the pinned semantic-case corpus, executed.

`contract/conformance/semantic-cases.json` ships 38 cases with published verdicts inside the
digest-pinned OAIF 6.0.0 bytes (the pin is `authority.json` and the corpus digests enforced by
`tests/test_oaif_canonical_core.py` and `tests/test_oaif6_conformance_corpus.py`). Before this
file no ZARC test scored them: the only references in the tree were the vendor list
(`src/engineering/tooling/verification/oaif6_vendor.py:83-85`), a crosscheck comment and an
array-refusal census entry. Every expectation below is read from those bytes at run time;
nothing here is regenerated from the implementation under test.

Posture: OAIF 6.0.0 is `CANDIDATE_INTEGRATION` (`authority.json`), production default
untouched; scoring the published cases proves reading fidelity and refusal behaviour only -- it
admits nothing and qualifies nothing (`conformance_claim` disclaimers live in the modules).

Disclosed suite-side mappings (each is the narrowest rule that reproduces every published
verdict in the corpus, and the census tests below fail loudly if a corpus edit breaks it):
- validate/canonical/binding/compose: product entry points
  (`contracts.validate_declaration`, `canonical.*`, `model.composition_findings`,
  `model.binding_disposition`).
- compare: `SAME_DECLARATION` iff identity and the canonical `members` block are equal (version
  and prose are outside declaration identity, per R7-identity-positive), else `NOT_PROVEN`
  (fits 5/5 published compare cases).
- value: structural admission via `contracts.validate_declaration`, then the review-value profile in
  `src/engineering/integration/oaif/review_values.py` (added 2026-12-28; the hex-grammar rule this
  file used to restate in its own body is now a product behaviour with a product diagnostic).
- gates: `src/engineering/integration/oaif/release_gates.py` scores the published pair against the
  const that `schemas/release-gates.schema.json` pins (added 2026-12-28). The token stays unmapped in
  `FORMAT_KINDS` on purpose: a release-gate record is not a contract declaration.
- binding: `model.binding_disposition` grades the member mapping, and
  `release_gates.binding_review` adds the contract-pin leg the published pair turns on.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import pathlib
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

K = importlib.import_module("engineering.integration.oaif.canonical")
M = importlib.import_module("engineering.integration.oaif.model")
S = importlib.import_module("engineering.integration.oaif.contracts")
RG = importlib.import_module("engineering.integration.oaif.release_gates")
RV = importlib.import_module("engineering.integration.oaif.review_values")
C = importlib.import_module("engineering.integration.oaif.conformance")

CONTRACT = REPO / "src" / "engineering" / "integration" / "oaif" / "contract"
CASES_FILE = CONTRACT / "conformance" / "semantic-cases.json"

OPS_CENSUS = {"validate": 21, "compare": 5, "compose": 4, "canonical": 2,
              "binding": 2, "value": 2, "gates": 2}
R1_BASELINE_SHA = "496316193dac6dbb886ddeeb39a16c6898bb10b45c52f14c8d3ed0146c844314"


def strict_json(text: str):
    return json.loads(text, object_pairs_hook=K.unique_dict, parse_int=K.strict_int,
                      parse_float=K.no_number, parse_constant=K.no_number)


def _corpus_documents() -> dict[str, object]:
    """Every contract-tree document the pinned read dialect accepts as an object."""
    docs: dict[str, object] = {}
    for path in sorted(list(CONTRACT.rglob("*.json")) + list(CONTRACT.rglob("*.yaml"))):
        rel = path.relative_to(CONTRACT).as_posix()
        text = path.read_text(encoding="utf-8")
        try:
            value = C.read_source(text, "strict-json" if rel.endswith(".json")
                                  else "restricted-yaml")
        except Exception:
            continue
        if isinstance(value, dict):
            docs[rel] = value
    return docs


DOCS = _corpus_documents()
BY_DIGEST = {K.digest(d): rel for rel, d in DOCS.items()}
CASES = strict_json(CASES_FILE.read_text(encoding="utf-8"))
BY_ID = {case["id"]: case for case in CASES}
BASELINE = BY_ID["R1-positive"]["input"]


class SemanticCorpusTests(unittest.TestCase):
    """The 38 published semantic cases, scored against the product reading paths."""

    def test_the_case_file_is_pinned_and_bounded(self) -> None:
        """Digest pin: these bytes are the ones `authority.json` recorded, and nothing else."""
        drift = C.verify_pinned_bytes()
        self.assertEqual(drift, [], "pinned corpus bytes moved; refusing to score a drifted file")
        self.assertEqual(len(CASES), 38)
        ops: dict[str, int] = {}
        for case in CASES:
            ops[case["operation"]] = ops.get(case["operation"], 0) + 1
        self.assertEqual(ops, OPS_CENSUS, "the case census moved; re-derive every mapping below")

    def test_the_baseline_digest_is_the_one_the_binding_case_pins(self) -> None:
        """Corpus-internal anchor: R1's canonical digest is the sha R10-positive binds to."""
        self.assertEqual(K.digest(BASELINE), R1_BASELINE_SHA)
        self.assertIn(R1_BASELINE_SHA, BY_DIGEST,
                      "the baseline interface is not a corpus document")

    def test_validate_cases_match_their_published_verdicts(self) -> None:
        """ACCEPT iff `validate_declaration` admits with no findings; REFUSE is any refusal."""
        bad = []
        for case in CASES:
            if case["operation"] != "validate":
                continue
            disposition = S.validate_declaration(case["input"])
            got = ("ACCEPT" if disposition["status"] == "VALID_CANDIDATE"
                   and not disposition["findings"] else "REFUSE")
            if got != case["result"]:
                bad.append(f"{case['id']}: published {case['result']}, product {got} "
                           f"({disposition['status']})")
        self.assertEqual(bad, [], "ZARC disagrees with the published validate verdicts")

    def test_negative_cases_refuse_for_the_rule_they_are_named_after(self) -> None:
        """Scenario (b)/(d) provenance leg: each refusal names the offending path or rule.

        A refusal with no locatable diagnostic is a partial refusal: the mandate requires the
        intended rule to be the one that fires. Every negative validate case must carry at least
        one finding or error whose text is attributable (non-empty, path- or keyword-bearing).
        """
        for case in CASES:
            if case["operation"] != "validate" or case["result"] != "REFUSE":
                continue
            disposition = S.validate_declaration(case["input"])
            evidence = list(disposition["errors"]) + list(disposition["findings"]) + \
                [disposition.get("reason") or ""]
            self.assertTrue(any(str(item).strip() for item in evidence),
                            f"{case['id']}: refused without a single diagnostic string")

    def test_canonical_cases_match_their_published_answers(self) -> None:
        """R3-positive is the agreed canonical text; R3-negative is the duplicate-key refusal."""
        positive = BY_ID["R3-positive"]
        blob = K.canonical(K.read_json_source(positive["input"]["source"]))
        self.assertEqual(blob, positive["result"].encode("utf-8"))
        self.assertEqual(len(hashlib.sha256(blob).hexdigest()), 64)
        negative = BY_ID["R3-negative"]
        with self.assertRaises(K.InvalidContract) as caught:
            K.read_json_source(negative["input"]["source"])
        self.assertIn("duplicate key", str(caught.exception))

    def test_compare_cases_match_their_published_dispositions(self) -> None:
        """Declared compare rule (module docstring), scored against all five published cases."""
        for case in CASES:
            if case["operation"] != "compare":
                continue
            candidate = case["input"]
            got = ("SAME_DECLARATION"
                   if (candidate["id"] == BASELINE["id"]
                       and K.canonical(candidate.get("members") or {})
                       == K.canonical(BASELINE.get("members") or {}))
                   else "NOT_PROVEN")
            self.assertEqual(got, case["result"], f"{case['id']}: compare rule disagrees")

    def test_composition_cases_match_their_published_results(self) -> None:
        """Scenario (i): exact pins, declared dependencies, unresolved obligations visible.

        Mapping: RESOLVED iff every pinned contract document is found by digest and
        `composition_findings` is empty; UNRESOLVED iff every pin is found but obligations
        remain open (findings non-empty); REFUSE iff a pinned contract cannot be supplied from
        the pinned corpus at all.
        """
        for case in CASES:
            if case["operation"] != "compose":
                continue
            composition = case["input"]
            pins = [pin["sha256"] for pin in composition["contracts"].values()]
            supplied = [DOCS[BY_DIGEST[h]] for h in pins if h in BY_DIGEST]
            findings = M.composition_findings(composition, supplied, digest_of=K.digest)
            complete = len(supplied) == len(pins)
            got = ("REFUSE" if not complete
                   else "RESOLVED" if not findings else "UNRESOLVED")
            self.assertEqual(got, case["result"], f"{case['id']}: composition result disagrees; "
                           f"findings={findings[:2]}")

    def test_binding_cases_match_their_published_verdicts_and_declare_limits(self) -> None:
        """Scenario (h): pin fidelity discriminates; the disposition states its own limits."""
        positive = BY_ID["R10-positive"]
        negative = BY_ID["R10-negative"]
        self.assertEqual(positive["input"]["contract"]["sha256"], K.digest(BASELINE))
        self.assertNotIn(negative["input"]["contract"]["sha256"], BY_DIGEST,
                         "the published negative pin unexpectedly resolves")
        for case in (positive, negative):
            resolution = case["input"]["contract"]["sha256"] in BY_DIGEST
            self.assertEqual("ACCEPT" if resolution else "REFUSE", case["result"],
                             f"{case['id']}: pin-resolution rule disagrees with the corpus")
        disposition = M.binding_disposition(BASELINE, positive["input"])
        self.assertEqual(disposition["status"], "VALID_REVIEW_RECORD")
        self.assertEqual(disposition["wire_equivalence"], "NOT_ASSESSED")
        self.assertEqual(disposition["blocked_required_members"], ["temperature"])

    def test_value_cases_match_their_published_verdicts(self) -> None:
        """Both cases are structurally admitted; the published REFUSE is the review-value leg.

        Rewritten 2026-12-28. This method used to restate the hex-octet-pair grammar in the test
        body because ZARC had no product-side value evaluator, and
        `docs/governance/wp13-paired-matrix-2026-12-28.json` row f carried that as a named gap. The
        rule now lives in `src/engineering/integration/oaif/review_values.py`, so the assertion here
        is the weaker-looking but stronger-positioned one: the product's verdict agrees with the
        published verdict, and the structural leg is still admitted rather than refused.
        """
        positive = BY_ID["R11-positive"]
        negative = BY_ID["R11-negative"]
        self.assertEqual(S.validate_declaration(positive["input"])["kind"], "value")
        self.assertEqual(S.validate_declaration(negative["input"])["kind"], "value")
        self.assertTrue(K.canonical(positive["input"]) != K.canonical(negative["input"]))
        for case in (positive, negative):
            review = RV.review_value_review(BASELINE, case["input"])
            self.assertEqual({"ACCEPT": "REVIEW_VALUE_CONSISTENT",
                              "REFUSE": "REVIEW_VALUE_REFUSED"}[case["result"]], review["status"],
                             f"{case['id']}: the product review-value leg disagrees with the corpus")

    def test_the_gates_leg_is_now_scored_and_stays_out_of_the_declaration_path(self) -> None:
        """The published gate pair is scored; the governance record is still not a declaration kind.

        Rewritten 2026-12-28, as this method instructed itself to be: it pinned a measured gap and
        said that if a later lane admitted the leg the assertion must become a real scorer rather
        than be deleted. `release_gates.release_gate_review` is that scorer, and it deliberately does
        NOT add `oaif.contract-release/1` to `FORMAT_KINDS` — a release-gate record is not a contract
        declaration, so admitting it there would run declaration semantics over bytes that carry no
        members. Both halves are asserted: the pair separates, the category holds.
        """
        self.assertIsNone(S.FORMAT_KINDS.get("oaif.contract-release/1"))
        for case_id in ("R12-positive", "R12-negative"):
            disposition = S.validate_declaration(BY_ID[case_id]["input"])
            self.assertEqual(disposition["status"], "REFUSED")
            self.assertIn("unmapped format token", disposition["reason"])
            review = RG.release_gate_review(BY_ID[case_id]["input"])
            self.assertEqual({"ACCEPT": "GATE_RECORD_CONSISTENT",
                              "REFUSE": "GATE_RECORD_REFUSED"}[BY_ID[case_id]["result"]],
                             review["status"], f"{case_id}: the gate leg disagrees with the corpus")

    def test_the_binding_pair_is_separated_by_the_pin_leg_not_by_the_mapping_leg(self) -> None:
        """Row h's second half: `binding_disposition` alone cannot see the pin it is graded on."""
        positive = RG.binding_review(BASELINE, BY_ID["R10-positive"]["input"],
                                     resolved_digests=set(BY_DIGEST))
        negative = RG.binding_review(BASELINE, BY_ID["R10-negative"]["input"],
                                     resolved_digests=set(BY_DIGEST))
        self.assertEqual(positive["status"], "VALID_REVIEW_RECORD")
        self.assertEqual(negative["status"], "CONTRACT_PIN_UNRESOLVED")
        self.assertEqual(M.binding_disposition(BASELINE, BY_ID["R10-negative"]["input"])["status"],
                         positive["status"],
                         "the model leg is unchanged; the pin leg is what separates the pair")


if __name__ == "__main__":
    unittest.main()
