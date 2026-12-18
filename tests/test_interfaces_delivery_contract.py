# SPDX-License-Identifier: Apache-2.0
"""The published delivery contract must refuse what the ZARC verifier refuses.

IFC-DEF-005 is that ``interfaces/schemas/engineering-exchange/delivery.json`` was weaker than the
contract the producer and the standalone recipient verifier actually enforce. This module pins the
closed half in both directions and pins the residue as a measured gap:

  * real ``run_demo`` producer output is admitted by the schema and by
    ``exchange_recipient_verifier.verify_delivery`` (positive regression, no hand-written shape);
  * every mutated delivery the recipient verifier refuses for a reason the schema now encodes is
    also refused by the schema (negative fixture);
  * the mutations the shared dialect still cannot express are recorded as admitted by the schema
    with the verifier's refusal reason, so closing one of them has to break this test rather than
    drift out of the manifest silently;
  * the schema uses no keyword outside ``_ALLOWED`` in
    :mod:`engineering.local_exchange.json_schema`, and none of ``if``, ``then``, ``else``,
    ``prefixItems``, ``contains``, ``propertyNames``, ``dependentSchemas`` or ``not``, which are the
    constructs the residue would need and which neither the platform validator nor the ZARC-Studio
    port ``contracts/schema-subset.mjs`` implements.
"""
import copy
import json
from pathlib import Path
import unittest

from engineering.local_exchange.json_schema import _ALLOWED, validate
from engineering.local_exchange.one_to_many import FIXTURES, PROFILES, run_demo
from engineering.tooling.studio.exchange_recipient_verifier import digest, verify_delivery

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "interfaces" / "schemas" / "engineering-exchange" / "delivery.json"
KEYWORDS_OUTSIDE_SHARED_DIALECT = {
    "if", "then", "else", "prefixItems", "contains", "propertyNames", "dependentSchemas", "not",
}


def build_delivery(envelope):
    return {
        "schema": "synthetic.one-to-many-delivery/1",
        "required_capabilities": ["declared-limit-check", "sha256-pin", "scoped-synthetic-observation"],
        "record_envelope": envelope,
    }


def re_seal(delivery):
    """Re-apply the producer sealing so a mutation is refused for its own rule, not for a digest."""
    record = delivery["record_envelope"]["record"]
    for check in record["checks"]:
        for slot in ("baseline", "observation"):
            check[slot]["record_sha256"] = digest(check[slot]["record"])
    delivery["record_envelope"]["record_sha256"] = digest(record)
    return delivery


def observation(delivery, index=0, slot="observation"):
    return delivery["record_envelope"]["record"]["checks"][index][slot]["record"]


class DeliveryContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        cls.profiles = {row["recipient_id"]: row for row in
                        json.loads(PROFILES.read_text(encoding="utf-8"))["profiles"]}
        result = run_demo(FIXTURES / "supplier-workspace", PROFILES, FIXTURES / "cases" / "H0-03.json")
        cls.recipients = {row["record"]["recipient_id"]: row
                          for row in result["evidence"]["record"]["recipient_records"]}

    def base(self, recipient="OEM-A"):
        return build_delivery(copy.deepcopy(self.recipients[recipient]))

    def mutate(self, edit, recipient="OEM-A"):
        """Mutate real producer output, then re-seal exactly as the producer seals."""
        delivery = self.base(recipient)
        edit(delivery)
        return re_seal(delivery)

    def refuse(self, delivery):
        """Run the real standalone recipient verifier; return its verdict."""
        source = delivery["record_envelope"]["record"]["source_manifest_sha256"]
        recipient = delivery["record_envelope"]["record"]["recipient_id"]
        try:
            verify_delivery(delivery, self.profiles[recipient], digest(delivery), source)
        except ValueError as exc:
            return f"refused: {exc}"
        return "accepted"

    def test_valid_producer_delivery_passes_schema_and_verifier(self):
        for recipient in sorted(self.recipients):
            delivery = self.base(recipient)
            with self.subTest(recipient=recipient):
                self.assertEqual(validate(delivery, self.schema), [])
                self.assertEqual(self.refuse(delivery), "accepted")

    def test_every_check_kind_pairing_the_verifier_enforces_is_now_published(self):
        # CHECKS in one_to_many.py and in exchange_recipient_verifier.py agree on these pairings.
        for field, value in (("comparison", "min"), ("unit", "ratio"),
                             ("dependency", "ITM-INV-001.peak_efficiency")):
            delivery = self.mutate(lambda d: observation(d).__setitem__(field, value))
            with self.subTest(field=field):
                self.assertIn("observation scope mismatch", self.refuse(delivery))
                self.assertTrue(validate(delivery, self.schema), "schema admits a crossed check kind")

    def test_a_check_element_must_seal_observations_of_its_own_kind(self):
        delivery = self.mutate(
            lambda d: d["record_envelope"]["record"]["checks"][1].__setitem__("check_id", "CHECK-CHARGE"))
        self.assertIn("check scope mismatch", self.refuse(delivery))
        self.assertTrue(validate(delivery, self.schema),
                        "schema admits a check row that disagrees with its own records")

    def test_result_and_value_are_bound_in_presence_and_range(self):
        cases = (
            (0, "observation", "result", "UNRESOLVED", "unresolved observation asserts a value"),
            (0, "observation", "observed", 0, "invalid observation value"),
            (1, "observation", "observed", 1.5, "invalid observation value"),
            (1, "baseline", "observed", None, "invalid observation value"),
        )
        for index, slot, field, value, reason in cases:
            delivery = self.mutate(
                lambda d, index=index, slot=slot, field=field, value=value:
                observation(d, index, slot).__setitem__(field, value))
            with self.subTest(index=index, slot=slot, field=field, value=value):
                self.assertIn(reason, self.refuse(delivery))
                self.assertTrue(validate(delivery, self.schema), "schema admits it")

    def test_unresolved_without_a_value_is_admitted_by_both_sides(self):
        # Parity in the other direction: the schema must not become stricter than the verifier, or it
        # would refuse records the producer legitimately emits when a fact is unavailable.
        def edit(d):
            obs = observation(d)
            obs["result"], obs["observed"] = "UNRESOLVED", None

        delivery = self.mutate(edit)
        self.assertEqual(validate(delivery, self.schema), [])
        self.assertEqual(self.refuse(delivery), "accepted")

    def test_declared_dialect_is_the_shared_subset_only(self):
        used = set()

        def walk(node):
            if isinstance(node, dict):
                for key, child in node.items():
                    used.add(key)
                    if key in {"properties", "$defs", "definitions"} and isinstance(child, dict):
                        for sub in child.values():
                            walk(sub)
                    elif key in {"items", "additionalProperties"}:
                        walk(child)
                    elif key in {"oneOf", "anyOf", "allOf"} and isinstance(child, list):
                        for sub in child:
                            walk(sub)

        walk(self.schema)
        self.assertFalse(used - _ALLOWED, sorted(used - _ALLOWED))
        # The rules left open are left open because the dialect cannot state them, not because an
        # unsupported keyword was quietly written into a published contract. ZARC-Studio's
        # contracts/schema-subset.mjs declares its supported set without if, then, else, prefixItems,
        # contains, propertyNames, dependentSchemas and not, and refuses any extension keyword it does
        # not implement itself, so a schema using one would fail the Studio package gate.
        self.assertFalse(used & KEYWORDS_OUTSIDE_SHARED_DIALECT, sorted(used & KEYWORDS_OUTSIDE_SHARED_DIALECT))

    def test_the_gap_the_dialect_cannot_state_is_pinned_as_measured(self):
        """Refusing a change here is the point: each case is still schema-admitted.

        If a future revision of either validator lets one of these be expressed, this test fails and
        the IFC-DEF-005 record in the coverage manifest has to be re-measured with it.
        """
        still_open = {}

        broken = self.base()
        re_seal(broken)
        broken["record_envelope"]["record_sha256"] = "0" * 64
        still_open["record_sha256 not bound to the record digest"] = broken

        still_open["checks not required to be CHECK-CHARGE then CHECK-EFFICIENCY"] = self.mutate(
            lambda d: d["record_envelope"]["record"]["checks"].reverse())

        def same_revision(d):
            record = d["record_envelope"]["record"]
            record["baseline_revision"] = record["active_revision"]

        still_open["baseline_revision may equal active_revision"] = self.mutate(same_revision)
        still_open["result not tied to comparison and limit"] = self.mutate(
            lambda d: observation(d).__setitem__("result", "FAIL"))

        for label, delivery in still_open.items():
            with self.subTest(rule=label):
                self.assertIn("refused:", self.refuse(delivery), "the verifier stopped refusing this")
                self.assertEqual(validate(delivery, self.schema), [],
                                 f"{label} is now expressible: re-measure IFC-DEF-005")


if __name__ == "__main__":
    unittest.main()
