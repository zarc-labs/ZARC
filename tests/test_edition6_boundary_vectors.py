# SPDX-License-Identifier: Apache-2.0
"""ZARC-authored Edition 6 boundary vectors: the refusal cases upstream deleted (L1 §6e).

Why this file exists
--------------------
OAIF commit `3916891` ("Keep canonical fixtures within JSON integer domain") removed **seven**
`expect: "SCHEMA"` refusal cases from `edition6/cases.json`, among them `SAFE-OFFSET-HIGH`
(`offset = 9007199254740992`), `SAFE-OFFSET-LOW` (`-9007199254740992`), `SAFE-TIME`
(`timing/0/age_ns`) and `SAFE-SEQUENCE` (`delivery/0/sequence`). They were removed because a
fixture whose value is outside the safe-integer domain cannot itself be read by a strict JSON
integer reader -- which is true of ZARC's ingress too. The relocated coverage went to an
upstream workflow that synthesises the data in-process. The consequence for ZARC is stated in
L1 §6e: **replaying the vendored corpus can only ever exercise the accept edge of the new
bound.** Any claim that the tightened range law is verified needs self-authored vectors.

Where the expectations come from (WP13: never read back from the implementation under test)
-------------------------------------------------------------------------------------------
1. `LIMIT = 9007199254740991 = 2**53 - 1` is written here as an arithmetic fact about IEEE-754
   doubles, not imported from a module constant.
2. The accept/refuse verdicts in `VECTORS` are the contract's, and they are *independently*
   re-derived in `SchemaVerdictTests` from the vendored `bundle.schema.json` /
   `result.schema.json` bytes with the stdlib validator below. If upstream moves a bound, that
   test fails and this table has to be re-thought, not re-recorded.
3. The refusal *codes* are ZARC's own declared vocabulary (the candidate module's
   `UNSAFE_INTEGER` / `NONFINITE`, the timing boundary's `TIMING_*`), so naming them here states
   an interface, not an observation.

Nothing in this file asserts that the implementation is right because it is what the
implementation does: the schema oracle is a second, independent reader over upstream bytes, and
the layer-boundary cases (`test_a_float_seconds_vector_reaches_the_field_law,` §"ingress stops
here") are recorded as *admitted* precisely because a weaker reading of the law would have made
this file look stronger than it is.
"""
import json
import pathlib
import unittest

from engineering.integration.oaif import edition6_candidate as ed
from engineering.integration.oaif import edition6_timing_boundary as boundary

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCHEMA_FILES = ("bundle.schema.json", "result.schema.json")
SCHEMA_DIR = ROOT / "src" / "engineering" / "integration" / "oaif" / "contract" / "edition6"

#: 2**53 - 1: the largest integer a double represents exactly. Written from the arithmetic.
LIMIT = 9007199254740991
OVER = LIMIT + 1                      # 9007199254740992, also 2**53
FAR_OVER = 10 ** 30                   # 31 digits: past even the token-length guard
NS_1_5E19 = 15_000_000_000_000_000_000  # 1.5e19 as an exact integer
NON_FINITE = ("NaN", "Infinity", "-Infinity")

#: `(name, json pointer into bundle.schema.json, value, accept?)` -- the vector table.
#: `None` as a pointer means "there is no node for this; the value only ever exists in-process".
VECTORS = (
    ("SAFE-OFFSET-HIGH", "/$defs/definition/oneOf/9/properties/offset", OVER, False),
    ("SAFE-OFFSET-LOW", "/$defs/definition/oneOf/9/properties/offset", -OVER, False),
    ("SAFE-OFFSET-EDGE-HI", "/$defs/definition/oneOf/9/properties/offset", LIMIT, True),
    ("SAFE-OFFSET-EDGE-LO", "/$defs/definition/oneOf/9/properties/offset", -LIMIT, True),
    ("SAFE-OFFSET-MAGNITUDE", "/$defs/definition/oneOf/9/properties/offset", FAR_OVER, False),
    ("SAFE-UNCERTAINTY-HIGH", "/$defs/timing/properties/uncertainty_ns", OVER, False),
    ("SAFE-UNCERTAINTY-1_5E19", "/$defs/timing/properties/uncertainty_ns", NS_1_5E19, False),
    ("SAFE-UNCERTAINTY-EDGE", "/$defs/timing/properties/uncertainty_ns", LIMIT, True),
    ("SAFE-UNCERTAINTY-ZERO", "/$defs/timing/properties/uncertainty_ns", 0, True),
    ("SAFE-UNCERTAINTY-NEG", "/$defs/timing/properties/uncertainty_ns", -1, False),
    ("SAFE-AGE-HIGH", "/$defs/timing/properties/age_ns", OVER, False),
    ("SAFE-DEADLINE-ZERO", "/$defs/timing/properties/deadline_ns", 0, False),
    ("SAFE-DEADLINE-EDGE", "/$defs/timing/properties/deadline_ns", LIMIT, True),
    ("SAFE-SEQUENCE-HIGH", "/$defs/delivery/properties/sequence", OVER, False),
    ("SAFE-NONFINITE-VALUE", "/$defs/timing/properties/uncertainty_ns", float("inf"), False),
)

#: The families the mandate names by value; `VectorProvenanceTests` fails if one disappears.
MANDATED_FAMILIES = ("SAFE-OFFSET-HIGH", "SAFE-OFFSET-LOW", "SAFE-UNCERTAINTY-1_5E19",
                     "SAFE-NONFINITE-VALUE")


def schema(name):
    return json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))


def resolve(document, pointer):
    node = document
    for segment in pointer.strip("/").split("/"):
        node = node[int(segment)] if segment.isdigit() else node[segment]
    return node


def check_bounded(node, value):
    """The bounded-integer subset of the contract, read straight from the schema node.

    Deliberately tiny and deliberately not shared with any ZARC module: three rules (`type`,
    `minimum`, `maximum`) evaluated against the node's own `minimum`/`maximum`. `bool` is not an
    integer here for the same reason ZARC treats it as one: `True` is not a duration.
    """
    if node.get("type") == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            return False
    if isinstance(value, float):
        return False                      # an Edition 6 bounded field is an integer, not a double
    if "minimum" in node and value < node["minimum"]:
        return False
    if "maximum" in node and value > node["maximum"]:
        return False
    return True


def bounded_nodes(document, pointer=""):
    """Every `(path, node)` with `type: integer` and a safe-integer `maximum` (the §6e oracle)."""
    if isinstance(document, dict):
        if document.get("type") == "integer" and document.get("maximum") == LIMIT:
            yield pointer, document
        for key, value in document.items():
            yield from bounded_nodes(value, f"{pointer}/{key}")
    elif isinstance(document, list):
        for index, value in enumerate(document):
            yield from bounded_nodes(value, f"{pointer}/{index}")


class Bundle:
    """The admitted-bundle shape the boundary reads: `document()` plus a digest."""

    def __init__(self, document, digest="sha256:" + "cd" * 32):
        self._document = document
        self.bundle_digest = digest

    def document(self):
        return self._document


class SchemaVerdictTests(unittest.TestCase):
    """The table's verdicts belong to the pinned contract, proved against upstream's bytes."""

    def test_every_vector_matches_what_the_vendored_schema_itself_says(self):
        bundle_schema = schema("bundle.schema.json")
        for name, pointer, value, accept in VECTORS:
            with self.subTest(vector=name):
                node = resolve(bundle_schema, pointer)
                self.assertEqual(accept, check_bounded(node, value),
                                 f"{name}: the vendored node {json.dumps(node)} and this test's "
                                 f"expectation disagree; the contract moved, not the code")

    def test_the_offset_node_is_signed_and_the_timing_nodes_are_not(self):
        offset = resolve(schema("bundle.schema.json"),
                         "/$defs/definition/oneOf/9/properties/offset")
        self.assertEqual((-LIMIT, LIMIT), (offset["minimum"], offset["maximum"]))
        for field in boundary.TIMING_NS_FIELDS + (boundary.STAGES_NS_FIELD,):
            node = schema("bundle.schema.json")["$defs"]["timing"]["properties"][field]
            if field == boundary.STAGES_NS_FIELD:
                node = node["items"]
            with self.subTest(field=field):
                self.assertGreaterEqual(node["minimum"], 0)

    def test_the_signed_bounded_fields_are_exactly_the_measured_trio(self):
        nodes = list(bounded_nodes(schema("bundle.schema.json")))
        signed = sorted(path for path, node in nodes if node.get("minimum") == -LIMIT)
        self.assertEqual(["/$defs/definition/oneOf/9/properties/offset",
                          "/properties/power/items/properties/ceilingMc",
                          "/properties/power/items/properties/temperatureMc"], sorted(
                             "/" + path.strip("/") for path in signed),
                         "a fourth signed bounded field appeared, or one of the three moved; the "
                         "boundary vectors above are written against this set")

    def test_the_ported_traversal_counts_54_bounded_nodes(self):
        """L1 §6e: upstream's floor was `>= 20`; over Edition 6 the exact count is 54."""
        counts = {name: len(list(bounded_nodes(schema(name)))) for name in SCHEMA_FILES}
        self.assertEqual({"bundle.schema.json": 53, "result.schema.json": 1}, counts)
        self.assertEqual(54, sum(counts.values()))


class IngressVectorTests(unittest.TestCase):
    """Strict JSON ingress is ZARC's first choke point, and it is where the offset vectors die."""

    def refused(self, raw):
        try:
            ed._read_json(raw)
        except ed.CandidateRefusal as exc:
            return exc.code
        self.fail(f"ingress admitted {raw.decode()}")

    def test_an_out_of_domain_offset_token_is_refused_as_unsafe(self):
        for value in (OVER, -OVER, FAR_OVER, NS_1_5E19):
            raw = ('{"contract": {"types": [{"kind": "fixed", "offset": %d}]}}' % value).encode()
            with self.subTest(value=value):
                self.assertEqual("UNSAFE_INTEGER", self.refused(raw))

    def test_the_matching_edge_offset_token_is_admitted(self):
        for value in (LIMIT, -LIMIT, 0):
            raw = ('{"contract": {"types": [{"kind": "fixed", "offset": %d}]}}' % value).encode()
            with self.subTest(value=value):
                self.assertEqual(value, ed._read_json(raw)["contract"]["types"][0]["offset"])

    def test_non_finite_tokens_are_refused_and_never_become_a_value(self):
        for token in NON_FINITE:
            with self.subTest(token=token):
                self.assertEqual("NONFINITE", self.refused(b'{"a": ' + token.encode() + b"}"))
                self.assertEqual("NONFINITE",
                                 self.refused('{"timing": [{"uncertainty_ns": %s}]}'
                                              .encode().replace(b"%s", token.encode())))

    def test_a_float_seconds_vector_is_admitted_by_ingress_and_reaches_the_field_law(self):
        """Honest layer statement: `1.5e19` written in exponential form parses as a double.

        Ingress bounds *integer* tokens. A value that arrives as a float has to be caught by the
        field law, which is why the boundary module is part of this lane's deliverable and not
        only the JSON reader.
        """
        parsed = ed._read_json(b'{"timing": [{"uncertainty_ns": 1.5e19}]}')
        self.assertIsInstance(parsed["timing"][0]["uncertainty_ns"], float)
        self.assertEqual(1.5e19, parsed["timing"][0]["uncertainty_ns"])


class BoundaryVectorTests(unittest.TestCase):
    """The field law: every vector, at the layer that can actually see it."""

    def test_uncertainty_vectors_refuse_the_way_the_contract_demands(self):
        cases = ((NS_1_5E19, "TIMING_ABOVE_MAXIMUM"), (OVER, "TIMING_ABOVE_MAXIMUM"),
                 (1.5e19, "TIMING_NOT_INTEGER"), (float("inf"), "TIMING_NOT_INTEGER"),
                 (float("nan"), "TIMING_NOT_INTEGER"), (-1, "TIMING_BELOW_MINIMUM"))
        for value, code in cases:
            with self.subTest(value=value):
                with self.assertRaises(boundary.TimingBoundaryRefusal) as caught:
                    boundary.assert_ns("uncertainty_ns", value)
                self.assertEqual(code, caught.exception.code)

    def test_the_1_5e19_refusal_says_what_the_number_actually_is(self):
        """An over-range duration by that much is an epoch instant, and the message must say so."""
        with self.assertRaises(boundary.TimingBoundaryRefusal) as caught:
            boundary.assert_ns("uncertainty_ns", NS_1_5E19)
        detail = caught.exception.detail
        self.assertIn("epoch", detail)
        self.assertIn(str(LIMIT), detail)
        self.assertLess(100, NS_1_5E19 / LIMIT)

    def test_signed_and_unsigned_vectors_cross_a_whole_row(self):
        row = {"uncertainty_ns": NS_1_5E19, "deadline_ns": 1, "stages_ns": [1, OVER]}
        with self.assertRaises(boundary.TimingBoundaryRefusal) as caught:
            boundary.assert_row(row, where="vector/timing/0")
        self.assertEqual("TIMING_ABOVE_MAXIMUM", caught.exception.code)
        self.assertIn("vector/timing/0", caught.exception.detail)

    def test_a_declared_section_refuses_the_bundle_read_not_just_the_row(self):
        bundle = Bundle({"timing": [{"uncertainty_ns": OVER}], "delivery": [{"sequence": OVER}]})
        with self.assertRaises(boundary.TimingBoundaryRefusal):
            boundary.declared(bundle)

    def test_projection_refuses_before_it_returns_anything(self):
        bundle = Bundle({"timing": [], "delivery": []})
        for value in (OVER, 1.5e19, float("inf")):
            with self.subTest(value=value):
                with self.assertRaises(boundary.TimingBoundaryRefusal):
                    boundary.project_row(bundle, {"uncertainty_ns": value})
        with self.assertRaises(boundary.TimingBoundaryRefusal) as caught:
            boundary.project_row(object(), {"uncertainty_ns": 1})
        self.assertEqual("BUNDLE_NOT_ADMITTED", caught.exception.code)

    def test_the_accept_edges_are_still_accepted_at_this_layer_too(self):
        for value in (1, LIMIT):
            with self.subTest(value=value):
                self.assertEqual(value, boundary.assert_ns("uncertainty_ns", value))
                self.assertEqual(value, boundary.assert_ns("deadline_ns", value))
                self.assertEqual(value, boundary.assert_ns("age_ns", value))
        self.assertEqual(0, boundary.assert_ns("uncertainty_ns", 0))
        self.assertEqual(0, boundary.assert_ns("age_ns", 0))
        self.assertEqual(-LIMIT, boundary.assert_ns("offset", -LIMIT,
                                                    bounds={"offset": (-LIMIT, LIMIT)}))

    def test_the_epoch_instant_guard_refuses_an_instant_as_a_duration(self):
        epoch_ns = 1_798_000_000_000_000_000          # ~2026-12-28, hand-written
        with self.assertRaises(boundary.TimingBoundaryRefusal) as caught:
            boundary.epoch_instant(epoch_ns)
        self.assertEqual("EPOCH_INSTANT_NOT_A_DURATION", caught.exception.code)
        self.assertEqual(1, boundary.epoch_instant(1))


class LayerAgreementTests(unittest.TestCase):
    """Where both layers can see a value, ZARC must not be looser than the contract.

    Only the fields this lane's boundary module governs are compared here. `offset` is a
    *declaration* value, not a timing quantity, and it is guarded where every Edition 6 document
    is read: `IngressVectorTests` proves strict JSON ingress refuses it. Asserting a second
    range check downstream of that would be theatre, and the boundary module says so in its
    exemption list.
    """

    FIELDS = frozenset(boundary.TIMING_NS_FIELDS) | {boundary.STAGES_NS_FIELD} \
        | frozenset(boundary.DELIVERY_INT_FIELDS)

    def vectors(self):
        for name, pointer, value, accept in VECTORS:
            if pointer.rsplit("/", 1)[-1] in self.FIELDS:
                yield name, pointer, value, accept

    def test_zarc_agrees_with_the_schema_on_every_governed_vector(self):
        bundle_schema = schema("bundle.schema.json")
        seen = 0
        for name, pointer, value, accept in self.vectors():
            field = pointer.rsplit("/", 1)[-1]
            schema_verdict = check_bounded(resolve(bundle_schema, pointer), value)
            with self.subTest(vector=name):
                self.assertEqual(accept, schema_verdict,
                                 "the table and the vendored schema disagree; the schema is the "
                                 "authority, so the table is what needs re-deriving")
                try:
                    boundary.assert_ns(field, value)
                except boundary.TimingBoundaryRefusal as exc:
                    self.assertFalse(schema_verdict,
                                     f"{name}: ZARC refused ({exc.code}) a value the contract "
                                     f"accepts -- a refusal this lane may not invent")
                else:
                    self.assertTrue(schema_verdict,
                                    f"{name}: ZARC accepted a value the contract refuses")
                seen += 1
        self.assertGreaterEqual(seen, 8, "the comparison silently stopped covering the table")

    def test_the_derived_bounds_are_the_schema_maxima_for_every_governed_field(self):
        bounds = boundary.contract_bounds()
        bundle_schema = schema("bundle.schema.json")
        seen = set()
        for _, pointer, _, _ in self.vectors():
            field = pointer.rsplit("/", 1)[-1]
            if field in seen:
                continue
            seen.add(field)
            node = resolve(bundle_schema, pointer)
            with self.subTest(field=field):
                self.assertEqual((node["minimum"], node["maximum"]), bounds[field])
        self.assertEqual({"uncertainty_ns", "age_ns", "deadline_ns", "sequence"}, seen)


class VectorProvenanceTests(unittest.TestCase):
    def test_the_mandated_vector_families_are_still_present(self):
        names = {name for name, _, _, _ in VECTORS}
        self.assertEqual(set(), set(MANDATED_FAMILIES) - names,
                         "a mandated boundary family was dropped from the table; delete a case "
                         "only with the reason recorded in the lane report")

    def test_the_table_covers_both_sides_of_the_bound(self):
        self.assertTrue(any(accept for _, _, _, accept in VECTORS),
                        "an all-refusal table cannot show the matcher is not blind")
        self.assertTrue(any(not accept for _, _, _, accept in VECTORS))

    def test_both_edition6_schemas_are_read(self):
        for name in SCHEMA_FILES:
            with self.subTest(schema=name):
                self.assertTrue((SCHEMA_DIR / name).read_text(encoding="utf-8").strip())


if __name__ == "__main__":
    unittest.main()
