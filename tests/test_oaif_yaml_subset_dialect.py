# SPDX-License-Identifier: Apache-2.0
"""Exercise the restricted YAML dialect OAIF 2.0.0 contracts are authored in.

`engineering.integration.oaif.yaml_subset` is a refusal-first parser: it admits one
document of block mappings, block sequences, single-line flow collections and
implicitly-typed scalars, and rejects every other YAML construct rather than
guessing a meaning. The split matters for the interop wave because a permissive
parser silently *accepts* documents whose canonical digest then differs from what
the pinned reference checker computes: merge keys, anchors, `yes` as a boolean,
`.inf` as a float, a non-integer structural number. Each case below names the
construct and the refusal the module owes for it, including the read-dialect clause
and refusal code `ys.SOURCE_REFUSAL_CODES` declares for it, so loosening, deleting or
reclassifying one of them turns this suite red. They were aligned to a separate
read-dialect authority that no longer exists (`engineering.integration.oaif_candidate.source`,
deleted at e93bdceb5, with the two-reader differential suite that compared them deleted at
0ed7ebc20); this suite is now the only live check on the vocabulary, and it checks the module
against its own table.
"""
from __future__ import annotations

import unittest

from engineering.integration.oaif import yaml_subset as ys


def nest(depth: int) -> list:
    value: list = []
    for _ in range(depth):
        value = [value]
    return value


def refused(case: unittest.TestCase, text, needle: str, refusal: str = "") -> None:
    """Assert the named refusal, and the dialect code where the module owes one."""
    with case.assertRaises(ys.InvalidContract) as caught:
        ys.parse_yaml(text)
    case.assertIn(needle, str(caught.exception))
    if refusal:
        case.assertEqual(caught.exception.refusal, refusal,
                         f"{needle!r} must carry refusal code {refusal!r}")
        case.assertEqual(caught.exception.clause, ys.DIALECT_CLAUSE)
    else:
        case.assertEqual(caught.exception.refusal, "",
                         "a non-dialect refusal must not borrow the core.md citation")


class AdmittedDocumentTests(unittest.TestCase):
    """What the subset accepts, and the implicit typing it must not extend."""

    def test_block_mapping_with_canonical_scalars(self):
        self.assertEqual(ys.parse_yaml("a: 1\nb: true\nc: false\nd: null\ne: -17\n"),
                         {"a": 1, "b": True, "c": False, "d": None, "e": -17})

    def test_nested_block_mapping_and_load_yaml_object_root(self):
        text = ("contract:\n"
                "  name: engine\n"
                "  version: 2\n"
                "limits:\n"
                "  max: 9007199254740991\n"
                "  min: 0\n")
        self.assertEqual(ys.load_yaml(text),
                         {"contract": {"name": "engine", "version": 2},
                          "limits": {"max": 9007199254740991, "min": 0}})

    def test_indented_block_sequence_under_a_key(self):
        self.assertEqual(ys.parse_yaml("ports:\n  - 1\n  - 2\n"), {"ports": [1, 2]})

    def test_same_indentation_sequence_under_a_key(self):
        # The pinned examples use exactly this form for `range:` and `transitions:`.
        self.assertEqual(ys.parse_yaml("range:\n- 0\n- 100\nmode: safe\n"),
                         {"range": [0, 100], "mode": "safe"})

    def test_sequence_of_mappings_at_same_indentation(self):
        text = "transitions:\n- from: idle\n  to: run\n- from: run\n  to: idle\n"
        self.assertEqual(ys.parse_yaml(text),
                         {"transitions": [{"from": "idle", "to": "run"},
                                          {"from": "run", "to": "idle"}]})

    def test_nested_sequence_opening_on_the_dash(self):
        # The inner `- 3` is the whole entry, so the item is the sequence [3].
        self.assertEqual(ys.parse_yaml("- a: 1\n  b: 2\n- - 3\n- plain\n"),
                         [{"a": 1, "b": 2}, [3], "plain"])

    def test_bare_dash_defers_the_entry_to_deeper_indentation(self):
        self.assertEqual(ys.parse_yaml("-\n  k: v\n-\n  k: w\n"), [{"k": "v"}, {"k": "w"}])

    def test_root_can_be_a_scalar_or_a_sequence(self):
        self.assertEqual(ys.parse_yaml("just text\n"), "just text")
        self.assertEqual(ys.parse_yaml("42\n"), 42)
        self.assertEqual(ys.parse_yaml("- 1\n- 2\n"), [1, 2])

    def test_document_start_marker_is_allowed_once_and_on_top(self):
        self.assertEqual(ys.parse_yaml("---\na: 1\n"), {"a": 1})

    def test_comments_are_removed_without_touching_quoted_or_bare_hashes(self):
        self.assertEqual(ys.parse_yaml("# leading\na: 1  # trailing\nb: 'x # y'\nc: \"p#q\"\n"),
                         {"a": 1, "b": "x # y", "c": "p#q"})
        self.assertEqual(ys.parse_yaml("a: x#y\n"), {"a": "x#y"})

    def test_only_the_three_keywords_type_implicitly_as_not_a_string(self):
        for token, value in (("true", True), ("false", False), ("null", None)):
            with self.subTest(token=token):
                self.assertEqual(ys.parse_yaml(f"a: {token}\n"), {"a": value})
        # These YAML 1.1 spellings are the reason a general parser cannot be used.
        for token in ("yes", "no", "on", "off", "True", "NULL", "~", "None"):
            with self.subTest(token=token):
                self.assertEqual(ys.parse_yaml(f"a: {token}\n"), {"a": token})

    def test_quoted_numbers_stay_strings(self):
        self.assertEqual(ys.parse_yaml('a: "1"\nb: \'2.5\'\nc: "true"\n'),
                         {"a": "1", "b": "2.5", "c": "true"})

    def test_empty_quoted_scalars_are_strings_not_refusals(self):
        self.assertEqual(ys.parse_yaml('a: ""\nb: \'\'\n'), {"a": "", "b": ""})

    def test_double_quoted_escapes_follow_the_reference_table(self):
        cases = {"\\n": "\n", "\\t": "\t", "\\\"": "\"", "\\u00e9": "é", "\\x41": "A",
                 "\\e": "\x1b", "\\\\": "\\", "\\/": "/", "\\N": "\x85",
 "\\_": "\xa0", "\\P": "\u2029", "\\a": "\a", "\\0": "\x00", "\\ ": " "}
        for marker, expected in cases.items():
            with self.subTest(marker=marker):
                text = 'a: "X' + marker + 'Y"\n'
                self.assertEqual(ys.parse_yaml(text), {"a": "X" + expected + "Y"})

    def test_single_quoted_doubling_is_the_only_escape(self):
        self.assertEqual(ys.parse_yaml("a: 'it''s'\n"), {"a": "it's"})
        self.assertEqual(ys.parse_yaml("a: 'c:\\d'\n"), {"a": "c:\\d"})

    def test_single_line_flow_collections(self):
        self.assertEqual(ys.parse_yaml('a: {}\nb: []\nc: [1, "x", true, null]\n'
                                       'd: {k: 1, m: [2, {n: 3}]}\n'),
                         {"a": {}, "b": [], "c": [1, "x", True, None],
                          "d": {"k": 1, "m": [2, {"n": 3}]}})

    def test_flow_collections_accept_spaces_and_quoted_commas(self):
        self.assertEqual(ys.parse_yaml('a: [ 1 ,  "2,3" ]\nb: { "x" : 1 }\n'),
                         {"a": [1, "2,3"], "b": {"x": 1}})

    def test_bytes_input_is_decoded_as_utf8(self):
        self.assertEqual(ys.parse_yaml("naïve: 1\n".encode("utf-8")), {"naïve": 1})

    def test_blank_lines_and_windows_endings_are_not_content(self):
        self.assertEqual(ys.parse_yaml("a: 1\r\n\r\nb: 2\r"), {"a": 1, "b": 2})


class DialectRefusalTests(unittest.TestCase):
    """Each rejected construct is refused with the code `SOURCE_REFUSAL_CODES` declares."""

    def test_tabs_in_indentation(self):
        refused(self, "a:\n\tb: 1\n", "tab used in indentation")

    def test_a_tab_outside_a_quoted_scalar_is_refused_everywhere_the_reference_refuses_it(self):
        # PyYAML's scan_to_next_token steps over a space and nothing else, so every one of these is
        # "found character TAB that cannot start any token" upstream. Before the module scanned the
        # whole content line it refused only the indentation position and returned a *value* for the
        # rest -- a parsed document with a canonical digest where the reference has no document.
        # The verdicts below are the reference's, recorded as data because PyYAML is not a dependency.
        refused(self, "a:\tb\n", "a tab is not admitted separation outside a quoted scalar")
        refused(self, "a:\n  b:\tc\n", "a tab is not admitted separation outside a quoted scalar")
        refused(self, "a:\n  -\t1\n", "a tab is not admitted separation outside a quoted scalar")
        refused(self, "a: b\t\n", "a tab is not admitted separation outside a quoted scalar")
        refused(self, "a: x\ty\n", "a tab is not admitted separation outside a quoted scalar")
        refused(self, "a:\t\"b\"\n", "a tab is not admitted separation outside a quoted scalar")
        refused(self, "a: \"b\"\t\n", "a tab is not admitted separation outside a quoted scalar")
        refused(self, "a: [1,\t2]\n", "a tab is not admitted separation outside a quoted scalar")
        refused(self, "a: 1\n\t\nb: 2\n", "a tab is not admitted separation outside a quoted scalar")
        # The refusal is a read-dialect refusal with no invented code: `core.md:24` names the tab
        # obligation nowhere, and the table here is matched first-wins, so borrowing one would be
        # the module claiming an obligation the authority does not record.
        with self.assertRaises(ys.InvalidContract) as caught:
            ys.parse_yaml("a:\tb\n")
        self.assertEqual(caught.exception.refusal, "")
        self.assertEqual(caught.exception.clause, "")

    def test_a_tab_the_reference_admits_is_still_admitted_here(self):
        # Over-refusal would be the same defect mirrored: a parser that rejects documents the pinned
        # checker accepts. A tab inside a quoted scalar, and one inside comment prose, are both read.
        self.assertEqual(ys.parse_yaml('a: "x\ty"\n'), {"a": "x\ty"})
        self.assertEqual(ys.parse_yaml("a: 'x\ty'\n"), {"a": "x\ty"})
        self.assertEqual(ys.parse_yaml("a: 1 # prose\twith\ttabs\nb: 2\n"), {"a": 1, "b": 2})
        self.assertEqual(ys.parse_yaml("#a comment\t here\nb: 1\n"), {"b": 1})
        self.assertEqual(ys.parse_yaml(ys.dump_yaml({"a": "x\ty"})), {"a": "x\ty"})

    def test_directives_and_document_end_and_marker_content(self):
        refused(self, "%YAML 1.2\na: 1\n", "YAML directives are not supported",
                "authoring-construct")
        refused(self, "...\n", "explicit document end markers are not supported")
        refused(self, "--- a: 1\n", "content on the document start marker is not supported")

    def test_content_before_marker_and_multiple_documents(self):
        refused(self, "a: 1\n---\nb: 2\n", "content before the document start marker",
                "multiple-documents")
        # Two document markers are refused under the directive wording: the shared
        # code table is matched first-wins, and that is what the module emits.
        refused(self, "---\na: 1\n---\nb: 2\n", "multiple documents", "authoring-construct")

    def test_duplicate_keys(self):
        refused(self, "a: 1\na: 2\n", "duplicate key", "duplicate-member")
        refused(self, "a: {b: 1, b: 2}\n", "duplicate key", "duplicate-member")

    def test_non_string_mapping_keys(self):
        refused(self, "1: a\n", "mapping keys must be strings", "non-string-key")
        refused(self, "true: a\n", "mapping keys must be strings", "non-string-key")
        refused(self, "a: {1: 2}\n", "mapping keys must be strings", "non-string-key")

    def test_numeric_tokens_that_are_not_canonical_integers(self):
        for token, needle, code in (
                ("1.5", "non-integer or non-finite numeric token", "non-integer-number"),
                ("1e3", "non-integer or non-finite numeric token", "non-integer-number"),
                ("007", "non-integer or non-finite numeric token", "non-integer-number"),
                ("+1", "non-integer or non-finite numeric token", "non-integer-number"),
                (".inf", "non-integer or non-finite numeric token", "non-integer-number"),
                ("-.inf", "non-integer or non-finite numeric token", "non-integer-number"),
                (".nan", "non-integer or non-finite numeric token", "non-integer-number"),
                ("-0", "noncanonical or oversized integer token", "noncanonical-integer"),
                ("123456789012345678", "noncanonical or oversized integer token",
                 "noncanonical-integer"),
                ("9007199254740992", "integer token exceeds interoperable range",
                 "integer-range")):
            with self.subTest(token=token):
                refused(self, f"a: {token}\n", needle, code)

    def test_anchors_aliases_and_tags(self):
        for text, needle, code in (
                ("a: &anc 1\n", "unsupported scalar indicator", "authoring-construct"),
                ("a: *anc\n", "unsupported scalar indicator", "authoring-construct"),
                ("a: !!str x\n", "unsupported scalar indicator", "authoring-construct"),
                ("a: >\n  text\n", "unsupported construct", ""),
                ("a: [&anc 1]\n", "anchors, aliases and tags are not supported", ""),
                ("a: [*anc]\n", "anchors, aliases and tags are not supported", "")):
            with self.subTest(text=text):
                refused(self, text, needle, code)

    def test_merge_keys_and_block_scalars(self):
        refused(self, "<<: x\n", "merge keys and block scalars are not supported")
        refused(self, "a: |\n  text\n", "unsupported construct")
        refused(self, "a: |-\n  text\n", "unsupported construct")

    def test_explicit_keys_and_empty_keys_and_empty_values(self):
        refused(self, "? a\n: 1\n", "explicit keys are not supported")
        refused(self, ": 1\n", "empty mapping key")
        refused(self, "a:\n", "empty plain scalar")
        refused(self, "a: \n", "empty plain scalar")
        refused(self, "a: []\nb:\n", "empty plain scalar")
        refused(self, "a: [1, ,2]\n", "anchors, aliases and tags are not supported")

    def test_multi_line_plain_scalars(self):
        refused(self, "a: one\n  two\n", "multi-line plain scalars are not supported")
        refused(self, "a: one\nb: two\n  three\n", "multi-line plain scalars are not supported")
        refused(self, "a:\n  b: one\n    two\n", "multi-line plain scalars are not supported")

    def test_unbalanced_or_unterminated_collections(self):
        for text, needle in (
                ("a: [1, 2\n", "unterminated flow sequence"),
                ("a: [1, 2}\n", "expected ',' or ']' in flow sequence"),
                ("a: [1, 2,]\n", "trailing comma in flow sequence"),
                ("a: {b}\n", "flow mapping entry needs ':' after its key"),
                ("a: {b: 1,}\n", "trailing comma in flow mapping"),
                ("a: {b: 1\n", "unterminated flow mapping"),
                ("a: ]\n", "unsupported construct"),
                ("a: [1,\n  2]\n", "truncated flow collection"),
                ('a: "x\n', "unterminated quoted scalar"),
                ("a: 'x\n", "unterminated quoted scalar"),
                ("a: ''x''\n", "unterminated quoted scalar"),
                ('a: ["x]\n', "unterminated quoted scalar in flow collection"),
                (r'a: "x\q"' + "\n", "unsupported escape")):
            with self.subTest(text=text):
                refused(self, text, needle)

    def test_flow_indicator_in_plain_scalar(self):
        refused(self, "a: [>x]\n", "unsupported indicator")
        refused(self, "a: [?x]\n", "unsupported indicator")

    def test_structure_errors(self):
        refused(self, "a: 1\nb\n", "expected 'key: value' in a block mapping")
        refused(self, "1\na: 2\n", "content after the document root")
        refused(self, "- 1\n  - 2\n", "unexpected indentation inside a sequence")
        refused(self, "- 1\n-\n", "empty sequence entry")
        refused(self, "\n\n# only a comment\n", "empty or unsupported document")
        refused(self, "", "empty or unsupported document")

    def test_load_yaml_requires_an_object_root(self):
        for text in ("- 1\n", "scalar\n", "[]\n"):
            with self.subTest(text=text):
                with self.assertRaises(ys.InvalidContract) as caught:
                    ys.load_yaml(text)
                self.assertIn("top-level document must be an object", str(caught.exception))

    def test_encoding_and_byte_order_mark(self):
        refused(self, b"a: \xff\n", "source must be valid UTF-8")
        refused(self, "\ufeffa: 1\n", "byte order mark")


class ResourceLimitTests(unittest.TestCase):
    """The ceilings are the reference's, and they bind on both sides of the wire."""

    def test_byte_ceiling_on_input(self):
        refused(self, b"# " + b"x" * (ys.MAX_BYTES + 1), "exceeds 1 MiB")

    def test_nesting_ceiling(self):
        refused(self, "a: " + "[" * (ys.MAX_DEPTH + 1) + "]" * (ys.MAX_DEPTH + 1),
                "nesting limit exceeded", "resource-limit")

    def test_node_ceiling(self):
        refused(self, "- 1\n" * (ys.MAX_NODES + 1), "event limit exceeded")

    def test_the_boundary_itself_is_still_accepted(self):
        # MAX_DEPTH counts list levels, so a 48-level document parses and dumps and a
        # 49-level one is refused on both sides.
        self.assertEqual(ys.parse_yaml("[" * ys.MAX_DEPTH + "]" * ys.MAX_DEPTH),
                         nest(ys.MAX_DEPTH - 1))
        self.assertEqual(ys.dump_yaml(nest(ys.MAX_DEPTH - 1)),
                         b"[" * ys.MAX_DEPTH + b"]" * ys.MAX_DEPTH + b"\n")
        with self.assertRaises(ys.InvalidContract):
            ys.dump_yaml(nest(ys.MAX_DEPTH))


class ScalarHelperTests(unittest.TestCase):
    def test_strict_int_accepts_the_canonical_interoperable_range(self):
        self.assertEqual(ys.strict_int("0"), 0)
        self.assertEqual(ys.strict_int("-9007199254740991"), -9007199254740991)
        self.assertEqual(ys.strict_int("9007199254740991"), 9007199254740991)

    def test_strict_int_refuses_the_tokens_the_dialect_excludes(self):
        for token in ("-0", "00", "+1", "1e1", "1.0", "9007199254740992",
                      "1234567890123456789"):
            with self.subTest(token=token):
                with self.assertRaises(ys.InvalidContract):
                    ys.strict_int(token)

    def test_plain_scalar_is_the_implicit_typing_authority(self):
        self.assertIs(ys.plain_scalar("true"), True)
        self.assertIs(ys.plain_scalar("false"), False)
        self.assertIsNone(ys.plain_scalar("null"))
        self.assertEqual(ys.plain_scalar("17"), 17)
        self.assertEqual(ys.plain_scalar("engine"), "engine")
        with self.assertRaises(ys.InvalidContract):
            ys.plain_scalar("")

    def test_a_refusal_outside_the_source_context_carries_no_dialect_claim(self):
        with self.assertRaises(ys.InvalidContract) as caught:
            ys.fail("structure", "duplicate key")
        self.assertEqual(caught.exception.refusal, "")
        self.assertEqual(caught.exception.clause, "")
        self.assertIn("structure:", str(caught.exception))


class DumpYamlTests(unittest.TestCase):
    def test_dump_is_deterministic_and_key_sorted(self):
        self.assertEqual(ys.dump_yaml({"b": 1, "a": [1, "x", True, None]}),
                         b'{"a": [1,"x",true,null],"b": 1}\n')
        self.assertEqual(ys.dump_yaml({"a": {"z": 1, "b": 2}}), b'{"a": {"b": 2,"z": 1}}\n')
        self.assertEqual(ys.dump_yaml([]), b"[]\n")
        self.assertEqual(ys.dump_yaml({}), b"{}\n")
        self.assertEqual(ys.dump_yaml(None), b"null\n")
        self.assertEqual(ys.dump_yaml(-17), b"-17\n")
        self.assertEqual(ys.dump_yaml("two\nlines"), b'"two\\nlines"\n')

    def test_dump_refuses_values_the_dialect_cannot_hold(self):
        for value, needle, code in (
                ({1: "a"}, "mapping keys must be strings", "non-string-key"),
                (1.5, "unsupported YAML value", ""),
                (2**53, "integer token exceeds interoperable range", "integer-range"),
                ("\ud800", "invalid Unicode surrogate", "lone-surrogate"),
                ("x" * (ys.MAX_BYTES + 1), "exceeds 1 MiB", "")):
            with self.subTest(needle=needle):
                with self.assertRaises(ys.InvalidContract) as caught:
                    ys.dump_yaml(value)
                self.assertIn(needle, str(caught.exception))
                self.assertEqual(caught.exception.refusal, code)

    def test_every_dumped_document_parses_back_to_the_same_value(self):
        values = [{"a": 1}, {"list": [1, 2, {"deep": ["x", None, True]}]},
                  {"empty": {}, "quoted": 'has " and : and #'},
                  {"unicode": "naïve 日本", "negative": -17, "biggest": 9007199254740991},
                  [1, "two", {"three": [True, False, None]}], "plain", 7, True, [], {}]
        for value in values:
            with self.subTest(value=value):
                raw = ys.dump_yaml(value)
                self.assertEqual(ys.parse_yaml(raw), value)
                self.assertEqual(ys.dump_yaml(ys.parse_yaml(raw)), raw)


if __name__ == "__main__":
    unittest.main()
