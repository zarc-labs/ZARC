# SPDX-License-Identifier: Apache-2.0
"""Source-level refusals required before any OAIF 2.0.0 semantic question is asked.

These tests are the part of the candidate consumer path that needs no OAIF
checkout: they exercise the bounded reader in
:mod:`engineering.integration.oaif_candidate.source` directly, so they succeed or
fail on their own merits instead of hiding behind a skip. Each refusal is asserted
by message and rule, because "an exception happened" is not a contract.

Why the rules are here at all: OAIF 2.0.0 makes exact quantities strings and makes
every object closed, so a source that silently rounds ``1.50``, invents a ``-0``
integer, resolves a duplicate key to its last value, or follows a YAML anchor is
not slightly off -- it digests to something different from what the author wrote.
A digest computed over a permissively parsed source is meaningless, so the reader
refuses rather than guesses.

``pyyaml`` is an optional engineering-tooling dependency. The YAML cases carry an
explicit NOT_RUN reason when it is absent, so a missing reader is never recorded
as a passing rule; :class:`SourceToolUnavailable` is asserted separately.
"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from engineering.integration.oaif_candidate import source as source_module
from engineering.integration.oaif_candidate.source import (
    MAX_BYTES,
    MAX_DEPTH,
    MAX_NODES,
    SAFE_INT,
    SourceError,
    SourceToolUnavailable,
    canonical_integer,
    check_tree,
    load_source,
    parse_json,
    parse_yaml,
)

JSON_FIELD = '{"k":%s}'
YAML_FIELD = "k: %s\n"
JSON_INTEGERS = {
    "zero": "0",
    "negative": "-1",
    "safe maximum": str(SAFE_INT),
}
MALFORMED_JSON = (
    '{"a": }',
    '{"a": 1',
    '["unterminated"',
    '{"a": tru}',
    '{"a": 1,}',
    "",
    "not json at all",
)
NOT_RUN_YAML = (
    "NOT_RUN: pyyaml is not installed, so no YAML source was read. The candidate reader "
    "reports this as SourceToolUnavailable rather than a semantic refusal; see "
    "test_missing_yaml_reader_is_reported_as_tool_unavailable."
)
requires_yaml = unittest.skipUnless(source_module.yaml is not None, NOT_RUN_YAML)


class SourceTokenRuleTests(unittest.TestCase):
    """Structural tokens: the reader refuses noncanonical spellings outright."""

    def assert_refused(self, parser, text, fragment, needle):
        try:
            parser(fragment % (text,))
        except SourceError as exc:
            self.assertIn(needle, str(exc))
            self.assertEqual(exc.rule, "OAIF2-004")
            self.assertTrue(getattr(exc, "refusal", ""),
                            f"refused with prose but no refusal code for {text!r}")
            self.assertTrue(str(exc).startswith("source: "), str(exc))
            return str(exc)
        self.fail(f"expected {text!r} to be refused with {needle!r}")

    def test_canonical_integers_are_accepted_and_bounded(self):
        for label, token in JSON_INTEGERS.items():
            with self.subTest(label):
                self.assertEqual(parse_json(JSON_FIELD % token)["k"], int(token))
                self.assertEqual(canonical_integer(token), int(token))

    def test_negative_zero_is_refused_as_a_structural_token(self):
        self.assert_refused(parse_json, "-0", JSON_FIELD, "noncanonical integer token")

    @requires_yaml
    def test_negative_zero_is_refused_in_a_yaml_plain_scalar(self):
        self.assert_refused(parse_yaml, "-0", YAML_FIELD, "noncanonical integer token")

    def test_padded_and_signed_integer_spellings_are_refused(self):
        for token in ("007", "+5", "5 ", "0x10", "", "-0", "1" + "0" * 17):
            with self.subTest(token=token):
                with self.assertRaises(SourceError) as caught:
                    canonical_integer(token)
                self.assertIn("noncanonical integer token",
                              str(caught.exception))

    @requires_yaml
    def test_yaml_plain_scalars_refuse_padded_integer_spellings(self):
        for token in ("007", "+5"):
            with self.subTest(token=token):
                self.assert_refused(parse_yaml, token, YAML_FIELD, "exact quantities use strings")

    def test_integers_beyond_the_interoperable_range_are_refused(self):
        self.assert_refused(parse_json, str(SAFE_INT + 1), JSON_FIELD, "exceeds +/- (2^53-1)")
        self.assert_refused(parse_json, "1" + "0" * 17, JSON_FIELD,
                            "noncanonical integer token")

    def test_non_integer_numbers_are_refused_rather_than_rounded(self):
        for token in ("1.5", "1.50", "1e3", "0.0", "-0.0", "1.7976931348623157e308"):
            with self.subTest(token=token):
                self.assert_refused(parse_json, token, JSON_FIELD, "exact quantities use strings")

    @requires_yaml
    def test_yaml_plain_decimals_are_refused_rather_than_rounded(self):
        for token in ("1.50", ".5", "+1.5", "1e3", "1.0"):
            with self.subTest(token=token):
                self.assert_refused(parse_yaml, token, YAML_FIELD, "exact quantities use strings")

    def test_nonfinite_constants_are_refused_in_json(self):
        for token in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(token=token):
                self.assert_refused(parse_json, token, JSON_FIELD, "nonstandard constant")

    @requires_yaml
    def test_nonfinite_plain_scalars_are_refused_in_yaml(self):
        for token in (".nan", ".inf", "+.inf", "-.inf"):
            with self.subTest(token=token):
                self.assert_refused(parse_yaml, token, YAML_FIELD, "nonstandard constant")

    def test_quoted_exact_values_survive_verbatim(self):
        self.assertEqual(parse_json('{"k": "1.50"}')["k"], "1.50")
        self.assertEqual(parse_json('{"k": "-0"}')["k"], "-0")
        self.assertEqual(parse_json('{"k": "2/4"}')["k"], "2/4")

    @requires_yaml
    def test_quoted_yaml_values_keep_their_spelling_and_type(self):
        self.assertEqual(parse_yaml('k: "1.50"\n')["k"], "1.50")
        self.assertEqual(parse_yaml("k: 'true'\n")["k"], "true")
        self.assertEqual(parse_yaml('k: "-0"\n')["k"], "-0")
        self.assertIs(parse_yaml("k: null\n")["k"], None)
        self.assertIs(parse_yaml("k: true\n")["k"], True)
        self.assertEqual(parse_yaml("k: 3\n")["k"], 3)

    def test_duplicate_keys_are_refused_in_json(self):
        self.assert_refused(parse_json, '{"a": 1, "a": 2}', "%s", "duplicate member")

    @requires_yaml
    def test_duplicate_keys_are_refused_in_yaml(self):
        self.assert_refused(parse_yaml, "a: 1\na: 2\n", "%s", "duplicate member")

    def test_json_string_content_cannot_fake_a_depth_breach(self):
        inside = "[]" * (MAX_DEPTH + 12)
        document = parse_json('{"s":"%s","t":"\\" \\\\"}' % inside)
        self.assertEqual(document["s"], inside)
        self.assertEqual(document["t"], '" \\')

    def test_nesting_beyond_the_ceiling_is_refused_before_parsing(self):
        self.assert_refused(parse_json, "[" * (MAX_DEPTH + 1) + "]" * (MAX_DEPTH + 1), "%s",
                            "document nesting exceeds")
        self.assertIsInstance(parse_json('{"k": %s}' % ("[" * (MAX_DEPTH - 1)
                                                        + "]" * (MAX_DEPTH - 1))), dict)

    def test_malformed_json_reports_as_a_source_refusal(self):
        for text in MALFORMED_JSON:
            with self.subTest(text=text):
                with self.assertRaises(SourceError) as caught:
                    parse_json(text)
                self.assertIn("source: malformed JSON", str(caught.exception))


@requires_yaml
class YamlGuardRuleTests(unittest.TestCase):
    """YAML extensional features that would change the digest are refused."""

    def assert_refused(self, text, needle):
        try:
            parse_yaml(text)
        except SourceError as exc:
            self.assertIn(needle, str(exc))
            self.assertEqual(exc.rule, "OAIF2-004")
            self.assertTrue(getattr(exc, "refusal", ""),
                            f"refused with prose but no refusal code for {text!r}")
            return str(exc)
        self.fail(f"expected YAML {text!r} to be refused with {needle!r}")

    def test_anchors_aliases_and_explicit_tags_are_refused(self):
        self.assert_refused("a: &x 1\nb: *x\n", "anchors, aliases and explicit YAML tags")
        self.assert_refused("b: *x\n", "anchors, aliases and explicit YAML tags")
        self.assert_refused("a: !!str 1\n", "anchors, aliases and explicit YAML tags")

    def test_multiple_documents_and_directives_are_refused(self):
        self.assert_refused("a: 1\n---\nb: 2\n", "multiple documents and YAML directives")
        self.assert_refused("%YAML 1.2\n---\na: 1\n", "multiple documents and YAML directives")

    def test_empty_plain_scalars_are_refused(self):
        self.assert_refused("a:\n", "empty plain scalar")
        self.assert_refused("", "empty or unsupported document")

    def test_non_string_mapping_keys_are_refused(self):
        self.assert_refused("1: a\n", "mapping keys must be strings")
        self.assert_refused("[1, 2]: a\n", "mapping keys must be strings")

    def test_nesting_is_bounded_before_the_interpreter_recurses(self):
        self.assert_refused("a: " + "[" * (MAX_DEPTH + 1) + "]" * (MAX_DEPTH + 1),
                            "document nesting exceeds")
        self.assert_refused("[" * (MAX_DEPTH + 1) + "]" * (MAX_DEPTH + 1) + "\n",
                            "document nesting exceeds")

    def test_event_count_ceiling_is_independent_of_the_byte_ceiling(self):
        text = "a: [" + ",".join(["1"] * (MAX_NODES * 2 + 6)) + "]\n"
        self.assertLess(len(text.encode("utf-8")), MAX_BYTES)
        self.assert_refused(text, "parsed-node ceiling")

    def test_yaml_and_json_twins_parse_to_the_same_document(self):
        document = {"id": "org.example.twin",
                    "members": {"x": {"kind": "property", "type": "uint32"}},
                    "profiles": ["embedded", "secure"], "count": 3, "flag": True, "blank": None,
                    "note": "quoted 1.50 and -0 stay strings", "values": ["1.50", "-0", "2/4"]}
        text = json.dumps(document)
        self.assertEqual(parse_json(text), parse_yaml(text))


class SourceBoundsTests(unittest.TestCase):
    """The parsed tree, the bytes on disk and the reader itself are all bounded."""

    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="oaif200source-"))
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)

    def write(self, name, data):
        path = self.directory / name
        path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        return path

    def test_tree_bounds_reject_oversized_and_unsupported_values(self):
        with self.assertRaises(SourceError) as caught:
            check_tree([0] * (MAX_NODES + 1))
        self.assertIn("parsed node or depth limit exceeded", str(caught.exception))
        for value in (b"bytes", 1.5, {1: "a"}, {"a": {2: "b"}}, "\ud800", -SAFE_INT - 1):
            with self.subTest(kind=type(value).__name__):
                with self.assertRaises(SourceError) as caught:
                    check_tree(value)
                self.assertEqual(caught.exception.rule, "OAIF2-004")
        check_tree({"ok": [1, "two", None, True, {"deep": SAFE_INT}]})

    def test_files_larger_than_one_mebibyte_are_refused(self):
        path = self.write("big.json", b'{"p": "' + b"x" * (MAX_BYTES + 1) + b'"}')
        with self.assertRaises(SourceError) as caught:
            load_source(path)
        self.assertIn("1 MiB) source ceiling", str(caught.exception))

    def test_only_the_declared_source_suffixes_are_read(self):
        for name in ("contract.txt", "contract.JSONX", "contract"):
            path = self.write(name, '{"a": 1}')
            with self.subTest(name=name):
                with self.assertRaises(SourceError) as caught:
                    load_source(path)
                self.assertIn("expected .json, .yaml or .yml", str(caught.exception))
        self.assertEqual(load_source(self.write("ok.JSON", '{"a": 1}')), {"a": 1})

    @requires_yaml
    def test_yaml_source_suffixes_are_read(self):
        self.assertEqual(load_source(self.write("ok.yml", "a: 1\n")), {"a": 1})
        self.assertEqual(load_source(self.write("ok.yaml", "a: 1\n")), {"a": 1})

    def test_undecodable_bytes_and_non_object_roots_are_refused(self):
        with self.assertRaises(SourceError) as caught:
            load_source(self.write("bad.json", b'{"a": "\xff\xfe"}'))
        self.assertIn("source is not valid UTF-8", str(caught.exception))
        with self.assertRaises(SourceError) as caught:
            load_source(self.write("list.json", "[1, 2]"))
        self.assertIn("top-level document must be an object", str(caught.exception))
        with self.assertRaises(SourceError) as caught:
            load_source(self.directory / "absent.json")
        self.assertIn("cannot read", str(caught.exception))

    def test_a_utf8_byte_order_mark_is_not_silently_stripped(self):
        with self.assertRaises(SourceError) as caught:
            load_source(self.write("bom.json", b"\xef\xbb\xbf" + b'{"a": 1}'))
        self.assertIn("malformed JSON", str(caught.exception))

    def test_missing_yaml_reader_is_reported_as_tool_unavailable(self):
        held = source_module.yaml
        source_module.yaml = None
        try:
            with self.assertRaises(SourceToolUnavailable) as caught:
                parse_yaml("a: 1\n")
            self.assertIn("tool-unavailable:", str(caught.exception))
            self.assertEqual(caught.exception.rule, "DEPENDENCY")
            self.assertIsInstance(caught.exception, SourceError)
        finally:
            source_module.yaml = held
        self.assertEqual(load_source(self.write("still.json", '{"a": 1}')), {"a": 1})


if __name__ == "__main__":
    unittest.main()
