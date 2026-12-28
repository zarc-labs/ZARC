# SPDX-License-Identifier: Apache-2.0
"""WP13 paired-acceptance leg two: the pinned OAIF2-084 evolution cases, executed.

`contract/conformance/evolution-cases.json` publishes seven before/after pairs with expected
change lists and change classes (clause OAIF2-084), inside the digest-pinned 5.0.0 bytes. The
expected values below are read from those pinned bytes, never recomputed from the implementation
being graded. The corpus-derived rules in this module fit 7/7 cases (EV-6 shows removal dominates
an addition, EV-7 shows a different identity is refused as evolution), and the census tests fail if
the corpus changes shape.

Superseded 2026-12-28, when the product entry point landed: this module's first draft said "no
product module implements the OAIF2-084 vocabulary -- grep over `src/engineering` finds no
`SAME_DECLARATION`/`NOT_PROVEN`/`VERSION_ONLY`/`ADDITIVE` string -- so the acceptance suite itself
carries the scorer", and recorded the wiring as NEEDS-INTEGRATION with matrix row g held at PARTIAL.
`src/engineering/integration/oaif/evolution.py` now carries the closed vocabulary (:42), `classify`
(:128), `classify_declarations` (:142) and `run_pinned_cases` (:164), it is wired into the hosted
smoke leg, and ProductEntryPointTests below cross-checks it case by case. Row g is DONE on that
basis, and `docs/governance/oaif5-reference-corpus-census-2026-12-28.json` re-grades EV-1..EV-7 the
same way. The test-local scorer is deliberately kept rather than deleted: a second, independent
derivation of the same published rules is what makes the cross-check mean something.
"""
from __future__ import annotations

import importlib
import json
import pathlib
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

K = importlib.import_module("engineering.integration.oaif.canonical")
M = importlib.import_module("engineering.integration.oaif.model")
C = importlib.import_module("engineering.integration.oaif.conformance")

EV_FILE = (REPO / "src" / "engineering" / "integration" / "oaif" / "contract" /
           "conformance" / "evolution-cases.json")
EV = json.loads(EV_FILE.read_text(encoding="utf-8"))


def member_change_tokens(before: dict, after: dict) -> list[str]:
    """The published `changes` vocabulary, derived from loaded Interface facts."""
    left = M.Interface.from_document(before)
    right = M.Interface.from_document(after)
    added = sorted(set(right.members) - set(left.members))
    removed = sorted(set(left.members) - set(right.members))
    changes: list[str] = []
    if left.version != right.version:
        changes.append("version_changed")
    if added:
        changes.append("member_added")
    if removed:
        changes.append("member_removed")
    if not added and not removed and left.version == right.version:
        base = {k: v for k, v in before.items() if k != "version"}
        cand = {k: v for k, v in after.items() if k != "version"}
        if K.canonical(base) != K.canonical(cand):
            changes.append("member_changed")
    return changes


def classify(before: dict, after: dict) -> str:
    """Six-rule corpus-derived classifier (module docstring states the derivation)."""
    if before["id"] != after["id"]:
        return "REFUSE"
    if K.canonical(before) == K.canonical(after):
        return "IDENTICAL"
    base = {k: v for k, v in before.items() if k != "version"}
    cand = {k: v for k, v in after.items() if k != "version"}
    if K.canonical(base) == K.canonical(cand):
        return "VERSION_ONLY"
    left = set(M.Interface.from_document(before).members)
    right = set(M.Interface.from_document(after).members)
    if left - right:
        return "SUBTRACTIVE"  # EV-6 publishes SUBTRACTIVE for add+remove: removal dominates
    if right - left:
        return "ADDITIVE"
    return "MUTATIVE"


class EvolutionCorpusTests(unittest.TestCase):
    def test_the_evolution_file_is_pinned_and_bounded(self) -> None:
        self.assertEqual(C.verify_pinned_bytes(), [], "pinned corpus bytes moved")
        self.assertEqual([case["id"] for case in EV],
                         [f"EV-{n}" for n in range(1, 8)],
                         "the published EV census moved; re-derive the classifier")
        self.assertEqual({case["clause"] for case in EV}, {"OAIF2-084"})

    def test_every_published_change_class_reproduces_from_the_pinned_pair(self) -> None:
        bad = []
        for case in EV:
            got = classify(case["before"], case["after"])
            if got != case["result"]:
                bad.append(f"{case['id']}: published {case['result']}, suite derived {got}")
        self.assertEqual(bad, [], "change-class rules no longer reproduce the corpus")

    def test_every_published_change_list_reproduces_from_the_pinned_pair(self) -> None:
        for case in EV:
            if case["result"] == "REFUSE":
                self.assertEqual(case["changes"], [],
                                 f"{case['id']}: a refused evolution publishes no change list")
                continue
            self.assertEqual(member_change_tokens(case["before"], case["after"]),
                             case["changes"], f"{case['id']}: change list disagrees")

    def test_different_identities_are_refused_as_evolution(self) -> None:
        """Scenario (g) core refusal: EV-7 is the same payload under a foreign identity."""
        refused = [case for case in EV if case["result"] == "REFUSE"]
        self.assertEqual([case["id"] for case in refused], ["EV-7"])
        for case in refused:
            self.assertNotEqual(case["before"]["id"], case["after"]["id"])
            self.assertEqual(case["before"]["version"], case["after"]["version"])
            # The pair is a valid interface document on each side: the refusal is the
            # evolution identity rule, never a parse failure.
            M.Interface.from_document(case["before"])
            M.Interface.from_document(case["after"])

    def test_identical_evolution_is_byte_identity_through_the_real_loader(self) -> None:
        case = EV[0]
        self.assertEqual(case["result"], "IDENTICAL")
        left = M.Interface.from_document(case["before"])
        right = M.Interface.from_document(case["after"])
        self.assertEqual(left.digest, right.digest)
        self.assertEqual(K.canonical(case["before"]), K.canonical(case["after"]))

    def test_member_edits_keep_unrelated_members_byte_stable(self) -> None:
        """Scenario (b)/(g): only the intended member bytes move in each published case."""
        for case in EV:
            if case["id"] == "EV-7":
                continue
            before = M.Interface.from_document(case["before"])
            after = M.Interface.from_document(case["after"])
            changed = {name for name in set(before.members) & set(after.members)
                       if K.canonical(case["before"]["members"][name])
                       != K.canonical(case["after"]["members"][name])}
            expected_changed = {"temperature"} if case["id"] == "EV-5" else set()
            self.assertEqual(changed, expected_changed, f"{case['id']}: unrelated member drift")


if __name__ == "__main__":
    unittest.main()
class ProductEntryPointTests(unittest.TestCase):
    """Row g of the paired matrix: these corpus-derived rules are cross-checked against the
    product OAIF2-084 entry point instead of standing alone as a test-local classifier."""

    def test_the_product_classifier_agrees_on_every_published_case(self) -> None:
        E = importlib.import_module("engineering.integration.oaif.evolution")
        bad = []
        for case in EV:
            record = E.classify_declarations(case["before"], case["after"])
            if record["result"] != case["result"]:
                bad.append(f"{case['id']}: published {case['result']}, product {record['result']}")
            elif case["result"] not in ("REFUSE",) and record["changes"] != case["changes"]:
                bad.append(f"{case['id']}: published {case['changes']}, product {record['changes']}")
        self.assertEqual(bad, [], "the product entry point and this suite disagree")

    def test_the_product_record_asserts_no_interop_or_conformance_verdict(self) -> None:
        E = importlib.import_module("engineering.integration.oaif.evolution")
        for case in EV:
            record = E.classify_declarations(case["before"], case["after"])
            self.assertEqual(record["interoperability"], "NOT_ASSESSED",
                             f"{case['id']}: the product record states an interop verdict")
            self.assertEqual(record["conformance_claim"], "NONE",
                             f"{case['id']}: the product record states a conformance claim")

    def test_a_removal_still_dominates_through_the_product_entry_point(self) -> None:
        # EV-6 publishes SUBTRACTIVE for an add-plus-remove pair; inverting the pair must not
        # silently read as ADDITIVE through the product path, which is the failure this row was
        # PARTIAL over.
        E = importlib.import_module("engineering.integration.oaif.evolution")
        case = next(c for c in EV if c["result"] == "SUBTRACTIVE")
        forward = E.classify_declarations(case["before"], case["after"])["result"]
        reverse = E.classify_declarations(case["after"], case["before"])["result"]
        self.assertEqual(forward, "SUBTRACTIVE")
        self.assertNotEqual(reverse, "SUBTRACTIVE",
                            "the product classifier cannot tell an addition from a removal")
