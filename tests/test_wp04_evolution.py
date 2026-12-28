# SPDX-License-Identifier: Apache-2.0
"""WP04 pins for OAIF2-084 evolution classes and their separation from comparison status.

The seven cases in the pinned corpus (`conformance/evolution-cases.json`, upstream bytes hashed
by the authority record) exercise IDENTICAL, VERSION_ONLY, ADDITIVE, SUBTRACTIVE, MUTATIVE, mixed
addition/removal precedence and different-id refusal. This file scores `evolution.py` against
those published expectations and pins the two laws the clause states around them: subtraction
outranks addition, and no change class is ever an interoperability verdict. Comparison status
("does the peer see the same pinned release") lives in `contracts.candidate_comparison` and the
specification says it "does not substitute for this classification"; the record shapes are pinned
to stay disjoint here.

Case expectations are published upstream bytes (real contract evidence); every other document is
a labelled fixture.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from engineering.integration.oaif import contracts, evolution  # noqa: E402

PUBLISHED_CLASSES = {
    "EV-1": "IDENTICAL", "EV-2": "VERSION_ONLY", "EV-3": "ADDITIVE", "EV-4": "SUBTRACTIVE",
    "EV-5": "MUTATIVE", "EV-6": "SUBTRACTIVE", "EV-7": "REFUSE",
}


def _decl(**override) -> dict:
    base = {
        "format": "oaif/3.0.0", "id": "org.example.wp04", "version": "1.0.0",
        "description": "fixture before-side",
        "members": {"temperature": {"kind": "property", "type": "float32", "access": "read",
                                    "unit": "Cel", "range": ["-40", "85"]}},
    }
    base.update(override)
    return base


class PinnedCaseTests(unittest.TestCase):
    def test_the_classifier_reproduces_every_published_case(self):
        report = evolution.run_pinned_cases()
        # RED guard: any change to classify() precedence, the diff sections or the refusal rule
        # moves `failures` away from empty; the census pins the denominator.
        self.assertEqual(report["failures"], [])
        self.assertEqual(report["cases"], 7)
        self.assertEqual(report["classes"], PUBLISHED_CLASSES)

    def test_the_runner_stays_on_the_pinned_candidate_release(self):
        report = evolution.run_pinned_cases()
        self.assertEqual(report["release"], "6.0.0")
        self.assertEqual(report["source_commit"], "154a7585881b06a0e45547a9b7536eec277e62d3")

    def test_the_runner_claims_nothing_beyond_the_classes(self):
        report = evolution.run_pinned_cases()
        self.assertEqual(report["conformance_claim"], "NONE")
        self.assertIn("Not a compatibility verdict", report["note"])


class PrecedenceAndVocabularyTests(unittest.TestCase):
    def test_subtraction_takes_precedence_over_addition(self):
        after = _decl(members={"hum": {"kind": "event", "type": "uint16"}})
        record = evolution.classify_declarations(_decl(), after)
        # RED guard: dropping the `_removed` precedence branch would report ADDITIVE.
        self.assertEqual(record["changes"], ["member_added", "member_removed"])
        self.assertEqual(record["result"], "SUBTRACTIVE")

    def test_removal_beats_mutation_too(self):
        after = _decl(members={})
        record = evolution.classify_declarations(_decl(types={"N": {"kind": "scalar",
                                                                    "base": "float32"}}), after)
        self.assertEqual(record["result"], "SUBTRACTIVE")
        self.assertIn("type_removed", record["changes"])

    def test_class_ladder_over_the_closed_vocabulary(self):
        cases = [
            (_decl(version="1.0.1"), ["version_changed"], "VERSION_ONLY"),
            (_decl(members=dict(_decl()["members"], extra={"kind": "event", "type": "uint8"})),
             ["member_added"], "ADDITIVE"),
            (_decl(members={"temperature": {"kind": "property", "type": "float64",
                                           "access": "read"}}), ["member_changed"], "MUTATIVE"),
            (_decl(profiles=["embedded"], facets={}), ["profile_added"], "ADDITIVE"),
            (_decl(facets={"timing": {"class": "hard"}}), ["facet_added"], "ADDITIVE"),
            (_decl(facets={"timing": {"class": "hard"}}, profiles=["core_fixture_note"]),
             ["facet_added", "profile_added"], "ADDITIVE"),
            (_decl(description="changed wording"), ["other_changed"], "MUTATIVE"),
            (_decl(version="1.0.1", description="changed wording"),
             ["version_changed", "other_changed"], "MUTATIVE"),
        ]
        for after, changes, result in cases:
            with self.subTest(result=result, after=sorted(after)):
                record = evolution.classify_declarations(_decl(), after)
                self.assertEqual(record["changes"], changes)
                self.assertEqual(record["result"], result)
                self.assertTrue(set(record["changes"]) <= set(evolution.CHANGE_VOCABULARY))

    def test_facet_mutation_and_fan_out_naming(self):
        before = _decl(types={"N": {"kind": "scalar", "base": "float32"}},
                       members={"temperature": {"kind": "property", "type": "N", "access": "read"}})
        after = _decl(types={"N": {"kind": "scalar", "base": "float64"}},
                      members={"temperature": {"kind": "property", "type": "N", "access": "read"}})
        record = evolution.classify_declarations(before, after)
        self.assertEqual(record["changes"], ["type_changed"])
        # RED guard: the reference fan-out naming in _references (slot-exact, not substring).
        self.assertEqual(record["referenced_by"], ["members.temperature"])


class DifferentIdRefusalTests(unittest.TestCase):
    def test_two_ids_are_two_interfaces_not_evolution(self):
        record = evolution.classify_declarations(_decl(), _decl(id="org.example.other"))
        # RED guard: the id-equality precondition; without it this would classify as other_changed.
        self.assertEqual(record["result"], "REFUSE")
        self.assertEqual(record["changes"], [])
        self.assertEqual(record["before_id"], "org.example.wp04")
        self.assertEqual(record["after_id"], "org.example.other")

    def test_missing_id_or_non_object_input_is_refused_as_an_error(self):
        with self.assertRaises(evolution.EvolutionError):
            evolution.classify_declarations({"version": "1.0.0"}, _decl())
        with self.assertRaises(evolution.EvolutionError):
            evolution.classify_declarations(_decl(), ["not", "an", "object"])


class SeparationFromComparisonTests(unittest.TestCase):
    def test_no_change_class_carries_an_interoperability_field(self):
        for case in ({"before": _decl(), "after": _decl()},
                     {"before": _decl(), "after": _decl(version="2.0.0")},
                     {"before": _decl(), "after": _decl(members={})},
                     {"before": _decl(), "after": _decl(members={"a": {"kind": "event",
                                                                      "type": "uint8"}})}):
            record = evolution.classify_declarations(case["before"], case["after"])
            self.assertEqual(record["interoperability"], "NOT_ASSESSED")
            self.assertEqual(record["conformance_claim"], "NONE")
            for forbidden in ("compatible", "compatibility", "interoperable", "compatible_version"):
                self.assertNotIn(forbidden, record)

    def test_change_classes_do_not_leak_into_version_only_comparison(self):
        # A VERSION_ONLY evolution says nothing about whether two consumers see the same pinned
        # release; candidate_comparison answers that over edition axes and never mentions classes.
        surface = contracts.load_surface()
        comparison = contracts.candidate_comparison(surface, surface)
        self.assertNotIn("result", comparison)
        self.assertNotIn("changes", comparison)
        self.assertEqual(comparison["conformance_claim"], "NONE")
        self.assertTrue(comparison["compatible"])
        record = evolution.classify_declarations(_decl(), _decl(version="1.0.1"))
        self.assertEqual(record["result"], "VERSION_ONLY")
        self.assertTrue(set(record) & {"id", "changes", "result", "interoperability"})
        self.assertFalse({"release", "interface_format", "profile"} & set(record))

    def test_classification_is_input_preserving(self):
        before, after = _decl(), _decl(version="1.0.1")
        before_copy, after_copy = dict(before), dict(after)
        evolution.classify_declarations(before, after)
        # RED guard: an in-place normalisation would mutate the declaration being reviewed.
        self.assertEqual((before, after), (before_copy, after_copy))


if __name__ == "__main__":
    unittest.main()
