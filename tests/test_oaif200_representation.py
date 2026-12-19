# SPDX-License-Identifier: Apache-2.0
"""Cross-repository canonicalization parity for the OAIF 2.0.0 candidate path.

Two claims are made here and both are narrow:

1. ZARC has exactly one canonicalization implementation and the candidate path
   uses it, so no second copy can drift (the provenance problem recorded in the
   retired ``sha256_object`` comment).
2. On ZARC-authored synthetic documents that single implementation satisfies the
   representation OAIF 2.0.0 declares: sorted keys, compact separators, UTF-8
   without escaping non-ASCII, no trailing newline, and a bare lowercase digest.

Reproducing the pinned OAIF vector digests is covered in
``tests/test_oaif200_contract_surface.py`` against the checkout. Nothing in this
module claims RFC 8785 conformance, cross-language conformance, deterministic
hardware behaviour or interoperability certification; these are local synthetic
exchange results only.
"""
import hashlib
import json
import unittest

from engineering.integration.oaif_candidate import representation
from engineering.integration.oaif_candidate.representation import (
    CANONICALIZATION_PROFILE, canonical_bytes, canonical_digest, canonical_length,
)
from engineering.integration.oaif_candidate.source import (
    SourceError, SourceToolUnavailable, parse_json,
)
from engineering.local_exchange import serialization

EDGE_DOCUMENTS = {
    "astral": {"text": "\U00010000 gate", "nested": {"b": 1, "a": "\U00010000"}},
    "cjk": {"id": "org.example.温度", "members": {"車": {"kind": "property"}}},
    "accented": {"description": "café — naïve résumé", "unit": "°C"},
    "empty-string": {"description": "", "selector": "", "values": ["", ""]},
    "key-order": {"z": 1, "a": {"q": [3, 1, 2], "b": "x"}, "m": None},
    "same-order-shuffled": {"m": None, "a": {"b": "x", "q": [3, 1, 2]}, "z": 1},
}


class SingleImplementationTests(unittest.TestCase):
    def test_candidate_path_reuses_zarc_canonicalization(self):
        self.assertIs(canonical_bytes, serialization.canonical_bytes)
        self.assertIs(representation.sha256_bytes, serialization.sha256_bytes)
        self.assertIs(representation.sha256_file, serialization.sha256_file)

    def test_digest_helper_equals_manual_chain(self):
        value = {"b": [1, {"a": "é"}], "a": None}
        self.assertEqual(canonical_digest(value),
                         hashlib.sha256(serialization.canonical_bytes(value)).hexdigest())

    def test_non_encodable_value_is_a_refusal_not_a_silent_digest(self):
        with self.assertRaises(serialization.CanonicalError):
            canonical_bytes({"nan": float("nan")})
        with self.assertRaises(serialization.CanonicalError):
            canonical_bytes({1, 2})


class DeclaredRepresentationTests(unittest.TestCase):
    def test_profile_statement_names_the_dialect_and_denies_rfc8785(self):
        self.assertIn("oaif/2.0.0", CANONICALIZATION_PROFILE)
        self.assertIn("no trailing newline", CANONICALIZATION_PROFILE)
        self.assertIn("not RFC 8785", CANONICALIZATION_PROFILE)

    def test_bytes_are_sorted_compact_and_unescaped(self):
        data = canonical_bytes(EDGE_DOCUMENTS["key-order"])
        self.assertEqual(data, b'{"a":{"b":"x","q":[3,1,2]},"m":null,"z":1}')
        self.assertNotIn(b", ", data)
        self.assertNotIn(b'\\u', data)

    def test_key_order_does_not_change_the_representation(self):
        self.assertEqual(canonical_bytes(EDGE_DOCUMENTS["key-order"]),
                         canonical_bytes(EDGE_DOCUMENTS["same-order-shuffled"]))
        self.assertEqual(canonical_digest(EDGE_DOCUMENTS["key-order"]),
                         canonical_digest(EDGE_DOCUMENTS["same-order-shuffled"]))

    def test_non_ascii_is_preserved_as_utf8_not_escaped(self):
        for name in ("astral", "cjk", "accented"):
            document = EDGE_DOCUMENTS[name]
            data = canonical_bytes(document)
            with self.subTest(name=name):
                self.assertNotIn(b"\\u", data)
                self.assertTrue(any(byte >= 0x80 for byte in data),
                                "no multi-byte UTF-8 sequence reached the canonical form")
                self.assertLess(len(data), len(json.dumps(document).encode("utf-8")),
                                "escaped output is longer than the preserved UTF-8 form")
                self.assertEqual(json.loads(data.decode("utf-8")), document)

    def test_digest_has_no_trailing_newline_and_is_bare_hex(self):
        value = {"a": 1}
        data = canonical_bytes(value)
        self.assertFalse(data.endswith(b"\n"))
        digest = canonical_digest(value)
        self.assertEqual(len(digest), 64)
        self.assertEqual(digest, hashlib.sha256(data).hexdigest())
        self.assertNotIn("-", digest)
        self.assertEqual(digest, digest.lower())
        self.assertEqual(canonical_length(value), len(data))

    def test_empty_string_and_zero_are_distinct_representations(self):
        self.assertNotEqual(canonical_digest({"v": ""}), canonical_digest({"v": 0}))
        self.assertNotEqual(canonical_digest({"v": ""}), canonical_digest({"v": None}))
        self.assertEqual(canonical_bytes({"v": ""}), b'{"v":""}')

    def test_integer_ordering_is_lexicographic_on_the_json_token(self):
        # Sorted keys, never sorted numbers: an array keeps its declared order.
        self.assertEqual(canonical_bytes({"a": [10, 9, 2]}), b'{"a":[10,9,2]}')

    def test_self_digests_are_stable_across_repeated_calls(self):
        for name, document in sorted(EDGE_DOCUMENTS.items()):
            with self.subTest(name=name):
                self.assertEqual(canonical_digest(document), canonical_digest(document))


class ParsedShapeTests(unittest.TestCase):
    def test_json_integers_survive_and_non_integers_refuse(self):
        self.assertEqual(parse_json('{"a": -5}'), {"a": -5})
        with self.assertRaises(SourceError):
            parse_json('{"a": -5.0}')

    def test_tool_unavailable_is_not_reported_as_invalid_source(self):
        error = SourceToolUnavailable("pyyaml is not installed")
        self.assertTrue(str(error).startswith("tool-unavailable:"))
        self.assertEqual(error.rule, "DEPENDENCY")
        self.assertIsInstance(error, ValueError)


if __name__ == "__main__":
    unittest.main()
