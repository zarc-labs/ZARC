# SPDX-License-Identifier: Apache-2.0
"""WP13 row b (ZARC half): the paired admission envelope connects Studio and ZARC.

`admission_envelope` wraps a base/edited declaration pair in a versioned, digest-bound record
that says whether an edit touched only what it was supposed to change -- the connective act row b
measures as missing. These tests build the base document from this package's ZARC-pinned corpus
(`contracts.example`) and derive the edited one by explicit single-member mutation; the
Studio-authored variant of the same envelope arrives through the paired job.

Real fixtures, not invented documents: expected answers come from declarations the pinned OAIF
6.0.0 corpus ships, so the fixture lineage row b cares about is honest. The envelope's key set is
pinned exactly, so a future field added to the contract turns a test red instead of silently
diverging from the Studio reader. This reviews and certifies nothing; every record it reads carries
`conformance_claim: NONE`.
"""
from __future__ import annotations

import copy
import json
import pathlib
import unittest

from engineering.integration.oaif import contracts
from engineering.local_exchange.serialization import sha256_object

# The statuses `validate_declaration` may hold that are NOT a clean candidate -- a caller cannot
# treat any of them as a pass. VALID_CANDIDATE is the only affirmative (and still unapproved) one.
REFUSAL_STATUSES = {"REFUSED", "INVALID", "SEMANTIC_FINDINGS"}

# The envelope's contract, verbatim: the Studio reader is coded against exactly this key set.
ENVELOPE_KEYS = {
    "schema", "base_digest", "edited_digest", "changed_paths", "intended_changes",
    "unintended_changes", "stable_unrelated", "dispositions", "refusals",
    "conformance_claim", "production_default_changed", "release",
}


class AdmissionEnvelopeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        # A genuine interface declaration from the pinned corpus (schema-verifiable at release 6.0.0).
        cls.base = contracts.example("examples/temperature.json")
        # A single declared member name that exists in this fixture, for mutation targets.
        cls.member = sorted(cls.base["members"])[0]

    def _single_member_edit(self, description: str) -> dict:
        edited = copy.deepcopy(self.base)
        edited["members"][self.member]["description"] = description
        return edited

    def test_clean_declared_member_edit_is_stable(self) -> None:
        path = f"members.{self.member}.description"
        edited = self._single_member_edit("changed by the paired admission lane")
        env = contracts.admission_envelope(self.base, edited, intended=[path])
        self.assertTrue(env["stable_unrelated"], env["unintended_changes"])
        self.assertEqual(env["unintended_changes"], [])
        self.assertEqual(env["changed_paths"], [path])
        self.assertEqual(env["intended_changes"], [path])
        self.assertNotEqual(env["base_digest"], env["edited_digest"])
        # both dispositions are genuine candidates, verbatim (not summarised): they carry the full
        # validate_declaration shape including kind and conformance_claim.
        for doc in ("base", "edited"):
            disposition = env["dispositions"][doc]
            self.assertIn("kind", disposition)
            self.assertIn("conformance_claim", disposition)
            self.assertEqual(disposition["conformance_claim"], "NONE")

    def test_every_disposition_states_the_paired_key_set(self) -> None:
        """The paired Studio reader reports an adverse verdict against the same keys.

        `studio/oaif5-admission-pair.mjs` validates a disposition against `DISPOSITION_KEYS`,
        which includes `semantic_rules`. A ZARC disposition that stopped early used to omit it, so
        the reader had to infer a meaning for an absent key on exactly the rows where the meaning
        matters. Each stop point now states the layer it stopped at.
        """
        keys = {"status", "kind", "errors", "findings", "semantic_rules", "conformance_claim",
                "partial_conformance"}
        cases = (
            # Deliberately not shaped like an OAIF `name/x.y.z` format token: the RI-13 census
            # (`tooling/verification/oaif200_token_census.py`) requires every token-shaped string
            # in a tracked file to hold a row in the legacy-token register.
            ("unmapped format value", {"format": "zarc-test-unmapped-value"}, None, {}),
            ("kind with no pinned schema", {"format": "oaif/3.0.0"}, "no_such_kind", {}),
            ("structurally invalid", {"format": "oaif.value/4.0.0"}, None, {}),
            ("semantic layer refused", self.base, "interface", {"profiles": {"bogus": 1}}),
        )
        for label, document, kind, kwargs in cases:
            with self.subTest(case=label):
                disposition = contracts.validate_declaration(document, kind=kind, **kwargs)
                self.assertNotEqual(disposition["status"], "VALID_CANDIDATE", disposition)
                self.assertFalse(keys - set(disposition), sorted(keys - set(disposition)))
                self.assertEqual(disposition["semantic_rules"], "NOT_REACHED", disposition)
                self.assertEqual(disposition["conformance_claim"], "NONE")

    def test_digests_are_64_char_lowercase_hex(self) -> None:
        env = contracts.admission_envelope(self.base, self._single_member_edit("x"), intended=[])
        for key in ("base_digest", "edited_digest"):
            digest = env[key]
            self.assertEqual(len(digest), 64, key)
            self.assertEqual(digest, digest.lower())
            self.assertTrue(all(c in "0123456789abcdef" for c in digest), key)
        # The digest is the repo's own canonical SHA-256, so Studio and ZARC compare one definition.
        self.assertEqual(env["base_digest"], sha256_object(self.base))

    def test_undeclared_collateral_change_is_flagged(self) -> None:
        declared = f"members.{self.member}.description"
        edited = self._single_member_edit("changed by the paired admission lane")
        edited["version"] = "9.9.9"  # collateral, undeclared
        env = contracts.admission_envelope(self.base, edited, intended=[declared])
        self.assertFalse(env["stable_unrelated"])
        self.assertIn("version", env["unintended_changes"])
        self.assertNotIn("version", env["intended_changes"])
        self.assertIn(declared, env["intended_changes"])
        # changed_paths is the union: declared + collateral, sorted.
        self.assertEqual(env["changed_paths"], sorted({declared, "version"}))

    def test_structurally_invalid_edited_document_carries_refusal_location(self) -> None:
        # Break a member structurally (required field dropped) while keeping the format token, so the
        # disposition is INVALID (grammar) rather than REFUSED (unclassifiable kind).
        edited = copy.deepcopy(self.base)
        edited["members"][self.member].pop("access", None)
        env = contracts.admission_envelope(self.base, edited,
                                           intended=[f"members.{self.member}.access"])
        disposition = env["dispositions"]["edited"]
        self.assertIn(disposition["status"], REFUSAL_STATUSES)
        edited_refusals = [r for r in env["refusals"] if r["document"] == "edited"]
        self.assertTrue(edited_refusals, "no refusals carried for the invalid edited document")
        # Grammar errors from validate.py are location-prefixed strings; provenance must survive.
        located = [r for r in edited_refusals if r["origin"] == "error" and r["location"]]
        self.assertTrue(located, [r["location"] for r in edited_refusals])
        self.assertTrue(located[0]["location"].startswith("$"), located[0]["location"])
        for record in edited_refusals:
            self.assertEqual(set(record), {"document", "origin", "detail", "location"})
            self.assertIn(record["origin"], {"status", "error", "finding"})

    def test_semantic_findings_are_reported_without_inventing_a_pass(self) -> None:
        # Structurally valid (the schema allows any type-name string) but semantically unresolved.
        edited = copy.deepcopy(self.base)
        edited["members"][self.member]["type"] = "nosuchtype"
        env = contracts.admission_envelope(self.base, edited, intended=[f"members.{self.member}.type"])
        disposition = env["dispositions"]["edited"]
        self.assertIn(disposition["status"], REFUSAL_STATUSES)
        self.assertNotEqual(disposition["status"], "VALID_CANDIDATE")
        self.assertTrue(disposition["findings"], "expected semantic findings")
        finding_refusals = [r for r in env["refusals"]
                            if r["document"] == "edited" and r["origin"] == "finding"]
        self.assertTrue(finding_refusals)
        # Reporting findings must not smuggle in a claim of approval.
        self.assertEqual(env["conformance_claim"], "NONE")
        self.assertEqual(env["dispositions"]["base"]["status"], "VALID_CANDIDATE")

    def test_determinism_and_pinned_key_set(self) -> None:
        edited = self._single_member_edit("determinism probe")
        first = contracts.admission_envelope(self.base, edited,
                                             intended=[f"members.{self.member}.description"])
        second = contracts.admission_envelope(self.base, edited,
                                              intended=[f"members.{self.member}.description"])
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True))
        # sort_keys really applied: the canonical serialisation is byte-identical, and re-encoding
        # the envelope without sorted keys still round-trips to the same sorted form.
        self.assertEqual(json.dumps(first, sort_keys=True),
                         json.dumps(json.loads(json.dumps(first)), sort_keys=True))
        # Pin the contract: a future field added to the envelope turns this red and forces re-agreement.
        self.assertEqual(set(first), ENVELOPE_KEYS,
                         f"envelope key set drifted: extra={set(first) - ENVELOPE_KEYS} "
                         f"missing={ENVELOPE_KEYS - set(first)}")
        self.assertEqual(first["schema"], "zarc-admission/1")

    def test_clean_admission_keeps_the_candidate_posture(self) -> None:
        path = f"members.{self.member}.description"
        env = contracts.admission_envelope(self.base, self._single_member_edit("posture probe"),
                                           intended=[path])
        # Fully clean admission, yet the posture literals are fixed.
        self.assertTrue(env["stable_unrelated"])
        self.assertEqual(env["dispositions"]["edited"]["status"], "VALID_CANDIDATE")
        self.assertEqual(env["conformance_claim"], "NONE")
        self.assertIs(env["production_default_changed"], False)
        # `release` reports the pinned OAIF release, never a hard-coded drift-prone literal here.
        self.assertEqual(env["release"], contracts.pin_authority()["release"])

    def test_never_raises_on_garbage_inputs(self) -> None:
        garbage = [None, [1, 2, 3], "a string", 3.5, {"nested": {"f": float("nan")}}, {1, 2}]
        for value in garbage:
            with self.subTest(value=repr(value)):
                env = contracts.admission_envelope(value, self.base)
                self.assertEqual(set(env), ENVELOPE_KEYS)
                self.assertEqual(env["conformance_claim"], "NONE")
                self.assertIs(env["production_default_changed"], False)
                # a non-dict subject cannot be admitted, so its disposition carries a refusal.
                self.assertIn(env["dispositions"]["base"]["status"], REFUSAL_STATUSES)
                self.assertTrue(env["refusals"])
        # A document that cannot be canonicalised (NaN float) records the sentinel, not a crash.
        uncanonical = contracts.admission_envelope({"f": float("nan")}, self.base)
        self.assertEqual(uncanonical["base_digest"], "UNCANONICAL")

    def test_top_level_type_change_reports_a_sane_root_path(self) -> None:
        # base is an object, edited is a scalar: no dotted member changed, the whole subject did.
        env = contracts.admission_envelope(self.base, "not a document", intended=[])
        self.assertIn("", env["changed_paths"])
        self.assertFalse(env["stable_unrelated"])
        self.assertIn("", env["unintended_changes"])
        self.assertEqual(env["dispositions"]["edited"]["status"], "REFUSED")

    def test_envelope_is_pure_and_does_not_mutate_inputs(self) -> None:
        snapshot = copy.deepcopy(self.base)
        edited = self._single_member_edit("mutation guard")
        edited_snapshot = copy.deepcopy(edited)
        contracts.admission_envelope(self.base, edited, intended=["whatever"])
        self.assertEqual(self.base, snapshot)
        self.assertEqual(edited, edited_snapshot)


if __name__ == "__main__":
    unittest.main()
