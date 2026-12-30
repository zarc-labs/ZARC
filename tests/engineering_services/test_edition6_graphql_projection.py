# SPDX-License-Identifier: Apache-2.0
"""Tests for the Edition 6 GraphQL SDL metadata projection.

Every tuple asserted here is read from the pinned Edition 6 corpus and the committed ledger at test time
through ``engineering.integration.oaif.edition6_interop_ledger`` (``load_ledger``, ``catalogue_rows``,
``conversion_factor``, ``READ_ONLY_TARGETS``); nothing about the row is restated from memory.

The emphasis is refusal. A parser that only accepts its own writer's output proves nothing, so most of this
module feeds the reader documents that are *almost* right -- an unbalanced brace, a field with no type, a
duplicate type name, a directive cut off mid-argument-list, a bad string escape -- and asserts the exact
refusal token. The writer side is pinned with hand-computed SDL text, including the ``@deprecated(reason:)``
line carrying a permitted loss, so the emitted format is fixed rather than self-consistent.

Scope of the claim: this is in-process schema text. No GraphQL engine, server, validator or client parsed
any document here, so nothing in this file evidences query execution, schema validation, or
interoperability with a GraphQL toolchain.

Module layout after the size split: :mod:`engineering.integration.oaif.edition6_graphql_schema` is the SDL
text grammar -- the name law, the literal and description codecs, ``tokenize``, ``parse_sdl`` and
``GraphqlRefusal`` -- and :mod:`engineering.integration.oaif.edition6_graphql_projection` is the Edition 6
layer -- ``tuple_for_row``, ``project_bundle``, ``emit_sdl``, ``extract_rows`` and the two-channel
cross-checks. The grammar names are imported from the module that defines them; the projection module
re-exports them, and ``test_the_projection_surface_still_names_every_moved_symbol`` pins that both paths
resolve to the same objects, so a caller catching ``projection.GraphqlRefusal`` still catches the refusal
the parser raises.
"""
from __future__ import annotations

import hashlib
import inspect
import re
import unittest
from decimal import Decimal

from engineering.integration.oaif import edition6_graphql_projection as projection
from engineering.integration.oaif import edition6_graphql_schema as schema
from engineering.integration.oaif.edition6_graphql_projection import (
    assert_unit_identity, emit_sdl, extract_rows, parse_loss_reason, project_bundle, project_pinned,
    scalar_for, tuple_for_row,
)
from engineering.integration.oaif.edition6_graphql_schema import (
    GraphqlRefusal, MAX_INPUT, check_graphql_name, claim_field, decode_description, decode_string,
    encode_description, encode_string, is_graphql_name, parse_sdl, split_pipes, tokenize,
)
from engineering.integration.oaif.edition6_interop_ledger import (
    READ_ONLY_TARGETS, catalogue_rows, conversion_factor, load_ledger,
)

LEDGER_ROW_ID = "E6I-14-GRAPHQL"
TUPLE_FIELDS = ("selector", "member", "datatype", "unit", "edition", "direction")
CARRIER_LINE = ("directive @oaif6(target: String!, edition: String!, selector: String!, member: String!, "
                "datatype: String!, unit: String!, meaning: String!, direction: String!) repeatable on "
                "FIELD_DEFINITION | OBJECT | SCALAR")
ONE_ROW_SCHEMA = "type Query {\n  a: Int\n}\n"


def register_row() -> dict[str, object]:
    """The committed ledger register row this lane serves, read at call time."""
    hits = [row for row in load_ledger()["rows"] if row.get("id") == LEDGER_ROW_ID]
    if len(hits) != 1:
        raise AssertionError(f"expected exactly one {LEDGER_ROW_ID} row in the ledger, found {len(hits)}")
    return hits[0]


def corpus_rows() -> list[dict[str, object]]:
    """The pinned Edition 6 catalogue rows for the family this module projects."""
    return sorted((row for row in catalogue_rows().values() if row["target"] == projection.TARGET),
                  key=lambda row: str(row["selector"]))


def corpus_row() -> dict[str, object]:
    rows = corpus_rows()
    if not rows:
        raise AssertionError("the pinned catalogue carries no GraphQL row to key the tests to")
    return rows[0]


def mapping_row(**overrides: object) -> dict[str, object]:
    """One Edition 6 mapping row in the shape of ``edition6/mappings.json``, from the corpus row."""
    base = corpus_row()
    row: dict[str, object] = {"target": base["target"], "edition": base["edition"],
                             "selector": base["selector"], "member": base["member"],
                             "datatype": base["datatype"], "unit": base["unit"],
                             "meaning": base["meaning"], "loss": list(base["loss"]),
                             "mandatory": list(base["mandatory"])}
    row.update(overrides)
    return row


def project(rows: list[dict[str, object]], **kwargs: object) -> dict[str, object]:
    """project_bundle over a hand-built bundle document, defaulting to the corpus edition."""
    kwargs.setdefault("edition", str(corpus_row()["edition"]))
    kwargs.setdefault("direction", "out")
    return project_bundle({"mapping": list(rows)}, **kwargs)  # type: ignore[arg-type]


def read_back(sdl: object) -> list[dict[str, object]]:
    """The whole reader path: SDL text back to Edition 6 tuples."""
    return extract_rows(parse_sdl(sdl))


def pinned_sdl() -> str:
    """The emitted document for the pinned tuple, as text."""
    return str(project([mapping_row()])["sdl"])


def tuple_text(row: dict[str, object], direction: str) -> str:
    """The directive argument list this projection spells for a resolved tuple."""
    return ", ".join(f'{key}: "{row[key]}"' for key in ("selector", "member", "datatype", "unit",
                                                        "edition", "direction", "meaning", "target"))


class Edition6GraphqlProjectionTest(unittest.TestCase):
    """Round trip, name law, parser refusal, exact text vectors, scalar/unit/direction laws."""

    def setUp(self) -> None:
        self.maxDiff = None

    def refuse(self, token: str, call: object) -> GraphqlRefusal:
        """Assert ``call`` refuses with exactly ``token``; return the refusal for further assertions."""
        with self.assertRaises(GraphqlRefusal) as caught:
            call()  # type: ignore[operator]
        self.assertEqual(token, caught.exception.reason)
        return caught.exception

    # ---------------------------------------------------------------- round trip

    def test_pinned_round_trip_equals_the_ledger_tuple(self):
        row = corpus_row()
        register = register_row()
        result = project_pinned(str(row["edition"]), str(row["selector"]))
        self.assertEqual("zarc.oaif6-graphql-projection/1", result["schema"])
        self.assertEqual(1, result["row_count"])
        # Interoperability wave A of 2026-12-30 added E6I-S-GRAPHQL-FWD, so the row the projection is
        # performed under and the catalogue row that declares the tuple are now two different rows. The
        # assertion pins both: an artifact that quietly reported only the admitting row would read as a
        # promotion of E6I-14-GRAPHQL, which the ledger's own ceiling law forbids.
        self.assertEqual(LEDGER_ROW_ID, result["authority_row_id"])
        self.assertEqual("E6I-S-GRAPHQL-FWD", result["ledger_row_id"])
        self.assertEqual(register_row()["evidence_tier"], result["authority_evidence_tier"])
        self.assertEqual("DECLARATION", result["authority_evidence_tier"])
        self.assertEqual("METADATA_PROJECTION", result["ledger_evidence_tier"])
        self.assertEqual("edition6/mappings.json", result["authority_source"])
        back = read_back(result["sdl"])
        self.assertEqual(1, len(back))
        for field in ("selector", "member", "datatype", "unit", "edition"):
            self.assertEqual(row[field], back[0][field], f"{field} did not survive the round trip")
        self.assertEqual(register["direction"], back[0]["direction"], "direction came from the register")
        self.assertEqual(register["permitted_loss"], back[0]["loss"], "the declared loss rode the document")
        self.assertEqual(register["required_preservation"], ["meaning"])
        for field in TUPLE_FIELDS + ("meaning", "target", "loss"):
            self.assertEqual(result["rows"][0][field], back[0][field], f"{field} differs after the read")

    def test_multi_row_bundle_round_trips_in_emitted_order(self):
        rows = [mapping_row(selector=name, member=member, datatype=datatype, loss=list(loss))
                for name, member, datatype, loss in (("Alpha", "property", "uint16", ("freshness",)),
                                                     ("beta", "property", "string", ("freshness",)),
                                                     ("Gamma", "struct", "uint64",
                                                      ("freshness", "serialization")),
                                                     ("delta", "struct", "float32", ("freshness",)))]
        result = project(rows)
        self.assertEqual(4, result["row_count"])
        back = read_back(result["sdl"])
        self.assertEqual(["Alpha", "beta", "Gamma", "delta"], [item["selector"] for item in back])
        self.assertEqual(len(result["rows"]), len(back))
        for source, read in zip(result["rows"], back):
            self.assertEqual(dict(source), read)
            for field in TUPLE_FIELDS + ("meaning", "target"):
                self.assertEqual(source[field], read[field])

    def test_round_trip_survives_quotes_pipes_and_newlines_in_meaning(self):
        nasty = 'a "quoted" | pipe \\ slash\nnewline'
        row = mapping_row(meaning=nasty)
        back = read_back(project([row])["sdl"])
        self.assertEqual(1, len(back))
        self.assertEqual(nasty, back[0]["meaning"], "a pipe inside a quoted value must not split it")
        self.assertEqual(row["unit"], back[0]["unit"])
        self.assertEqual(row["selector"], back[0]["selector"])

    def test_projection_digest_pins_the_exact_bytes(self):
        result = project([mapping_row()])
        sdl = str(result["sdl"])
        self.assertEqual(hashlib.sha256(sdl.encode("utf-8")).hexdigest(), result["sdl_sha256"])
        self.assertEqual(sdl, str(project([mapping_row()])["sdl"]), "emission must be deterministic")

    def test_record_marks_every_external_claim_not_run(self):
        result = project_pinned(str(corpus_row()["edition"]), str(corpus_row()["selector"]))
        for key in ("query_execution", "validator", "delivery", "acceptance"):
            self.assertEqual(projection.NOT_RUN, result[key], f"{key} must not be claimed")
        self.assertEqual("NONE", result["write_authority"])
        self.assertEqual("NOT_CONFERRED", result["native_protocol_support"])
        self.assertEqual(projection.SCOPE, result["scope"])
        self.assertTrue(result["read_only_target"])
        self.assertIn("NOT_QUERYABLE", projection.SCOPE)

    # ------------------------------------------------------------------ name law

    def test_dotted_selector_refuses_instead_of_sanitizing(self):
        self.assertTrue(is_graphql_name("Vehicle"))
        self.assertFalse(is_graphql_name("Vehicle.Speed"))
        self.assertFalse(is_graphql_name(""))
        row = mapping_row(selector="Vehicle.Speed")
        self.refuse("NAME_INVALID", lambda: project([row]))
        error = self.refuse("NAME_INVALID", lambda: emit_sdl([tuple_for_row(row, direction="out")],
                                                            edition=str(corpus_row()["edition"])))
        self.assertIn("refuses rather than sanitizing", str(error))
        self.refuse("NAME_INVALID", lambda: check_graphql_name("a.b", "selector"))

    def test_reserved_builtin_and_malformed_names_refuse(self):
        # is_graphql_name is the grammar only; the reserved-prefix law is check_graphql_name's.
        self.assertTrue(is_graphql_name("__Schema"))
        self.refuse("NAME_RESERVED", lambda: check_graphql_name("__Schema", "type"))
        self.refuse("NAME_TAKEN_BY_BUILT_IN", lambda: check_graphql_name("String", "selector"))
        self.refuse("NAME_TAKEN_BY_BUILT_IN", lambda: check_graphql_name("Int", "type"))
        for bad in ("", "1Speed", "Spe ed", "Spe-ed", "Spe.ed", "sp\u00e9", None, 7, ["a"], b"x"):
            self.refuse("NAME_INVALID", lambda value=bad: check_graphql_name(value, "selector"))
        for good in ("Speed", "_speed", "_1", "a0", "Uint64"):
            self.assertEqual(good, check_graphql_name(good, "selector"))

    def test_claim_field_refuses_exact_and_case_folded_duplicates(self):
        taken: dict[str, str] = {}
        self.assertEqual("Speed", claim_field(taken, "Speed", "field of Query"))
        self.assertEqual({"speed": "Speed"}, taken)
        self.refuse("NAME_COLLISION", lambda: claim_field(taken, "Speed", "field of Query"))
        error = self.refuse("NAME_COLLISION", lambda: claim_field(taken, "speed", "field of Query"))
        self.assertIn("case-insensitively", str(error))
        self.assertIn("refusing rather than choosing one spelling", str(error))
        self.assertEqual("Rpm", claim_field({}, "Rpm", "field of Query"))

    def test_emitter_refuses_two_selectors_that_fold_together(self):
        rows = [mapping_row(selector="Speed"), mapping_row(selector="speed")]
        self.refuse("NAME_COLLISION", lambda: project(rows))

    def test_emitter_refuses_a_member_colliding_with_an_introduced_scalar(self):
        rows = [mapping_row(selector="Speed", member="Uint64"),
                mapping_row(selector="Rpm", member="property", datatype="uint64",
                            loss=["freshness", "serialization"])]
        self.refuse("NAME_COLLISION", lambda: project(rows))

    def test_emitter_refuses_a_selector_or_member_occupying_the_query_root(self):
        self.refuse("NAME_TAKEN_BY_ROOT", lambda: project([mapping_row(selector="Query")]))
        self.refuse("NAME_TAKEN_BY_ROOT", lambda: project([mapping_row(member="Query")]))

    # ----------------------------------------------------------------- reader law

    def test_reader_refuses_an_unclosed_object_body(self):
        sdl = pinned_sdl()
        self.assertEqual("}", sdl[sdl.rfind("}")])
        self.refuse("SDL_BRACES_UNBALANCED", lambda: parse_sdl(sdl[: sdl.rfind("}")]))
        self.refuse("SDL_TRUNCATED", lambda: parse_sdl("type"))

    def test_reader_refuses_a_stray_closing_brace(self):
        self.refuse("SDL_KEYWORD_EXPECTED", lambda: parse_sdl(pinned_sdl() + "}\n"))

    def test_reader_refuses_a_field_without_a_type(self):
        sdl = pinned_sdl()
        self.assertIn("Speed: Int", sdl)
        self.refuse("SDL_COLON_EXPECTED", lambda: parse_sdl(sdl.replace("Speed: Int", "Speed", 1)))
        self.refuse("SDL_TYPE_EXPECTED", lambda: parse_sdl(sdl.replace("Speed: Int", "Speed:", 1)))

    def test_reader_refuses_a_duplicate_type_name(self):
        self.refuse("DUPLICATE_TYPE_NAME",
                    lambda: parse_sdl(ONE_ROW_SCHEMA + "\n" + ONE_ROW_SCHEMA.replace("a: Int", "b: Int")))
        self.refuse("DUPLICATE_TYPE_NAME", lambda: parse_sdl(ONE_ROW_SCHEMA + "\nscalar Speed\ntype Speed {\n  a: Int\n}\n"))
        self.refuse("DUPLICATE_TYPE_NAME", lambda: parse_sdl(pinned_sdl().replace("type property",
                                                                                  "type Query", 1)))
        scalar_doc = str(project([mapping_row(datatype="uint64",
                                             loss=["freshness", "serialization"])])["sdl"])
        self.refuse("DUPLICATE_TYPE_NAME", lambda: parse_sdl(scalar_doc + "\nscalar Uint64\n"))

    def test_reader_refuses_a_truncated_directive(self):
        self.refuse("SDL_BRACES_UNBALANCED",
                    lambda: parse_sdl('type Query {\n  a: Int @oaif6(selector: "a"'))
        self.refuse("SDL_NAME_EXPECTED",
                    lambda: parse_sdl('type Query {\n  a: Int @oaif6(7: "a")\n}\n'))
        bare = "type Query {\n  a: Int @oaif6\n}"
        parse_sdl(bare)  # legal SDL the writer could meet; it simply carries no tuple
        self.refuse("ROW_INCOMPLETE", lambda: extract_rows(parse_sdl(bare)))
        incomplete = pinned_sdl().replace(', unit: "1"', "", 1)
        self.assertNotEqual(pinned_sdl(), incomplete)
        self.refuse("ROW_INCOMPLETE", lambda: extract_rows(parse_sdl(incomplete)))

    def test_reader_refuses_a_bad_string_escape(self):
        sdl = pinned_sdl()
        self.refuse("STRING_ESCAPE_INVALID",
                    lambda: parse_sdl(sdl.replace('selector: "Speed"', 'selector: "S\\qeed"', 1)))
        self.refuse("STRING_ESCAPE_INVALID", lambda: decode_string('"a \\u12"'))
        self.refuse("STRING_MALFORMED", lambda: decode_string('"a \\'))
        self.refuse("STRING_MALFORMED", lambda: decode_string('"unclosed'))
        self.refuse("STRING_MALFORMED", lambda: decode_string('"'))
        self.assertEqual("a", decode_string('"\\u0061"'))
        self.assertEqual('q"\n', decode_string('"q\\"\\n"'))
        self.assertEqual('a"""b', decode_string('"""a\\"""b"""'))

    def test_reader_refuses_an_unterminated_string(self):
        sdl = pinned_sdl()
        self.refuse("SDL_STRING_UNTERMINATED",
                    lambda: parse_sdl(sdl.replace('selector: "Speed"', 'selector: "Speed', 1)))
        self.refuse("SDL_STRING_UNTERMINATED", lambda: parse_sdl('type Query {\n  "a\nb": Int\n}\n'))
        self.refuse("SDL_STRING_UNTERMINATED", lambda: parse_sdl(ONE_ROW_SCHEMA + '"""open block\n'))
        self.refuse("SDL_STRING_UNTERMINATED", lambda: decode_string('"""open'))

    def test_reader_refuses_junk_and_non_text_and_oversized_input(self):
        sdl = pinned_sdl()
        self.refuse("SDL_TOKEN_INVALID", lambda: parse_sdl(sdl + "\n?\n"))
        self.refuse("SDL_TOKEN_INVALID", lambda: parse_sdl("type Query {\n  a: \u00e9\n}\n"))
        for bad in (None, b"bytes", 17, ["type Query"], ""):
            self.refuse("SDL_INVALID", lambda value=bad: parse_sdl(value))
        self.refuse("SDL_EMPTY", lambda: parse_sdl("   \n# only a comment\n"))
        self.refuse("SDL_TOO_LARGE", lambda: parse_sdl("x" * (MAX_INPUT + 1)))
        self.assertEqual(MAX_INPUT, schema.MAX_INPUT)
        self.assertEqual(MAX_INPUT, projection.MAX_INPUT, "the re-export is the same bound, not a copy")

    def test_reader_refuses_constructs_the_writer_never_emits(self):
        for body, token in (("interface Node {\n  id: ID\n}\n", "SDL_CONSTRUCT_UNSUPPORTED"),
                            ("union U = A | B\n", "SDL_CONSTRUCT_UNSUPPORTED"),
                            ("input In {\n  a: Int\n}\n", "SDL_CONSTRUCT_UNSUPPORTED"),
                            ("enum E {\n  A\n}\n", "SDL_CONSTRUCT_UNSUPPORTED"),
                            ("extend type Query {\n  a: Int\n}\n", "SDL_CONSTRUCT_UNSUPPORTED"),
                            ("schema {\n  query: Query\n}\n", "SCHEMA_DEFINITION_UNSUPPORTED"),
                            ("type A implements B {\n  a: Int\n}\n", "SDL_SYNTAX"),
                            ("type Query {\n  a: Int\n}\ntype 7 {\n  b: Int\n}\n", "SDL_NAME_EXPECTED"),
                            ("query {\n  a\n}\n", "SDL_KEYWORD_UNKNOWN")):
            with self.subTest(body=body.split("\n")[0]):
                self.refuse(token, lambda value=body: parse_sdl(value))

    def test_reader_refuses_an_empty_or_typeless_document(self):
        self.refuse("SDL_EMPTY_TYPE", lambda: parse_sdl(ONE_ROW_SCHEMA + "\ntype Empty {\n}\n"))
        self.refuse("SDL_NO_TYPES", lambda: parse_sdl("scalar Only\n"))
        self.refuse("SDL_DANGLING_DESCRIPTION", lambda: parse_sdl('"OAIF6 probe"'))

    def test_reader_refuses_redeclarations_and_unusable_directives(self):
        # Wave C ordering repair: at the two declaration sites the built-in redefinition test now runs
        # before check_graphql_name, so a scalar or type taking a built-in name speaks the specific law
        # (BUILTIN_SCALAR_REDECLARED). Both orders refused; only the reported token changed. The split is
        # pinned in both directions by test_a_redeclared_builtin_scalar_refuses_by_the_specific_law...
        self.refuse("BUILTIN_SCALAR_REDECLARED", lambda: parse_sdl(ONE_ROW_SCHEMA + "\nscalar String\n"))
        self.refuse("BUILTIN_SCALAR_REDECLARED", lambda: parse_sdl("type String {\n  a: Int\n}\n"))
        self.refuse("DIRECTIVE_REDECLARED",
                    lambda: parse_sdl("directive @deprecated(reason: String) on FIELD_DEFINITION\n\n"
                                      + ONE_ROW_SCHEMA))
        self.refuse("DIRECTIVE_REDECLARED", lambda: parse_sdl(CARRIER_LINE + "\n\n" + CARRIER_LINE
                                                              + "\n\n" + ONE_ROW_SCHEMA))
        sdl = pinned_sdl()
        self.refuse("DIRECTIVE_UNDECLARED",
                    lambda: parse_sdl(sdl.replace("@oaif6(selector:", "@bogus(selector:")))
        self.refuse("DIRECTIVE_ARGUMENT_DUPLICATE",
                    lambda: parse_sdl(sdl.replace('selector: "Speed"',
                                                  'selector: "Speed", selector: "Speed"', 1)))
        self.refuse("DIRECTIVE_LOCATION",
                    lambda: parse_sdl("directive @onlyarg on ARGUMENT_DEFINITION\n\n" + ONE_ROW_SCHEMA
                                      .replace("a: Int", 'a: Int @onlyarg')))
        self.refuse("SDL_VALUE_UNSUPPORTED",
                    lambda: parse_sdl("directive @x(a: = 5) repeatable on FIELD_DEFINITION\n\n"
                                      + ONE_ROW_SCHEMA))
        self.refuse("SDL_NAME_EXPECTED",
                    lambda: parse_sdl("directive @x(a: Int = 5) repeatable on FIELD_DEFINITION\n\n"
                                      + ONE_ROW_SCHEMA))
        self.refuse("SDL_VALUE_UNSUPPORTED",
                    lambda: parse_sdl("type Query {\n  a: Int @oaif6(selector: 5)\n}\n"))
        self.refuse("SDL_VALUE_UNSUPPORTED",
                    lambda: parse_sdl("type Query {\n  a: Int @oaif6(selector: true)\n}\n"))

    def test_reader_refuses_a_write_direction_tuple_the_writer_refuses_to_emit(self):
        """The defect this successor found and fixed: the reader accepted what the emitter refuses.

        Without the write-law block in ``_merge``
        (``src/engineering/integration/oaif/edition6_graphql_projection.py``) every assertion here fails:
        the forged document parses and ``extract_rows`` hands back a tuple claiming an inbound leg for a
        target LANGUAGE.md:48 declares read-only.
        """
        sdl = pinned_sdl()
        self.assertIn('direction: "out"', sdl)
        self.assertIn(projection.TARGET, READ_ONLY_TARGETS)
        for direction in ("in", "both"):
            forged = sdl.replace('direction: "out"', f'direction: "{direction}"')
            self.assertNotEqual(sdl, forged)
            error = self.refuse("TARGET_READ_ONLY", lambda body=forged: extract_rows(parse_sdl(body)))
            self.assertIn("LANGUAGE.md:48", str(error))
            self.assertTrue(error.missing_authority)
        foreign = sdl.replace('target: "GraphQL"', 'target: "VSS"')
        self.assertNotEqual(sdl, foreign)
        self.refuse("TARGET_UNSUPPORTED", lambda: extract_rows(parse_sdl(foreign)))

    def test_reader_refuses_a_document_whose_two_channels_disagree(self):
        sdl = pinned_sdl()
        for label, body, token in (
                ("unit", sdl.replace('unit=\\"1\\"', 'unit=\\"km/h\\"', 1), "DECLARATION_DISAGREEMENT"),
                ("selector", sdl.replace('selector: "Speed"', 'selector: "Other"', 1),
                 "DECLARATION_DISAGREEMENT"),
                ("loss", sdl.replace('@deprecated(reason: "OAIF6 permitted loss: freshness")', "", 1),
                 "DECLARATION_DISAGREEMENT"),
                ("field type", sdl.replace("Speed: Int", "Speed: Float"), "DECLARATION_DISAGREEMENT"),
                ("description", sdl.replace("OAIF6 projected selector", "plain prose", 1),
                 "DESCRIPTION_MISSING")):
            self.assertNotEqual(sdl, body, f"the {label} mutation must be visible")
            with self.subTest(channel=label):
                self.refuse(token, lambda value=body: extract_rows(parse_sdl(value)))
        self.refuse("QUERY_ROOT_MISSING", lambda: extract_rows(parse_sdl("type property {\n  a: Int\n}\n")))
        self.refuse("SCALAR_UNDECLARED",
                    lambda: extract_rows(parse_sdl(sdl.replace("Speed: Int", "Speed: Custom"))))
        self.refuse("MEMBER_GROUP_MISSING",
                    lambda: extract_rows(parse_sdl(sdl.replace('member: "property"', 'member: "ghost"'))))
        self.refuse("GROUP_FIELD_UNBACKED",
                    lambda: extract_rows(parse_sdl(sdl.replace("type property {",
                                                               "type property {\n  extra: Int", 1))))
        self.refuse("SDL_PARSED_FORM_INVALID", lambda: extract_rows({"nope": 1}))
        self.refuse("SDL_PARSED_FORM_INVALID", lambda: extract_rows("nope"))
        self.refuse("QUERY_ROOT_MISSING", lambda: extract_rows({"types": {}}))
        self.assertEqual([], extract_rows({"types": {"Query": {"fields": []}}, "scalars": {}}))

    # ------------------------------------------------------------- text vectors

    def test_emitted_document_matches_hand_written_text_for_the_pinned_row(self):
        row, register = corpus_row(), register_row()
        direction = str(register["direction"])
        result = project_pinned(str(row["edition"]), str(row["selector"]))
        loss = ";".join(sorted(register["permitted_loss"]))
        args = tuple_text(dict(row, direction=direction), direction)
        line = f'  {row["selector"]}: Int @oaif6({args}) @deprecated(reason: "OAIF6 permitted loss: {loss}")'
        columns = (f'datatype=\\"{row["datatype"]}\\" | direction=\\"{direction}\\" '
                   f'| edition=\\"{row["edition"]}\\" | meaning=\\"{row["meaning"]}\\" '
                   f'| member=\\"{row["member"]}\\" | selector=\\"{row["selector"]}\\" '
                   f'| target=\\"{row["target"]}\\" | unit=\\"{row["unit"]}\\""')
        expected = "\n".join([
            CARRIER_LINE,
            "",
            f'"OAIF6 query root | edition=\\"{row["edition"]}\\" | target=\\"{row["target"]}\\" '
            '| write_path=\\"NONE_READ_ONLY_TARGET\\""',
            "type Query {",
            f'  "OAIF6 projected selector | {columns}',
            line,
            "}",
            "",
            f'"OAIF6 member group | edition=\\"{row["edition"]}\\" | member=\\"{row["member"]}\\" '
            f'| target=\\"{row["target"]}\\""',
            f"type {row['member']} {{",
            f'  "OAIF6 projected member | {columns}',
            line,
            "}",
            "",
        ])
        self.assertEqual(expected, result["sdl"])
        self.assertIn('@deprecated(reason: "OAIF6 permitted loss: freshness")', result["sdl"])
        self.assertEqual(["property"], [item["member"] for item in read_back(result["sdl"])])

    def test_introduced_scalar_is_declared_with_its_own_description_block(self):
        row = mapping_row(datatype="uint64", loss=["freshness", "serialization"])
        lines = str(project([row])["sdl"]).split("\n")
        self.assertEqual(f'"OAIF6 introduced scalar | datatype=\\"uint64\\" | '
                         f'edition=\\"{row["edition"]}\\" | '
                         f'serialization=\\"NOT_DEFINED_BY_THIS_DOCUMENT\\" | '
                         f'target=\\"{projection.TARGET}\\""', lines[0])
        self.assertEqual("scalar Uint64", lines[1])
        self.assertEqual("", lines[2])
        self.assertIn(f'  {row["selector"]}: Uint64 @oaif6(', "\n".join(lines))
        self.assertEqual(("Uint64", False), scalar_for("uint64"))
        self.assertEqual(1, len(read_back("\n".join(lines))))

    def test_deprecated_reason_carries_the_declared_loss_and_reads_back(self):
        row = mapping_row(datatype="uint64", loss=["serialization", "freshness"])
        sdl = str(project([row])["sdl"])
        found = re.findall(r'@deprecated\(reason: "([^"]*)"\)', sdl)
        self.assertEqual(["OAIF6 permitted loss: freshness;serialization"] * 2, found,
                         "the tuple travels twice, so the loss must ride both copies")
        self.assertEqual(["freshness", "serialization"], parse_loss_reason(found[0]))
        self.assertEqual(["freshness", "serialization"], read_back(sdl)[0]["loss"])
        self.refuse("REASON_MALFORMED", lambda: parse_loss_reason("use the other field"))
        self.refuse("REASON_MALFORMED",
                    lambda: extract_rows(parse_sdl(sdl.replace("OAIF6 permitted loss: ", "obsolete: "))))

    def test_emitted_document_has_no_write_root_and_two_tuple_copies(self):
        sdl = pinned_sdl()
        self.assertEqual(3, sdl.count("@oaif6("), "one declaration and one use per tuple copy")
        self.assertEqual(2, len(re.findall(r": Int @oaif6\(", sdl)))
        self.assertEqual(1, len(re.findall(r"^type Query \{$", sdl, re.M)))
        self.assertEqual(1, len(re.findall(r"^directive @oaif6\(", sdl, re.M)))
        for absent in ("type Mutation", "type Subscription", "schema {", "@skip", "@include"):
            self.assertNotIn(absent, sdl)

    # ------------------------------------------------------- scalar and unit law

    def test_scalar_for_maps_the_vocabulary_and_refuses_the_rest(self):
        self.assertEqual(("Boolean", True), scalar_for("bool"))
        self.assertEqual(("Int", True), scalar_for("uint16"))
        self.assertEqual(("Int", True), scalar_for("int32"))
        self.assertEqual(("Int", True), scalar_for("uint8"))
        self.assertEqual(("Float", True), scalar_for("float32"))
        self.assertEqual(("Float", True), scalar_for("float64"))
        self.assertEqual(("String", True), scalar_for("string"))
        self.assertEqual(("Bytes", False), scalar_for("bytes"))
        for datatype in ("uint64", "int64"):
            scalar, states_domain = scalar_for(datatype)
            self.assertFalse(states_domain, f"{datatype} needs a type this document introduces")
            self.assertNotEqual("String", scalar, f"{datatype} must not be traded for String")
        for datatype in ("timestamp", "duration", "void", "complex128", "uint128"):
            error = self.refuse("DATATYPE_UNSUPPORTED", lambda value=datatype: scalar_for(value))
            self.assertIn("refuses rather than mapping it to String", str(error))
        for bad in ("", None, 3, ["int32"], b"int32"):
            self.refuse("DATATYPE_INVALID", lambda value=bad: scalar_for(value))
        self.assertNotIn("any", projection.SCALAR_VOCABULARY)
        self.assertEqual(set(projection.UNSUPPORTED_DATATYPES),
                         {"timestamp", "duration", "void"})

    def test_projection_refuses_a_datatype_outside_the_vocabulary(self):
        for datatype in ("timestamp", "complex128", "float128"):
            row = mapping_row(datatype=datatype)
            self.refuse("DATATYPE_UNSUPPORTED", lambda value=row: project([value]))
            self.refuse("DATATYPE_UNSUPPORTED", lambda value=row: tuple_for_row(value, direction="out"))

    def test_unit_identity_refuses_every_translation_including_the_five_eighteenths(self):
        row = corpus_row()
        self.assertEqual(row["unit"], assert_unit_identity(row["unit"], row["unit"]))
        self.assertEqual(Decimal(1), conversion_factor(str(row["unit"]), str(row["unit"])))
        self.assertEqual(Decimal("0.2777777777777777777777777778"), conversion_factor("km/h", "m/s"))
        self.assertEqual(Decimal("3.6"), conversion_factor("m/s", "km/h"))
        # The corpus unit is '1', so a real factor only appears between two named speed units. Both
        # directions refuse, and the refusal names the factor: a schema carries no value for it to act on.
        for source, wanted in (("km/h", "m/s"), ("m/s", "km/h")):
            error = self.refuse("UNIT_TRANSLATION_UNSUPPORTED",
                                lambda pair=(source, wanted): assert_unit_identity(*pair))
            self.assertIn("factor", str(error))
            self.refuse("UNIT_TRANSLATION_UNSUPPORTED",
                        lambda value=(source, wanted): project([mapping_row(unit=value[0])],
                                                               unit=value[1]))
        # An unmapped pair is refused by the ledger helper itself, in the ledger's refusal type: the
        # projection does not own the factor table. Named as a deferred item in the findings record.
        for wanted in ("km/h", "rpm", "m/s"):
            with self.assertRaises(ValueError) as caught:
                assert_unit_identity(row["unit"], wanted)
            self.assertEqual("CONVERSION_UNSUPPORTED", getattr(caught.exception, "reason", None))
            self.assertNotIsInstance(caught.exception, GraphqlRefusal)
        for bad in (None, 1, ["1"], b"1"):
            self.refuse("UNIT_INVALID", lambda value=bad: assert_unit_identity(row["unit"], value))
            self.refuse("UNIT_INVALID", lambda value=bad: assert_unit_identity(value, row["unit"]))

    def test_bundle_unit_argument_applies_the_same_identity_law(self):
        unit = str(corpus_row()["unit"])
        self.assertEqual(1, project([mapping_row()], unit=unit)["row_count"])
        with self.assertRaises(ValueError) as caught:
            project([mapping_row()], unit="km/h")
        self.assertEqual("CONVERSION_UNSUPPORTED", getattr(caught.exception, "reason", None))
        self.assertNotIsInstance(caught.exception, GraphqlRefusal)
        error = self.refuse("UNIT_TRANSLATION_UNSUPPORTED",
                           lambda: project([mapping_row(unit="m/s")], unit="km/h"))
        self.assertIn("schema carries no value", str(error))

    # ------------------------------------------------------------ direction law

    def test_direction_in_and_both_refuse_for_a_read_only_target(self):
        self.assertIn(projection.TARGET, READ_ONLY_TARGETS)
        self.assertIn("GraphQL", READ_ONLY_TARGETS)
        row = mapping_row()
        for direction in ("in", "both"):
            error = self.refuse("TARGET_READ_ONLY",
                                lambda value=direction: tuple_for_row(row, direction=value))
            self.assertIn("LANGUAGE.md:48", str(error))
            self.assertTrue(error.missing_authority)
            self.refuse("TARGET_READ_ONLY", lambda value=direction: project([row], direction=value))
        self.refuse("DIRECTION_INVALID", lambda: tuple_for_row(row, direction="sideways"))
        self.refuse("DIRECTION_INVALID", lambda: project([row], direction=""))
        self.assertEqual("out", register_row()["direction"], "the register admits only the read leg")
        self.assertIn("out", {"in", "out", "both"})

    # ---------------------------------------------------------------- row shape

    def test_row_shape_refusals_name_the_missing_column(self):
        self.refuse("ROW_SHAPE_INVALID", lambda: tuple_for_row("not a row", direction="out"))
        self.refuse("ROW_SHAPE_INVALID", lambda: tuple_for_row(None, direction="out"))
        for key in ("target", "edition", "selector", "member", "datatype", "unit", "meaning"):
            absent = mapping_row()
            del absent[key]
            self.refuse("ROW_SHAPE_INVALID", lambda value=absent: tuple_for_row(value, direction="out"))
            blank = mapping_row(**{key: ""})
            self.refuse("ROW_SHAPE_INVALID", lambda value=blank: tuple_for_row(value, direction="out"))
        self.refuse("ROW_SHAPE_INVALID",
                    lambda: tuple_for_row(mapping_row(loss="freshness"), direction="out"))
        self.refuse("ROW_SHAPE_INVALID", lambda: tuple_for_row(mapping_row(mandatory=[1]), direction="out"))
        self.refuse("ROW_SHAPE_INVALID", lambda: emit_sdl([{"selector": "a"}],
                                                          edition="October 2021"))
        self.refuse("ROW_SHAPE_INVALID", lambda: emit_sdl(["nope"], edition="October 2021"))

    def test_target_other_than_the_projected_family_refuses(self):
        self.refuse("TARGET_UNSUPPORTED", lambda: tuple_for_row(mapping_row(target="VSS"), direction="out"))
        self.refuse("TARGET_UNSUPPORTED", lambda: project([mapping_row()], target="SOME/IP"))
        self.refuse("ROWS_EMPTY_FOR_TARGET",
                    lambda: project_bundle({"mapping": [mapping_row(target="VSS")]},
                                           edition=str(corpus_row()["edition"])))

    def test_mandatory_obligations_a_schema_cannot_carry_refuse(self):
        for obligation in ("freshness", "quality", "value", "deadline", "sequence"):
            row = mapping_row(mandatory=[obligation], loss=[])
            self.refuse("PRESERVATION_UNAVAILABLE",
                        lambda value=row: tuple_for_row(value, direction="out"))
        unnamed = mapping_row(mandatory=["serialization"], loss=[])
        error = self.refuse("PRESERVATION_UNAVAILABLE", lambda: tuple_for_row(unnamed, direction="out"))
        self.assertIn("serialization", str(error))
        with self.assertRaises(ValueError) as caught:
            tuple_for_row(mapping_row(mandatory=["meaning"], loss=["meaning"]), direction="out")
        self.assertTrue(getattr(caught.exception, "reason", ""),
                        "an obligation that is also a declared loss must refuse")
        self.assertNotIsInstance(caught.exception, GraphqlRefusal)

    def test_a_caused_loss_the_row_did_not_declare_refuses(self):
        self.refuse("LOSS_UNDECLARED",
                    lambda: project([mapping_row(datatype="uint64", loss=["freshness"])]))
        self.refuse("LOSS_UNDECLARED", lambda: project([mapping_row(loss=[])]))
        honest = mapping_row(datatype="uint64", loss=["freshness", "serialization"])
        self.assertEqual(["freshness", "serialization"], read_back(project([honest])["sdl"])[0]["loss"])

    def test_bundle_shape_and_edition_discipline(self):
        for bad in (None, {}, {"mapping": {}}, [], "text"):
            self.refuse("BUNDLE_SHAPE_INVALID", lambda value=bad: project_bundle(value, edition="x"))
        self.refuse("BUNDLE_EMPTY", lambda: project_bundle({"mapping": []}, edition="x"))
        self.refuse("EDITION_INVALID", lambda: project([mapping_row()], edition=""))
        self.refuse("EDITION_INVALID", lambda: project([mapping_row()], edition=None))
        self.refuse("EDITION_INVALID", lambda: emit_sdl(project([mapping_row()])["rows"], edition=""))
        self.refuse("ROWS_EMPTY_FOR_TARGET", lambda: emit_sdl([], edition="October 2021"))
        mixed = [mapping_row(), mapping_row(selector="Rpm", edition="Edition 5")]
        self.refuse("EDITION_MIXED", lambda: project(mixed))

    def test_catalogue_crosscheck_refuses_an_invented_or_edited_tuple(self):
        pinned = catalogue_rows()
        key = (projection.TARGET, str(corpus_row()["edition"]), str(corpus_row()["selector"]))
        self.assertIn(key, pinned, "the corpus must carry the row the tests key to")
        self.refuse("PINNED_ROW_ABSENT", lambda: project([mapping_row(selector="Invented")],
                                                        catalogue=pinned))
        self.refuse("PINNED_ROW_DISAGREES", lambda: project([mapping_row(member="widget")],
                                                            catalogue=pinned))
        self.refuse("PINNED_ROW_DISAGREES",
                    lambda: project([mapping_row(datatype="uint64",
                                                 loss=["freshness", "serialization"])], catalogue=pinned))
        self.assertEqual(1, project([mapping_row()], catalogue=pinned)["row_count"])

    # --------------------------------------------------------------- primitives

    def test_encode_string_vectors(self):
        self.assertEqual('"a\\"b\\\\c\\nd\\te\\u0001f"', encode_string('a"b\\c\nd\te\x01f'))
        self.assertEqual('"ok"', encode_string("ok"))
        self.assertEqual('""', encode_string(""))
        self.assertEqual('"~"', encode_string("~"))
        self.refuse("VALUE_UNENCODABLE", lambda: encode_string("\x7f"))  # only 0x20..0x7E pass through raw
        self.refuse("VALUE_UNENCODABLE", lambda: encode_string("caf\u00e9"))
        self.refuse("VALUE_UNENCODABLE", lambda: encode_string("\u2028"))

    def test_description_carrier_round_trips_and_refuses_a_broken_body(self):
        pairs = {"b": "1|2", "a": 'x"y', "edition": str(corpus_row()["edition"])}
        text = encode_description("probe", pairs)
        self.assertEqual(text, projection.encode_description("probe", pairs),
                         "the description carrier is re-exported, not reimplemented")
        self.assertEqual("OAIF6 probe", text.split(" | ")[0])
        self.assertEqual(["a", "b", "edition"], [part.split("=")[0] for part in text.split(" | ")[1:]],
                         "columns must be sorted so the emitted bytes are fixed")
        back = decode_description(text)
        self.assertEqual("probe", back["kind"])
        self.assertEqual('x"y', back["a"])
        self.assertEqual("1|2", back["b"])
        self.assertIsNone(decode_description("just prose"))
        self.assertIsNone(decode_description(""))
        self.refuse("DESCRIPTION_MALFORMED", lambda: decode_description("OAIF6 "))
        self.refuse("DESCRIPTION_MALFORMED", lambda: decode_description("OAIF6 k | broken"))
        self.refuse("STRING_MALFORMED", lambda: decode_description('OAIF6 k | a="unclosed'))
        self.assertEqual(["a ", ' b="c|d"'], split_pipes('a | b="c|d"'))
        self.assertEqual(["", ""], split_pipes("|"))
        self.assertEqual(["plain"], split_pipes("plain"))

    def test_tokenize_yields_the_expected_token_stream(self):
        self.assertEqual([("name", "type"), ("name", "A"), ("punct", "{"), ("name", "b"), ("punct", ":"),
                          ("name", "Int"), ("punct", "}")], tokenize("type A { b: Int }"))
        self.assertEqual([("name", "type")], tokenize("# comment\n,type\n"))
        self.assertEqual([("string", '"a,b"')], tokenize('"a,b"'))
        self.assertEqual([("number", "-1.5e3")], tokenize("-1.5e3"))
        self.assertEqual([("block", '"""x"""')], tokenize('"""x"""'))
        self.assertEqual([("punct", c) for c in "{}[]():!@=|&"], tokenize("{}[]():!@=|&"))
        for bad in (b"x", None, "", 5):
            self.refuse("SDL_INVALID", lambda value=bad: tokenize(value))

    def test_module_boundary_holds_and_prose_makes_no_server_claim(self):
        """Both halves of the split: own header, own honest prose, no out-of-package import, own size."""
        for name, module in (("projection", projection), ("schema", schema)):
            with self.subTest(half=name):
                source = inspect.getsource(module)
                self.assertTrue(source.startswith("# SPDX-License-Identifier: Apache-2.0"))
                self.assertNotIn("edition6_document_projection", source, "the parallel lane is off-limits")
                lowered = source.lower()
                for claim in ("validated against a reference", "server compatible",
                              "compatible with any graphql", "interoperable with", "reference implementation"):
                    self.assertNotIn(claim, lowered, f"forbidden claim in prose: {claim}")
                self.assertIn("has ever executed these documents", source)
                self.assertIn("NOT RUN", source)
                engineering_imports = re.findall(r"^from\s+(engineering[\w.]*)", source, re.M)
                self.assertTrue(all(item.startswith("engineering.integration.oaif.")
                                    for item in engineering_imports),
                                f"{name} reaches outside the oaif package: {engineering_imports}")
                lines = len(source.splitlines())
                self.assertLess(lines, 1000, "the module must stay under the size ceiling")
                self.assertLessEqual(lines, 880,
                                     f"{name} sits in the 900-1000 band the size ledger reviews; split it")
        self.assertEqual(["engineering.integration.oaif.edition6_graphql_schema",
                          "engineering.integration.oaif.edition6_interop_ledger"],
                         sorted(re.findall(r"^from\s+(engineering[\w.]*)",
                                           inspect.getsource(projection), re.M)),
                         "the projection half imports the grammar half and the ledger, and nothing else")
        self.assertEqual([], re.findall(r"^from\s+(engineering[\w.]*)", inspect.getsource(schema), re.M),
                         "the grammar half is the leaf: no ZARC import at all, so no layering edge moves")

    def test_the_projection_surface_still_names_every_moved_symbol(self):
        """The split moved the grammar; it did not move the import path callers use.

        Every public name of :mod:`edition6_graphql_schema` is bound on
        :mod:`edition6_graphql_projection` and is the *same object*, so code written against the projection
        before the split keeps working -- including ``except projection.GraphqlRefusal`` around a refusal the
        parser raises from the grammar half.
        """
        for symbol in schema.__all__:
            self.assertTrue(hasattr(projection, symbol), f"projection lost {symbol!r} in the split")
            self.assertIs(getattr(schema, symbol), getattr(projection, symbol),
                          f"{symbol} is a copy on the re-export path, not the moved object")
            self.assertIn(symbol, projection.__all__, f"{symbol} moved without being re-exported")
        self.assertIs(GraphqlRefusal, projection.GraphqlRefusal)
        with self.assertRaises(projection.GraphqlRefusal) as caught:
            tokenize(b"bytes")
        self.assertEqual("SDL_INVALID", caught.exception.reason)
        self.assertIs(projection.GraphqlRefusal, type(caught.exception))
        # The ledger-cited reader path runs across the seam: grammar half parses, projection half cross-checks.
        self.assertEqual(read_back(pinned_sdl()), extract_rows(projection.parse_sdl(pinned_sdl())))


    # ------------------------------------------------------- wave B token pinning

    def test_extract_rows_refuses_a_member_group_missing_the_projected_field(self):
        # MEMBER_FIELD_AMBIGUOUS, projection:406 -- the zero side of `len(matches) != 1`. The Query field
        # names the tuple and the group is where the second copy lives; a group that carries no field of
        # that name leaves the projection claiming a tuple it cannot read back from both channels.
        sdl = pinned_sdl()
        head, sep, tail = sdl.partition("type property {")
        self.assertTrue(sep, "the pinned document must carry the member group")
        forged = head + sep + tail.replace("Speed: Int", "Other: Int", 1)
        self.assertNotEqual(sdl, forged, "the rename must be visible in the member group")
        self.assertEqual(2, sdl.count("Speed: Int"), "the document carries the field in both channels")
        error = self.refuse("MEMBER_FIELD_AMBIGUOUS", lambda: extract_rows(parse_sdl(forged)))
        self.assertIn("member group 'property' carries 0 fields named 'Speed'", str(error))
        self.assertIn("exactly one is required", str(error))

    def test_a_parsed_group_cannot_hold_two_fields_of_one_name(self):
        # The other side of the same guard: `len(matches) > 1` is unreachable through the reader, because
        # the parser registers every field name in a per-type namespace (``claim_field`` inside
        # ``parse_sdl``). This pins the shadowing rather than pretending the guard fires: if the reader
        # ever accepted a duplicate field, ``extract_rows`` would have to say so and this method goes red.
        self.refuse("NAME_COLLISION",
                    lambda: parse_sdl("type property {\n  Speed: Int\n  Speed: Float\n}\n"))
        self.refuse("NAME_COLLISION",
                    lambda: parse_sdl("type property {\n  Speed: Int\n  speed: Float\n}\n"))

    def test_a_redeclared_builtin_scalar_refuses_by_the_specific_law_not_the_name_law(self):
        # Wave C repair of the shadowing wave B reported: the two BUILTIN_SCALAR_REDECLARED sites
        # (schema:457, schema:492) were unreachable because both branches ran ``check_graphql_name``
        # first, and that general name law refuses any built-in name. The declaration sites now test
        # the redefinition law first. Both orders refused -- this is a diagnostic ordering, not a
        # loosening -- and the pin is bidirectional: the general law keeps every slot where a built-in
        # name is a hijack rather than a redefinition, so a future edit that swaps the ordering back,
        # or moves the specific test into the name-law slots, fails by name here.
        for body, fragment in (("scalar Int\n", "is built in"),
                               ("type String {\n  a: Int\n}\n", "takes a built-in scalar name"),
                               ("scalar Boolean @oaif6(target: \"GraphQL\")\n", "is built in")):
            with self.subTest(body=body.splitlines()[0]):
                error = self.refuse("BUILTIN_SCALAR_REDECLARED", lambda value=body: parse_sdl(value))
                self.assertIn(fragment, str(error))
                self.assertNotIn("NAME_TAKEN_BY_BUILT_IN", str(error))
        self.refuse("NAME_TAKEN_BY_BUILT_IN", lambda: parse_sdl("type Query {\n  String: Int\n}\n"))
        self.refuse("NAME_TAKEN_BY_BUILT_IN",
                    lambda: parse_sdl("directive @String(a: Int) on FIELD_DEFINITION\n\n"
                                      + ONE_ROW_SCHEMA))
        self.refuse("NAME_TAKEN_BY_BUILT_IN", lambda: check_graphql_name("String", "selector"))

    def test_tokens_after_the_last_definition_refuse_before_the_trailing_guard(self):
        # Wave B pinned these shapes to the guards that stop them, when SDL_TRAILING_TOKENS (schema:532)
        # was arithmetically dead. The guard is live again after the wave C repair (next method), but
        # these inputs still refuse before it: a stray '}' fills the definition-keyword slot, and a
        # half-written keyword ends the document where ``take`` requires a token. The pins stay so a
        # repair that let either shape reach the trailing guard goes red.
        for body, token in (("type Query {\n  a: Int\n}\n}\n", "SDL_KEYWORD_EXPECTED"),
                            ("type Query {\n  a: Int\n}\nscalar\n", "SDL_TRUNCATED"),
                            ("type Query {\n  a: Int\n}\ntype\n", "SDL_TRUNCATED")):
            with self.subTest(body=body.splitlines()[-1]):
                self.refuse(token, lambda value=body: parse_sdl(value))

    def test_a_second_document_root_after_a_complete_schema_refuses_as_trailing_tokens(self):
        # The state wave B said the guard needed to be reachable: a bare executable selection set -- a
        # second document root glued after a fully parsed type-system document. The reader covers schema
        # text only (query execution is NOT RUN in every record), so the schema is complete at the
        # boundary and what follows must refuse, not be re-read as a definition or ignored. Before the
        # repair this input refused SDL_KEYWORD_EXPECTED -- the wrong law, and the guard's condition was
        # false for every input.
        error = self.refuse("SDL_TRAILING_TOKENS", lambda: parse_sdl(ONE_ROW_SCHEMA + "\n{ a }\n"))
        self.assertIn("3 tokens follow the last definition", str(error))
        self.refuse("SDL_TRAILING_TOKENS", lambda: parse_sdl(pinned_sdl() + "\n{ Speed }\n"))
        # A '{' before any definition is not trailing: there is no completed document for it to follow,
        # and other leading junk keeps its existing refusal.
        self.refuse("SDL_KEYWORD_EXPECTED", lambda: parse_sdl("{ a }\n"))


if __name__ == "__main__":
    unittest.main()
