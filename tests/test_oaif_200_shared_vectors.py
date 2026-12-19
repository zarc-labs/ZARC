# SPDX-License-Identifier: Apache-2.0
"""The shared cross-repo vector set must hold, and must hold for the stated reason.

Wave 3 of the OAIF 2.0.0 migration. This suite is ZARC's half of a set that Studio
copies byte-for-byte; the expectations were fixed against the pinned authority and
reproduced by a second implementation before they were committed, so a pass here is
agreement between implementations rather than a restatement of one.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import tempfile
import unittest

from engineering.tooling.verification import oaif_candidate_authority as authority
from engineering.tooling.verification import oaif_candidate_vectors as vectors

# The identity of the shared set. Studio carries the same literal in its own
# reference document; if either copy drifts, one of the two suites goes red.
SET_SHA256 = "7df67c787d14cbedb066326b5899e8429bf9f4bff3f4c85b4bd2fb9e90638993"
VECTOR_COUNT = 22


class PublishedSetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = json.loads(vectors.OUT.read_text(encoding="utf-8"))
        cls.report = vectors.check()

    def test_the_published_set_is_generated_and_not_hand_edited(self):
        self.assertEqual(self.report["status"], "PASS", self.report["problems"])
        self.assertEqual(vectors.set_digest(), SET_SHA256)
        self.assertEqual(self.report["digest"], SET_SHA256)
        self.assertEqual(len(self.document["vectors"]), VECTOR_COUNT)

    def test_the_set_is_bound_to_the_same_revision_the_vendored_subset_is(self):
        self.assertEqual(self.document["authority"]["commit"],
                         authority.pin()["candidate_commit"])
        self.assertEqual(self.document["authority"]["tree"], authority.pin()["candidate_tree"])
        self.assertEqual(self.document["authority"]["status"], authority.STATUS)

    def test_every_quoted_rule_is_verbatim_at_the_line_it_cites(self):
        cited = [row for row in self.document["rules"].values()
                 if row["source"].startswith("specification/")]
        self.assertGreaterEqual(len(cited), 6)
        for rule in cited:
            number = int(rule["source"].rsplit(":", 1)[1])
            with self.subTest(source=rule["source"]):
                self.assertIn(rule["quote"], vectors.line(number))

    def test_an_expected_order_is_demonstrable_from_the_input_shipped_beside_it(self):
        # C-05 originally recorded an authoring order while carrying already-sorted input
        # text, so the claim could not be reproduced from the set itself. --check now
        # refuses that shape; this is the same invariant at suite level.
        claimed = [vector for vector in self.document["vectors"]
                   if "key_order" in vector.get("expect", {})]
        self.assertTrue(claimed)
        for vector in claimed:
            with self.subTest(vector=vector["id"]):
                self.assertEqual(list(authority.loads(vector["input_text"])),
                                 vector["expect"]["key_order"])

    def test_a_citation_that_moves_is_caught_rather_than_quietly_passing(self):
        tampered = json.loads(json.dumps(self.document))
        tampered["rules"]["R-KEYORDER"]["quote"] = "sorted object keys byCollation"
        with tempfile.TemporaryDirectory() as holder:
            root = Path(holder)
            (root / "tests/fixtures/oaif-200").mkdir(parents=True)
            target = root / vectors.VECTOR_REL
            target.write_text(vectors.serialise(tampered), encoding="utf-8", newline="\n")
            original = vectors.OUT
            self.addCleanup(setattr, vectors, "OUT", original)
            vectors.OUT = target
            report = vectors.check()
        self.assertEqual(report["status"], "FAIL")
        self.assertTrue(any("differs from the pinned authority" in row for row in
                            report["problems"]), report["problems"])

    def test_the_embedded_projection_is_the_authority_and_not_a_fork(self):
        # Rule 6 forbids a second hand-maintained schema. The structural vectors carry
        # a projection, so the projection must be traceable to the vendored schema,
        # keyword by keyword, with its gaps named.
        iface = authority.schema("interface.schema.json")["document"]
        checked = 0
        for vector in self.document["vectors"]:
            if vector["class"] != "structural":
                continue
            projection = vector["projection"]
            self.assertEqual(projection["required"], iface["required"])
            self.assertEqual(projection["additionalProperties"],
                             iface["additionalProperties"])
            self.assertEqual(sorted(projection["properties"]), sorted(iface["properties"]))
            for name, declared in projection["properties"].items():
                for keyword, value in declared.items():
                    self.assertEqual(iface["properties"][name].get(keyword), value,
                                     f"{name}.{keyword} is not what the schema declares")
            self.assertEqual(vector["projection_source"], "schemas/interface.schema.json")
            self.assertTrue(set(vector["projection_limits"]).issubset(iface["properties"]))
            checked += 1
        self.assertEqual(checked, 5)

    def test_the_classes_cover_the_surface_the_migration_claims(self):
        self.assertEqual(self.document["counts"]["classes"],
                         {"canonical": 6, "read_refusal": 8, "read_acceptance": 1,
                          "structural": 5, "truthfulness": 2})
        for vector in self.document["vectors"]:
            self.assertIn(vector["evidence_class"],
                          {"INDEPENDENT_UPSTREAM_ANCHOR", "RULE_DERIVED",
                           "STEWARD_TRANSCRIPTION"})
        anchored = [v for v in self.document["vectors"]
                    if v["evidence_class"] == "INDEPENDENT_UPSTREAM_ANCHOR"]
        self.assertEqual([v["id"] for v in anchored], ["C-01"])

    def test_no_vector_is_executed_without_the_input_it_claims(self):
        for vector in self.document["vectors"]:
            with self.subTest(vector=vector["id"]):
                if vector["class"] in {"canonical", "read_refusal", "read_acceptance"}:
                    self.assertIn("input_text", vector)
                if vector["class"] == "structural":
                    self.assertIn("input", vector)
                    self.assertIn("projection", vector)
                if vector["class"] != "truthfulness":
                    self.assertTrue(vector["rules"])
                    for rule in vector["rules"]:
                        self.assertIn(rule, self.document["rules"])


class ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.executed = vectors.execute(json.loads(vectors.OUT.read_text(encoding="utf-8")))

    def test_zarc_satisfies_every_vector_in_the_shared_set(self):
        self.assertEqual([row for row in self.executed["outcomes"]
                          if row["status"] != "PASS"], [], self.executed["failed"])
        self.assertEqual(self.executed["total"], VECTOR_COUNT)

    def test_the_upstream_anchor_reproduces_the_digest_oaif_itself_published(self):
        root = authority.authority_root()
        binding = authority.loads((root / "examples/temperature.binding.json")
                                  .read_bytes().decode("utf-8"))
        document = json.loads(vectors.OUT.read_text(encoding="utf-8"))
        anchor = next(v for v in document["vectors"] if v["id"] == "C-01")
        self.assertEqual(anchor["expect"]["digest"], binding["contract"]["sha256"])
        self.assertEqual(next(row["status"] for row in self.executed["outcomes"]
                              if row["id"] == "C-01"), "PASS")
        temperature = authority.loads(anchor["input_text"])
        self.assertEqual(authority.document_digest(temperature), binding["contract"]["sha256"])
        # The stored bytes are indented and LF-terminated, so they are not the digest.
        self.assertNotEqual(authority.digest("examples/temperature.json"),
                            binding["contract"]["sha256"])

    def test_the_source_carries_the_identity_the_set_records(self):
        document = json.loads(vectors.OUT.read_text(encoding="utf-8"))
        anchor = next(v for v in document["vectors"] if v["id"] == "C-01")
        self.assertEqual(len(anchor["input_text"].encode("utf-8")), anchor["source"]["size"])
        self.assertEqual(authority.digest("examples/temperature.json"),
                         anchor["source"]["file_sha256"])


class StrictReaderTests(unittest.TestCase):
    """The refusals must be enforced by the reader, not merely recorded in the set."""

    def test_plain_json_accepts_what_the_candidate_dialect_forbids(self):
        # Without this control the suite could not tell a strict reader from a permissive
        # one that happened to be handed already-clean input.
        self.assertEqual(json.loads('{"a": 1, "a": 2}'), {"a": 2})
        self.assertEqual(json.loads('{"n": 1.5}'), {"n": 1.5})
        self.assertTrue(math.isnan(json.loads('{"n": NaN}')["n"]),
                        "stdlib json stopped accepting NaN; the control no longer proves "
                        "that the strict reader is doing the work")

    def test_the_strict_reader_names_the_clause_it_refused(self):
        cases = {'{"a":1,"a":2}': "core.md:24", '{"n":1.5}': "core.md:24",
                 '{"n":9007199254740992}': "core.md:24", '{"s":"\\ud800"}': "core.md:24"}
        for text, clause in cases.items():
            with self.subTest(text=text):
                with self.assertRaises(authority.RuleRefusal) as caught:
                    authority.loads(text)
                self.assertEqual(caught.exception.clause, clause)

    def test_the_boundary_and_negative_boundary_are_both_judged_correctly(self):
        self.assertEqual(authority.loads('{"n": 9007199254740991}')["n"], 2 ** 53 - 1)
        with self.assertRaises(authority.RuleRefusal):
            authority.loads('{"n": -9007199254740992}')

    def test_a_lone_surrogate_is_refused_before_it_can_be_re_encoded(self):
        with self.assertRaises(authority.RuleRefusal):
            authority.loads('{"s": "\\ud800\\ud800"}')
        self.assertEqual(authority.loads('{"s": "\\u00e9"}')["s"], "é")

    def test_the_authority_read_path_uses_the_strict_dialect(self):
        loaded = authority.schema("interface.schema.json")
        self.assertEqual(loaded["document"]["properties"]["format"]["const"], "oaif/2.0.0")
        self.assertIn("additionalProperties", json.dumps(loaded["document"]))


if __name__ == "__main__":
    unittest.main()
