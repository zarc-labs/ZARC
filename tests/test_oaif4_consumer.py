# SPDX-License-Identifier: Apache-2.0
"""Local OAIF release consumption, not product or native qualification."""
import copy
import hashlib
import json
from pathlib import Path
import unittest

from engineering.integration.oaif4 import ConsumerContract, Refusal, authority, verify_corpus

FIXTURES = Path(__file__).parent / "fixtures" / "oaif4"


def enc(doc):
    return json.dumps(doc, ensure_ascii=False).encode("utf-8")


class Oaif4ConsumerTests(unittest.TestCase):
    def setUp(self):
        self.pin = authority()
        self.study_bytes = (FIXTURES / "study-contract.json").read_bytes()
        self.study = ConsumerContract(self.study_bytes)

    def test_exact_published_fixtures_and_all_roles(self):
        contracts = {}
        for name in ("study-contract.json", "engineering-contract.json"):
            raw = (FIXTURES / name).read_bytes()
            row = self.pin["files"]["collection/dialect4/" + name]
            self.assertEqual(hashlib.sha256(raw).hexdigest(), row["sha256"])
            contract = ConsumerContract(raw, source_sha256=row["sha256"])
            contracts[contract.declaration()["identity"]] = contract
        corpus = b""
        for name in ("conformance-corpus.jsonl", "engineering-conformance-corpus.jsonl"):
            raw = (FIXTURES / name).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(),
                             self.pin["files"]["collection/dialect4/" + name]["sha256"])
            corpus += raw
        verdict = verify_corpus(contracts, corpus)
        self.assertEqual((verdict["declarations"], verdict["cases"]), (2, 98))
        self.assertEqual(verdict["consumer_cutover"], "NOT_AUTHORIZED")
        with self.assertRaises(Refusal):
            verify_corpus(contracts, corpus.split(b"\n", 1)[1])

    def test_digest_role_and_exact_numeric_value(self):
        member = "convert"
        value = {"value": "3/2", "source_unit": "m", "target_unit": "mm"}
        admitted = self.study.admit(member, "request", enc(value),
                                     declaration_sha256=self.study.declaration_sha256)
        self.assertEqual(admitted["value"], value)
        self.assertEqual(admitted["qualification"], "NOT_RUN")
        for interaction, role, digest in [(member, "request", "0" * 64),
                                          (member, "feedback", self.study.declaration_sha256),
                                          ("missing", "request", self.study.declaration_sha256)]:
            with self.assertRaises(Refusal):
                self.study.admit(interaction, role, enc(value), declaration_sha256=digest)
        value["value"] = "6/4"
        with self.assertRaises(Refusal):
            self.study.admit(member, "request", enc(value),
                             declaration_sha256=self.study.declaration_sha256)

    def test_wrong_dialect_and_semantics_fail_closed(self):
        original = self.study.declaration()
        for change in (
            lambda d: d.update(format="oaif/2.0.0"),
            lambda d: d.update(profiles=["safety"]),
            lambda d: d["types"].update(Loop={"form": "nullable", "element": "Loop"}),
            lambda d: d["types"]["Quantity"].update(bounds=["2", "1"]),
            lambda d: d["types"]["Unit"]["symbols"].update(other=0),
            lambda d: d["types"]["Label"].update(limit=1, min_chars=2),
            lambda d: d["interactions"]["convert"].update(result="Missing"),
        ):
            doc = copy.deepcopy(original)
            change(doc)
            with self.assertRaises(Refusal):
                ConsumerContract(enc(doc))

    def test_raw_json_refusals(self):
        for raw in (b'{"format":"x","format":"y"}', b'{"a":1.0}', b'{"a":9007199254740992}',
                    b'{"x":"\\ud800"}', b'\xef\xbb\xbf{}', b'\xff', b'[' * 130 + b']' * 130):
            with self.assertRaises(Refusal):
                ConsumerContract(raw)
        with self.assertRaises(Refusal):
            ConsumerContract(self.study_bytes, source_sha256="0" * 64)
        self.assertEqual(self.study.declaration_sha256,
                         hashlib.sha256(self.study.canonical_bytes()).hexdigest())

    def test_declaration_independent_of_source_whitespace(self):
        other = ConsumerContract(enc(self.study.declaration()))
        self.assertEqual(other.declaration_sha256, self.study.declaration_sha256)
        result = other.inspect()
        self.assertEqual(result["format"], self.pin["format"])
        self.assertNotEqual(result["source_sha256"], self.study.inspect()["source_sha256"])


if __name__ == "__main__":
    unittest.main()
