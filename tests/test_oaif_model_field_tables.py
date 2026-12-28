# SPDX-License-Identifier: Apache-2.0
"""Differential re-derivation of `engineering.integration.oaif.model`'s hand-transcribed tables.

`src/engineering/integration/oaif/model.py` states this build's OAIF field structure as 32
module-level uppercase constants. Before this file existed, `model.py`'s docstring claimed a test
re-derived "every field table below from the pinned schema bytes and fails on drift in either
direction", and no such test existed — nothing in `tests/` imported `engineering.integration.oaif.model`
at all. So the one module that documented itself as differentially guarded was the one with no
guard: a renamed or dropped schema field would have left ZARC reading a stale table in silence.

Measured disposition of the 32 constants, enforced by the register test below:

* 28 are re-derived from the pinned 6.0.0 bytes and compared member-by-member to the module
  value with a two-directional report (`_compare`), so a table holding a member the schema no
  longer admits and a member the schema admits that the table dropped are both red. Declaration
  order is a third reported facet, because these tables are tuples whose position mirrors the
  schema's own key order.
* 3 (`DEC_RX`, `RAT_RX`, `INT_WIDTH_RX`) are patterns, not tables: no schema field list states
  them. They are pinned by lexical differentials against the pinned endpoint lexicon and the
  pinned primitive table, in `PatternConstantTests`.
* 1 (`JSON`) is a typing alias and is declared as a non-table, so it cannot quietly acquire
  members later.

`ModuleConstantRegisterTests` stops the register itself from rotting: it re-enumerates the
module constants from the source and refuses any name that is neither derived, pinned, nor
declared. A new hand-written table in `model.py` fails there until it is adjudicated, instead of
joining the silent majority. `MutationControlTests` is the known-answer half of the same claim:
each leg is shown red on a mutated copy of the schema bytes, and an empty derivation, an empty
table or a shape mismatch are refused rather than read as agreement — an instrument that cannot
fail is not evidence.

Nothing here reaches outside the repository. The schema bytes come from the vendored executed
corpus at `src/engineering/integration/oaif/contract/` and the prose from the documentation mirror
at `docs/upstream/oaif-6.0.0/`, both read through `engineering.integration.oaif.authority` so
every read is SHA-256 verified against the single authority record `authority.json` before it is
parsed: a hand-edited copy raises `DigestMismatch` instead of deriving from the tampered bytes.
The 6.0.0 authority has one root per material class and no fallback, sibling or caller-supplied
root, so the guard runs in any checkout with no operator-supplied tree (ZARC defect #1662: an
import-time sibling read aborted collection for ~4,840 tests). Reading committed bytes is also not
an approval of them; `SchemaSourceTests.test_the_authority_still_withholds_every_authorization`
re-measures that the record is `CANDIDATE_INTEGRATION` with `normative_admission NOT_APPROVED`,
`consumer_cutover NOT_AUTHORIZED` and `release_authorization NOT_GRANTED`, so a green field-table
guard can never be quoted as a gate having opened.
"""
from pathlib import Path
import copy
import hashlib
import json
import re
import shutil
import sys
import tempfile
import typing
import unittest
from unittest import mock

from engineering.integration.oaif import authority, model

ROOT = Path(__file__).resolve().parents[1]
#: The executed corpus of the single release this build consumes: the only source of schema bytes
#: the guard derives from. The 6.0.0 authority has no caller-supplied root, so this is the root.
CONTRACT = authority.CONTRACT
#: The normative-document mirror the same record pins under `documented_paths`. It is the only
#: home of `specification/core.md`, whose primitive and named-kind tables two derivations walk.
DOCS_MIRROR = authority.DOCS_MIRROR
CORE_SPEC = "specification/core.md"
MODEL_SOURCE = ROOT / "src" / "engineering" / "integration" / "oaif" / "model.py"
DOCUMENT_KINDS = tuple(sorted(authority.SCHEMA_ARTIFACTS))
#: The subset of the pinned schemas `model.PROJECTED` states a (fields, required) pair for.
#: `binding_catalog` is a catalog document rather than one of the projected five, so the projection
#: is derived over this register and the gap itself is asserted in
#: `FieldTableDriftTests.test_the_nested_projection_and_variant_tables_compare_element_by_element`.
PROJECTED_KINDS = ("binding", "composition", "interface", "review_payload", "value")

#: Constants that are not field tables, each with the reason it is exempt.
NON_TABLES = {
    "JSON": "The `JSON = Any` typing alias. It carries no members, so there is nothing to "
            "re-derive; naming it here is what stops a later `JSON = frozenset(...)` from "
            "becoming an unguarded table.",
}

#: `model.py` constants that are patterns rather than field lists: no pinned schema table states
#: them, so each is pinned by a differential instead of by set membership.
PATTERN_CONSTANTS = {
    "DEC_RX": "One half of the schema's single range lexicon. `exact_value` splits decimal from "
              "rational so it can enforce canonical form; pinned by "
              "`PatternConstantTests.test_the_lexicon_patterns_admit_nothing_the_schema_refuses`.",
    "RAT_RX": "The rational half of the same lexicon, pinned by the same differential and by "
              "the pinned pattern literal `RANGE_PATTERN_PIN`.",
    "INT_WIDTH_RX": "The integer-width selector. Pinned by its domain: it has to pick out "
                    "exactly the bit-widthed primitives that the `specification/core.md` "
                    "primitive table enumerates, and reconstruct each name from its own groups.",
}

#: The pinned range-endpoint lexicon, quoted so a change to the schema pattern is a visible edit
#: to this register rather than a silently different comparison. In 6.0.0 the range item is a
#: `$ref` to `$defs/exactEndpoint`, whose pattern refuses signed zero, a redundant trailing
#: fractional zero and a denominator of one lexically rather than by semantics.
RANGE_PATTERN_PIN = (r"^(?:0|-?[1-9][0-9]*|-?(?:0|[1-9][0-9]*)\.[0-9]*[1-9]"
                     r"|-?[1-9][0-9]*/(?:[2-9]|[1-9][0-9]+))(?![\s\S])")
#: Where the range item's lexicon lives: the `range` array points at this `$defs` entry.
RANGE_ENDPOINT_SLOT = ("$defs", "exactEndpoint")

#: Corpus for the lexicon differentials: straddles both branches of the schema pattern, both of
#: ZARC's canonical-form refusals, and several forms neither admits.
LEXICON = (
    "0", "1", "-1", "10", "1.5", "0.25", "-0.5", "1/3", "-2/5", "3/2", "-7/9",
    "12345678901234567890", "-0", "-0.0", "0.0", "0.10", "1.50", "100.000", "1/1", "2/4",
    "1.", ".5", "+1", "1e3", "01", "--1", "", "1/0", "0/1", "abc", "1.2.3", " 1",
)


class Unlocable(Exception):
    """A pinned artifact no longer has the structure a derivation walks into."""


def _at(node, *pointer, where: str):
    """Follow a schema pointer, naming the whole path when a step is absent.

    A dropped `$defs` entry has to read as a legible drift failure, not as a bare `KeyError`
    in the middle of a comparison report.
    """
    here = node
    for step in range(len(pointer)):
        token = pointer[step]
        if isinstance(token, int) and isinstance(here, list) and -len(here) <= token < len(here):
            here = here[token]
        elif isinstance(here, dict) and token in here:
            here = here[token]
        else:
            raise Unlocable(f"{where}: no {'/'.join(str(p) for p in pointer[:step + 1])}")
    return here


def _seq(value):
    """Ordered member sequence of a table, whatever container it was transcribed in."""
    if isinstance(value, dict):
        return tuple(value)
    if isinstance(value, (frozenset, set)):
        return tuple(sorted(value))
    if isinstance(value, (tuple, list)):
        return tuple(value)
    return (value,)


def _admitted(node, where: str) -> tuple[str, ...]:
    """The literal vocabulary a grammar slot admits, as an `enum` or as a single `const`.

    6.0.0 narrows `member.oneOf[property].access` from an enum to `const: "read"`, so a walker that
    only read `enum` would call a still-declared literal unlocable. A slot stating neither is
    refused rather than read as an empty vocabulary, which is the vacuous pass this must not become.
    """
    if isinstance(node, dict) and "enum" in node:
        return tuple(node["enum"])
    if isinstance(node, dict) and "const" in node:
        return (node["const"],)
    raise Unlocable(f"{where}: slot states neither an enum nor a const")


def _ref_target(schema, node, where: str):
    """Follow one local JSON pointer `$ref` inside the same document."""
    ref = _at(node, "$ref", where=where)
    if not isinstance(ref, str) or not ref.startswith("#/"):
        raise Unlocable(f"{where}: $ref {ref!r} is not a local pointer into this schema")
    return _at(schema, *[token for token in ref[2:].split("/") if token], where=where)


def pinned_prose(relative: str, auth: "authority.Authority") -> str:
    """One documented path from the normative mirror, refused unless it matches the record.

    The executed corpus is hash-verified inside `authority`; the prose half of the record lives
    under `authority.DOCS_MIRROR` and is read by callers directly, so this file re-measures the
    same two facts (byte length, SHA-256) against its own `files` row before parsing. A hand-edited
    mirror raises `DigestMismatch` here instead of deriving `TENSOR_ELEMENTS` from tampered prose.
    """
    row = auth.row(relative)
    target = DOCS_MIRROR / relative
    if not target.is_file():
        raise authority.DigestMismatch(f"{relative}: pinned but not present at {target}")
    data = target.read_bytes()
    if len(data) != row.size:
        raise authority.DigestMismatch(f"{relative}: {len(data)} bytes on disk, record says "
                                       f"{row.size}")
    actual = hashlib.sha256(data).hexdigest()
    if actual != row.sha256:
        raise authority.DigestMismatch(f"{relative}: sha256 {actual[:16]}... is not the pinned "
                                       f"{row.sha256[:16]}...")
    return data.decode("utf-8")


#: Tables whose top-level key order is ZARC's own choice rather than a schema declaration, so
#: membership and values are compared and position is not. `PROJECTED` is a lookup keyed by
#: document kind; the pinned authority's own order is asserted in `SchemaSourceTests`.
NON_POSITIONAL = {"PROJECTED"}


def _compare(name, derived, declared, report, positional=True):
    """Record both-directional drift between a re-derived table and the module's value.

    Returns the report, so the passing assertions and the mutation controls drive the same
    function. Three things are drift: a member in `model` that the derivation no longer finds
    (`model_only`), a member the derivation finds that `model` dropped (`schema_only`), and a
    membership match whose order differs (`order`). An empty derivation or an empty table is
    refused outright: neither may read as agreement, and a nested dict is compared element by
    element so a wrong value under a right key cannot hide.
    """
    if isinstance(derived, dict) != isinstance(declared, dict):
        report[f"{name}:shape"] = (type(derived).__name__, type(declared).__name__)
        return report
    left, right = _seq(derived), _seq(declared)
    if not left:
        report[f"{name}:empty_derivation"] = f"{name} derived no members from the pinned bytes"
        return report
    if not right:
        report[f"{name}:empty_table"] = f"model.{name} holds no members"
        return report
    stale = tuple(member for member in right if member not in left)
    dropped = tuple(member for member in left if member not in right)
    if stale:
        report[f"{name}:model_only"] = stale
    if dropped:
        report[f"{name}:schema_only"] = dropped
    if positional and not stale and not dropped and left != right:
        report[f"{name}:order"] = (left, right)
    if isinstance(derived, dict):
        for key in sorted(set(left) & set(right)):
            _compare(f"{name}[{key}]", derived[key], declared[key], report)
    return report


def _compare_table(name, derived, declared, report):
    """`_compare` with the position rule resolved from the register, so no call site forgets it."""
    return _compare(name, derived, declared, report, positional=name not in NON_POSITIONAL)


def _core_rows(text, header: str) -> list[tuple[str, ...]]:
    """One `specification/core.md` table, located by its exact header row."""
    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == header)
    except StopIteration:
        raise Unlocable(f"core.md: no {header!r} table") from None
    rows = []
    for line in lines[start + 2:]:
        if not line.startswith("|"):
            break
        rows.append(tuple(cell.strip() for cell in line.strip().strip("|").split("|")))
    if not rows:
        raise Unlocable(f"core.md: {header!r} table is empty")
    return rows


#: The primitive-name grammar of the specification table's first column, so the derivation
#: reads the names core.md enumerates instead of accepting whatever cell it finds.
_CORE_PRIMITIVE = re.compile(r"(?:b?float|u?int)(?:8|16|32|64)|bool|unit|decimal|rational")


def core_primitives(text: str) -> tuple[str, ...]:
    """`specification/core.md` section 3 primitive table, first column, expanded on '/'."""
    names = [token for cells in _core_rows(text, "| Primitive | Value space |")
             for token in cells[0].split("/") if _CORE_PRIMITIVE.fullmatch(token)]
    if not names:
        raise Unlocable("core.md: primitive table names no primitives")
    return tuple(names)


def core_named_kinds(text: str) -> dict[str, str]:
    """`specification/core.md` section 3 named-kind table: kind -> definition text."""
    return {cells[0]: cells[1] for cells in _core_rows(text, "| Named kind | Definition and meaning |")}


def core_integer_widths(text: str) -> tuple[str, ...]:
    """The bit-widthed integer primitives, exactly as the specification row cells list them."""
    out = [token for cells in _core_rows(text, "| Primitive | Value space |")
           for token in cells[0].split("/")]
    return tuple(sorted(name for name in out if re.fullmatch(r"u?int[0-9]+", name)))


def _variant_map(schema, defs_name: str, where: str) -> dict[str, tuple[tuple[str, ...], ...]]:
    """kind -> (declared properties, declared required) for a `$defs/<name>.oneOf` block."""
    branches = _at(schema, "$defs", defs_name, "oneOf", where=where)
    out: dict[str, tuple] = {}
    for position, branch in enumerate(branches):
        here = f"{where}.oneOf[{position}]"
        kind = _at(branch, "properties", "kind", "const", where=here)
        if kind in out:
            raise Unlocable(f"{here}: variant kind {kind!r} repeats")
        out[kind] = (tuple(_at(branch, "properties", where=here)),
                     tuple(_at(branch, "required", where=here)))
    if not out:
        raise Unlocable(f"{where}: no variants")
    return out


def derive_tables(docs: dict) -> dict:
    """Every `model.py` table the pinned candidate bytes do state, keyed by attribute name.

    Reads only from `docs`, so a caller can hand it a mutated copy and watch the same derivation
    produce the drift that the passing assertion then refuses.
    """
    iface, binding, composition = docs["interface"], docs["binding"], docs["composition"]
    value, review, core_text = docs["value"], docs["review_payload"], docs["core.md"]
    named_variants = _variant_map(iface, "namedType", "interface.$defs.namedType")
    member_variants = _variant_map(iface, "member", "interface.$defs.member")
    scalar = _at(iface, "$defs", "namedType", "oneOf", 0, where="interface.$defs.namedType")
    base = tuple(_at(scalar, "properties", "base", "enum", where="interface.scalar.base"))
    element_tokens = re.findall(r"element numeric or ([a-z0-9]+) primitive",
                                core_named_kinds(core_text)["tensor"])
    if not element_tokens:
        raise Unlocable("core.md tensor row no longer names its element domain")
    record = _at(iface, "$defs", "namedType", "oneOf", 3, "properties", "fields",
                 "additionalProperties", where="interface.namedType.record.fields")
    required_extension = _at(iface, "properties", "required_extensions", "additionalProperties",
                            where="interface.required_extensions")
    return {
        # PRIMITIVES is a union of two pinned artifacts: the schema admits `base` names, while
        # core.md also names `bool` and `unit` as primitives a reference may use. The gap is
        # asserted as a measurement in `FieldTableDriftTests` rather than folded into a constant.
        "PRIMITIVES": frozenset(core_primitives(core_text)) | frozenset(base),
        "NUMERIC": frozenset(base),
        "TENSOR_ELEMENTS": frozenset(base) | frozenset(element_tokens),
        "FACET_NAMES": tuple(_at(iface, "$defs", "facets", "properties", where="interface.facets")),
        "NAMED_TYPE_KINDS": tuple(named_variants),
        "NAMED_TYPE_VARIANTS": named_variants,
        "MEMBER_KINDS": tuple(member_variants),
        "MEMBER_VARIANTS": member_variants,
        "INTERFACE_FIELDS": tuple(iface["properties"]),
        "INTERFACE_REQUIRED": tuple(_at(iface, "required", where="interface")),
        "BINDING_FIELDS": tuple(binding["properties"]),
        "BINDING_REQUIRED": tuple(_at(binding, "required", where="binding")),
        "BINDING_MEMBER_FIELDS": tuple(_at(binding, "properties", "members", "additionalProperties",
                                           "properties", where="binding.members")),
        "COMPOSITION_FIELDS": tuple(composition["properties"]),
        "COMPOSITION_REQUIRED": tuple(_at(composition, "required", where="composition")),
        "COMPONENT_FIELDS": tuple(_at(composition, "properties", "components",
                                      "additionalProperties", "properties",
                                      where="composition.components")),
        "CONNECTION_FIELDS": tuple(_at(composition, "properties", "connections", "items",
                                       "properties", where="composition.connections")),
        "CONTRACT_PIN_FIELDS": tuple(_at(binding, "properties", "contract", "properties",
                                         where="binding.contract")),
        "ARTIFACT_REF_FIELDS": tuple(_at(iface, "$defs", "artifactRef", "properties",
                                         where="interface.artifactRef")),
        "REQUIRED_EXTENSION_FIELDS": tuple(_at(required_extension, "properties",
                                               where="interface.required_extensions")),
        "RECORD_FIELD_FIELDS": tuple(_at(record, "properties", where="interface.record.fields")),
        "RECORD_FIELD_REQUIRED": tuple(_at(record, "required", where="interface.record.fields")),
        "PROFILE_NAMES": tuple(_at(iface, "properties", "profiles", "items", "enum",
                                   where="interface.profiles")),
        "VALUE_FIELDS": tuple(value["properties"]),
        "VALUE_REQUIRED": tuple(_at(value, "required", where="value")),
        "REVIEW_FIELDS": tuple(review["properties"]),
        "REVIEW_REQUIRED": tuple(_at(review, "required", where="review_payload")),
        "PROJECTED": {name: (tuple(docs[name]["properties"]),
                             tuple(_at(docs[name], "required", where=name)))
                      for name in PROJECTED_KINDS},
    }


def _documented_facet_properties(facets: dict) -> dict[str, tuple[str, ...]]:
    """Declared property names per facet, resolving a `oneOf` arm to the union of its branches.

    Only `state` is declared as alternatives; a field the semantics read is reachable if any arm
    declares it, so the union is the correct comparison and a rename in either arm still shows.
    """
    out: dict[str, tuple[str, ...]] = {}
    for name, node in facets.items():
        if "properties" in node:
            out[name] = tuple(node["properties"])
            continue
        branches = _at(node, "oneOf", where=f"facets.{name}")
        merged: list[str] = []
        for position, branch in enumerate(branches):
            for field in _at(branch, "properties", where=f"facets.{name}.oneOf[{position}]"):
                if field not in merged:
                    merged.append(field)
        if not merged:
            raise Unlocable(f"facets.{name}: no branch declares a property")
        out[name] = tuple(merged)
    return out


#: Facet fields `model.interface_findings` reads by name. A schema-side rename turns the
#: matching finding into dead code no example can redden, so the liveness of each read is
#: checked against the grammar rather than against a fixture.
MODEL_READ_FIELDS = {
    "resource": ("allocation",),
    "timing": ("class", "clock", "jitter_ns", "period_ns"),
    "delivery": ("history", "queue_depth"),
    "state": ("mode", "states", "initial", "system_events", "transitions"),
    "trust": ("integrity", "revocation"),
    "distribution": ("discovery", "connectivity", "partition"),
    "adaptation": ("mode", "allowed_changes"),
    "agent": ("exposed_members", "approval"),
    "compute": ("transfer", "synchronization", "lifetime"),
    "robotics": ("reference_frame", "frames"),
    "simulation": ("time_mode",),
}

#: Literals the semantic layer compares against, each bound to the grammar slot that admits it.
#: `None` in the document column means "a facet slot", addressed `facet.sub.field`. Each pointer
#: addresses the *slot node*; `_admitted` reads its vocabulary whether the schema states an `enum`
#: or narrows it to a single `const`.
MODEL_VOCABULARY = {
    "interface.profiles": (("streaming", "stateful", "stateless", "embedded", "secure",
                            "realtime", "safety"), "interface",
                           ("properties", "profiles", "items")),
    "member.access": (("read",), "interface",
                      ("$defs", "member", "oneOf", 0, "properties", "access")),
    "member.effect": (("read_only", "physical"), "interface",
                      ("$defs", "member", "oneOf", 0, "properties", "effect")),
    "member.availability": (("required", "optional"), "interface",
                            ("$defs", "member", "oneOf", 0, "properties", "availability")),
    "binding.classification": (("exact", "conditional", "lossy", "unsupported"), "binding",
                               ("properties", "members", "additionalProperties", "properties",
                                "classification")),
    "timing.class": (("hard", "best_effort"), None, ("timing", "class")),
    "timing.clock.kind": (("simulation",), None, ("timing", "clock", "kind")),
    "resource.allocation": (("dynamic",), None, ("resource", "allocation")),
    "trust.revocation": (("required",), None, ("trust", "revocation")),
    "delivery.reliability": (("reliable", "best_effort"), None, ("delivery", "reliability")),
    "distribution.discovery": (("dynamic",), None, ("distribution", "discovery")),
    "distribution.connectivity": (("intermittent", "offline"), None,
                                  ("distribution", "connectivity")),
    "distribution.partition": (("local_fallback",), None, ("distribution", "partition")),
    "adaptation.mode": (("static", "approved_only"), None, ("adaptation", "mode")),
    "agent.approval": (("read_only",), None, ("agent", "approval")),
    "compute.transfer": (("copied", "borrowed", "shared"), None, ("compute", "transfer")),
    "compute.lifetime": (("copied",), None, ("compute", "lifetime")),
    "simulation.time_mode": (("virtual",), None, ("simulation", "time_mode")),
}


class PinnedSource(unittest.TestCase):
    """Shared, hash-verified load of the pinned bytes. Never a sibling tree, never at import."""

    @classmethod
    def setUpClass(cls):
        cls.auth = authority.authority()
        cls.root = str(CONTRACT)
        docs = {name: authority.document(path)
                for name, path in sorted(authority.SCHEMA_ARTIFACTS.items())}
        docs["profiles.json"] = authority.profiles()
        docs["core.md"] = pinned_prose(CORE_SPEC, cls.auth)
        cls.docs = docs
        cls.derived = derive_tables(docs)


class SchemaSourceTests(PinnedSource):
    def test_the_pinned_copy_of_each_schema_artifact_is_reachable_and_hash_verified(self):
        self.assertEqual(sorted(DOCUMENT_KINDS),
                         ["binding", "binding_catalog", "composition", "interface",
                          "review_payload", "value"])
        for name, path in sorted(authority.SCHEMA_ARTIFACTS.items()):
            with self.subTest(schema=name):
                resolved = authority.resolve(path)
                self.assertEqual(resolved.source, "vendored",
                                 f"{path} resolved from {resolved.source!r}, not the corpus")
                self.assertEqual(resolved.path, CONTRACT / path)
                self.assertEqual(resolved.sha256, self.auth.row(path).sha256)
                self.assertEqual(resolved.size, self.auth.row(path).size)
                raw = resolved.path.read_bytes()
                self.assertEqual(len(raw), resolved.size, path)
                # Two read routes over the same verified bytes: the package's bounded, duplicate-
                # refusing dialect (which produced `self.docs`) and the stdlib parser. Their
                # agreement is the premise every derivation below rests on.
                self.assertEqual(self.docs[name], json.loads(raw.decode("utf-8")))
                self.assertIsInstance(self.docs[name].get("properties"), dict, path)

    def test_the_executed_corpus_holds_exactly_one_pinned_copy_of_the_schema_directory(self):
        # The pre-consolidation candidate vectors carried a second committed copy of these schemas
        # and this leg compared the two byte for byte; that tree is gone and the 6.0.0 reader fixes
        # one root, so the claim is retargeted to the census that survives it: the `schemas/`
        # directory on disk equals the record's `schemas/` census path for path, each row's byte
        # length matches the file, and the prose mirror carries no competing copy. Adding, dropping,
        # renaming or resizing a vendored schema is red here; per-path SHA-256 is the leg above, and
        # the whole-corpus re-hash is `tests/test_e02_oaif_contract_surface.py`.
        schema_dir = CONTRACT / "schemas"
        pinned = sorted(Path(rel).name for rel in self.auth.paths("schemas/"))
        disk = sorted(path.name for path in schema_dir.iterdir())
        self.assertEqual(disk, pinned)
        self.assertEqual(len([name for name in disk if name.endswith(".schema.json")]), 11, disk)
        self.assertEqual([name for name in disk if name == "profiles.json"], ["profiles.json"], disk)
        self.assertEqual(sorted(p.name for p in (DOCS_MIRROR / "schemas").glob("*.schema.json")), [])
        for name in disk:
            with self.subTest(path=f"schemas/{name}"):
                self.assertEqual(self.auth.row(f"schemas/{name}").size,
                                 (schema_dir / name).stat().st_size, name)

    def test_the_authority_still_withholds_every_authorization(self):
        # Named so a green field-table guard can never be quoted as evidence of admission.
        self.assertEqual(self.auth.status, "CANDIDATE_INTEGRATION")
        self.assertEqual(self.auth.release, authority.RELEASE)
        self.assertEqual({gate: self.auth.gate(gate) for gate in sorted(authority.REQUIRED_AUTHORIZATION)},
                         dict(authority.REQUIRED_AUTHORIZATION))
        self.assertEqual(authority.authorization_findings(self.auth.authorization), [])


class ModuleConstantRegisterTests(PinnedSource):
    def test_every_module_level_table_is_derived_pinned_or_declared_a_non_table(self):
        source = MODEL_SOURCE.read_text(encoding="utf-8")
        names = [match.group(1) for match in re.finditer(r"^([A-Z][A-Z0-9_]{2,})\s*[:=]", source, re.M)]
        self.assertEqual(len(names), len(set(names)), "duplicate module-level constant")
        unadjudicated = sorted(set(names) - set(self.derived) - set(PATTERN_CONSTANTS)
                               - set(NON_TABLES))
        self.assertEqual(unadjudicated, [], f"{unadjudicated} in model.py are unguarded tables")
        # A register that silently shrinks is as bad as one that never covered the table.
        self.assertEqual(len(names), 32, names)
        self.assertEqual(len(self.derived), 28, sorted(self.derived))

    def test_the_pinned_names_are_still_pattern_attributes_and_the_alias_is_still_an_alias(self):
        for name in sorted(PATTERN_CONSTANTS):
            with self.subTest(constant=name):
                self.assertIsInstance(getattr(model, name), re.Pattern, name)
        self.assertIs(model.JSON, typing.Any)


class FieldTableDriftTests(PinnedSource):
    def test_every_derivable_table_matches_the_pinned_schema_bytes(self):
        drift: dict = {}
        for name in sorted(self.derived):
            _compare_table(name, self.derived[name], getattr(model, name), drift)
        self.assertEqual(drift, {}, f"model.py tables drifted from {self.root}: {drift}")

    def test_the_derivation_actually_compared_something(self):
        sizes = {name: len(_seq(value)) for name, value in sorted(self.derived.items())}
        self.assertEqual([name for name, size in sizes.items() if size == 0], [], sizes)
        self.assertEqual(len(sizes), 28, sorted(sizes))
        self.assertEqual(sum(sizes.values()), 200, sizes)

    def test_the_nested_projection_and_variant_tables_compare_element_by_element(self):
        # These are dicts of tuples; a shallow key comparison would pass while every value was
        # wrong, so the recursion is pinned here by construction rather than assumed.
        drift: dict = {}
        _compare_table("PROJECTED", self.derived["PROJECTED"], model.PROJECTED, drift)
        _compare("NAMED_TYPE_VARIANTS", self.derived["NAMED_TYPE_VARIANTS"],
                 model.NAMED_TYPE_VARIANTS, drift)
        _compare("MEMBER_VARIANTS", self.derived["MEMBER_VARIANTS"], model.MEMBER_VARIANTS, drift)
        self.assertEqual(drift, {})
        # The projection register: five of the six pinned schemas are documents `model.PROJECTED`
        # pairs out, and `binding_catalog` is the one that is not. Stated as a measurement so a
        # sixth projection appearing in either side is an edit to this register, not a silent pass.
        self.assertEqual(tuple(sorted(model.PROJECTED)), PROJECTED_KINDS, sorted(model.PROJECTED))
        self.assertEqual(tuple(sorted(set(DOCUMENT_KINDS) - set(PROJECTED_KINDS))),
                         ("binding_catalog",))
        self.assertEqual(len(self.derived["PROJECTED"]), 5)
        self.assertEqual(len(self.derived["NAMED_TYPE_VARIANTS"]), 12)
        self.assertEqual(len(self.derived["MEMBER_VARIANTS"]), 5)
        # `PROJECTED` keys documents by kind; the constant names are the same except for the
        # review payload, whose table is `REVIEW_FIELDS`. Pinned so a rename shows up here.
        aliases = {"review_payload": "REVIEW"}
        for name in sorted(model.PROJECTED):
            with self.subTest(document=name):
                prefix = aliases.get(name, name.upper())
                fields, required = model.PROJECTED[name]
                self.assertEqual(fields, getattr(model, f"{prefix}_FIELDS"))
                self.assertEqual(required, getattr(model, f"{prefix}_REQUIRED"))

    def test_the_contract_pin_table_is_stated_identically_at_all_three_schema_sites(self):
        # `model.CONTRACT_PIN_FIELDS` is one table for three declarations. If upstream lets one
        # differ, a single ZARC table no longer describes the contract.
        sites = {
            "binding.contract": _at(self.docs["binding"], "properties", "contract",
                                    where="binding.contract"),
            "composition.contractRef": _at(self.docs["composition"], "$defs", "contractRef",
                                           where="composition.contractRef"),
            "review_payload.contract": _at(self.docs["review_payload"], "properties", "contract",
                                           where="review_payload.contract"),
        }
        self.assertEqual(len(sites), 3)
        shapes = {name: (tuple(node["properties"]), tuple(node["required"]),
                         node.get("additionalProperties")) for name, node in sites.items()}
        self.assertEqual(len(set(shapes.values())), 1, shapes)
        self.assertEqual(next(iter(shapes.values())),
                         (model.CONTRACT_PIN_FIELDS, model.CONTRACT_PIN_FIELDS, False))

    def test_the_primitives_the_schema_admits_as_a_scalar_base_are_a_subset_of_the_model_set(self):
        # The measured reason `PRIMITIVES` is wider than the schema's `base` enum: core.md names
        # `bool` and `unit` as primitives a reference may name, while the scalar grammar refuses
        # them as a base. Stated as a measurement so it stays a fact instead of an accident.
        base = _seq(self.derived["NUMERIC"])
        primitives = _seq(model.PRIMITIVES)
        self.assertEqual(sorted(name for name in primitives if name not in base), ["bool", "unit"])
        self.assertEqual(len(base), 14, base)
        self.assertEqual(len(primitives), 16, primitives)
        self.assertEqual(sorted(set(core_primitives(self.docs["core.md"])) - {"bool", "unit"}),
                         sorted(base), "base enum and the primitive table disagree")

    def test_numeric_and_tensor_element_sets_are_related_to_the_primitive_set_as_declared(self):
        drift: dict = {}
        _compare("NUMERIC", model.PRIMITIVES - {"bool", "unit"}, model.NUMERIC, drift)
        _compare("TENSOR_ELEMENTS", model.NUMERIC | {"bool"}, model.TENSOR_ELEMENTS, drift)
        self.assertEqual(drift, {})

    def test_every_profile_obligation_names_a_facet_the_grammar_has_a_slot_for(self):
        # `schemas/profiles.json` and `schemas/interface.schema.json` are separate pinned
        # artifacts. A profile requiring a facet the facets object has no property for is
        # unsatisfiable, and `profile_findings` would report it on every document forever.
        registry = model.profile_registry(self.docs["profiles.json"])
        facet_slots = set(_at(self.docs["interface"], "$defs", "facets", "properties",
                              where="interface.facets"))
        self.assertEqual(len(registry), 19, sorted(registry))
        drift: dict = {}
        _compare("PROFILE_NAMES/registry", set(self.derived["PROFILE_NAMES"]), set(registry), drift)
        unsatisfiable = {name: sorted(set(obligation) - facet_slots)
                         for name, obligation in ((key, registry[key].required_facets)
                                                  for key in sorted(registry))
                         if set(obligation) - facet_slots}
        self.assertEqual((drift, unsatisfiable), ({}, {}))
        self.assertEqual(registry["realtime"].required_facets, ("timing", "resource"))

    def test_the_value_document_oneof_pair_is_the_declared_exclusive_alternative(self):
        # `ValueDocument.from_document` hand-codes "exactly one of type or member" because this
        # validator's oneOf runs over `required`, so the pair it encodes is checked here.
        branches = _at(self.docs["value"], "oneOf", where="value")
        pair = tuple(tuple(_at(branch, "required", where=f"value.oneOf[{position}]"))
                     for position, branch in enumerate(branches))
        self.assertEqual(pair, (("type",), ("member",)), pair)
        optional = tuple(name for name in model.VALUE_FIELDS if name not in model.VALUE_REQUIRED)
        # Measured against `value.schema.json`: `binding` is a declared, optional member of the
        # value document beside `type` and `member`, so all three are the non-required set.
        self.assertEqual(tuple(sorted(optional)), ("binding", "member", "type"), optional)


class PrimitiveSetTests(PinnedSource):
    def test_the_tensor_element_domain_is_still_named_by_the_specification_row(self):
        row = core_named_kinds(self.docs["core.md"])["tensor"]
        self.assertEqual(re.findall(r"element numeric or ([a-z0-9]+) primitive", row), ["bool"], row)

    def test_the_named_kind_vocabulary_agrees_between_the_two_pinned_artifacts(self):
        # `NAMED_TYPE_KINDS` is transcribed once but stated twice: the schema's variant block and
        # the specification's named-kind table. Agreement is measured, not assumed.
        self.assertEqual(set(core_named_kinds(self.docs["core.md"])), set(model.NAMED_TYPE_KINDS),
                         "core.md named kinds and the pinned schema variants disagree")
        self.assertEqual(sorted(core_named_kinds(self.docs["core.md"])),
                         sorted(self.derived["NAMED_TYPE_KINDS"]))

    def test_the_primitive_set_is_load_bearing_in_the_semantics_not_merely_declared(self):
        # A table nothing reads is a false comfort. `interface_findings` refuses a type named after
        # a primitive using PRIMITIVES, so the reservation finding is exercised against the real
        # registry, and a non-reserved name must not produce it.
        registry = model.profile_registry(self.docs["profiles.json"])
        self.assertEqual(sorted(core_primitives(self.docs["core.md"])), sorted(model.PRIMITIVES))
        for name, reserved in (("bool", True), ("unit", True), ("decimal", True), ("quantity", False),
                               ("int8", True), ("float17", False)):
            with self.subTest(type_name=name):
                document = {"format": authority.INTERFACE_FORMAT, "id": "zarc.test.surface",
                            "version": "1.0.0", "description": "reservation probe", "types": {
                                name: {"kind": "scalar", "base": "int8"}},
                            "members": {"level": {"kind": "property", "type": "int8",
                                                  "access": "read"}}}
                findings = model.interface_findings(document, registry)
                flagged = [finding for finding in findings if "primitive name reserved" in finding]
                self.assertEqual(bool(flagged), reserved, findings)


#: Fields the semantics read one level below a facet, which the facet table cannot show.
MODEL_READ_NESTED_FIELDS = {
    ("timing", "clock"): ("kind",),
    ("state", "transitions"): ("from", "trigger", "to"),
}


class FacetVocabularyTests(PinnedSource):
    def test_every_nested_facet_field_the_semantics_read_is_still_declared(self):
        facets = _at(self.docs["interface"], "$defs", "facets", "properties",
                     where="interface.facets")
        report: dict[str, tuple[str, ...]] = {}
        for (facet, child), fields in sorted(MODEL_READ_NESTED_FIELDS.items()):
            with self.subTest(facet=f"{facet}.{child}"):
                if child == "transitions":
                    node = _at(facets, facet, "oneOf", where=f"facets.{facet}")
                    arms = [branch for branch in node if child in branch.get("properties", {})]
                    self.assertEqual(len(arms), 1, f"facets.{facet}: {child} in {len(arms)} arms")
                    slots = tuple(_at(arms[0], "properties", child, "items", "properties",
                                      where=f"facets.{facet}.{child}"))
                else:
                    slots = tuple(_at(facets[facet]["properties"], child, "properties",
                                      where=f"facets.{facet}.{child}"))
                missing = tuple(field for field in fields if field not in slots)
                if missing:
                    report[f"{facet}.{child}"] = missing
        self.assertEqual(report, {}, f"model.py reads nested fields the grammar dropped: {report}")

    def test_the_state_facet_still_offers_exactly_the_two_modes_the_semantics_compare(self):
        # `interface_findings` branches on `mode == "stateful"` and `"stateless"`, and refuses
        # `facets.state.mode: must be <name>` for the profile in play. A third arm would make the
        # check incomplete; a renamed const would make it unfireable.
        branches = _at(self.docs["interface"], "$defs", "facets", "properties", "state", "oneOf",
                       where="facets.state")
        modes = tuple(_at(branch, "properties", "mode", "const", where="facets.state")
                      for branch in branches)
        self.assertEqual(modes, ("stateless", "stateful"),
                         "the state facet's oneOf arms moved or changed name")
        for mode in modes:
            self.assertIn(f'"{mode}"', MODEL_SOURCE.read_text(encoding="utf-8"),
                          f"model.py no longer compares the {mode!r} mode it declares")

    def test_every_facet_field_the_semantics_read_is_still_declared(self):
        facets = _at(self.docs["interface"], "$defs", "facets", "properties",
                     where="interface.facets")
        declared = _documented_facet_properties(facets)
        self.assertEqual(sorted(declared), sorted(model.FACET_NAMES), sorted(facets))
        report: dict[str, tuple[str, ...]] = {}
        reads = 0
        for facet, fields in sorted(MODEL_READ_FIELDS.items()):
            with self.subTest(facet=facet):
                self.assertTrue(fields, f"model.py is declared to read no field of {facet}")
                missing = tuple(field for field in fields if field not in declared[facet])
                if missing:
                    report[facet] = missing
                reads += len(fields)
        self.assertEqual(report, {},
                         f"model.py reads facet fields the grammar no longer declares: {report}; "
                         f"declared now {declared}")
        self.assertEqual((reads, len(MODEL_READ_FIELDS)), (27, 11))

    def test_every_literal_the_semantics_compare_is_admitted_by_the_grammar(self):
        facets = _at(self.docs["interface"], "$defs", "facets", "properties",
                     where="interface.facets")
        report: dict[str, tuple[str, ...]] = {}
        admitted: dict[str, tuple] = {}
        for slot, (compared, document, pointer) in sorted(MODEL_VOCABULARY.items()):
            with self.subTest(vocabulary=slot):
                if document is None:
                    # `facets` is already the property map, so each hop is `<name>/properties`.
                    node = _at(facets, pointer[0], "properties", where=slot)
                    for token in pointer[1:-1]:
                        node = _at(node, token, "properties", where=slot)
                    grammar = _admitted(_at(node, pointer[-1], where=slot), slot)
                else:
                    grammar = _admitted(_at(self.docs[document], *pointer, where=slot), slot)
                grammar = tuple(grammar)
                self.assertTrue(grammar, f"{slot}: empty grammar vocabulary")
                self.assertTrue(compared, f"{slot}: nothing declared for the model's literals")
                admitted[slot] = grammar
                stale = tuple(literal for literal in compared if literal not in grammar)
                if stale:
                    report[slot] = stale
        self.assertEqual(report, {}, f"model.py compares literals the grammar no longer emits: "
                                     f"{report}; admitted now {admitted}")
        self.assertEqual(len(admitted), 18, sorted(admitted))


class PatternConstantTests(PinnedSource):
    def test_the_lexicon_patterns_admit_nothing_the_schema_refuses(self):
        items = _at(self.docs["interface"], "$defs", "namedType", "oneOf", 0, "properties",
                    "range", "items", where="interface.range")
        # 6.0.0 declares the endpoint lexicon once, at `$defs/exactEndpoint`, and points the range
        # item at it by `$ref`; following the ref keeps the pin on the grammar the validator applies
        # rather than on a copy of it.
        schema = self.docs["interface"]
        endpoint = (_ref_target(schema, items, "interface.range.items") if "$ref" in items
                    else items)
        self.assertIs(endpoint, _at(schema, *RANGE_ENDPOINT_SLOT, where="interface.exactEndpoint"),
                      "the range item no longer points at the pinned endpoint lexicon")
        pattern = _at(endpoint, "pattern", where="interface.range.endpoint")
        self.assertEqual(pattern, RANGE_PATTERN_PIN,
                         "the pinned range lexicon changed; re-adjudicate DEC_RX and RAT_RX")
        grammar = re.compile(pattern)
        accepted = []
        for text in LEXICON:
            try:
                model.exact_value(text, "$")
            except model.ModelError:
                continue
            accepted.append(text)
        admitted = tuple(text for text in LEXICON if grammar.match(text))
        widening = tuple(text for text in accepted if text not in admitted)
        self.assertEqual(widening, (), f"exact_value admits {widening}, which the pinned schema "
                                       f"pattern refuses: ZARC would accept a document it cannot "
                                       f"validate")
        self.assertGreaterEqual(len(accepted), 12, accepted)
        # The narrowing is deliberate and it is enumerated, not assumed. The 6.0.0 lexicon already
        # refuses signed zero, a redundant trailing fractional zero and a denominator of one, so the
        # only form the grammar lexes that `exact_value` still refuses is the unreduced rational.
        # If either side changes, this tuple stops matching and the reason has to be re-stated.
        refused = tuple(text for text in admitted if text not in accepted)
        self.assertEqual(refused, ("2/4",), (admitted, accepted))

    def test_the_two_halves_partition_the_lexicon_without_overlap(self):
        pattern = re.compile(RANGE_PATTERN_PIN)
        decimals = tuple(text for text in LEXICON if model.DEC_RX.fullmatch(text))
        rationals = tuple(text for text in LEXICON if model.RAT_RX.fullmatch(text))
        # The two halves are the grammar's admitted spellings, not a superset of them: measured
        # 2026-12-27, `DEC_RX` matches the eight integer/decimal forms and `RAT_RX` the five
        # rational forms in LEXICON that `exactEndpoint` itself admits. The set equality below is
        # the direction that a count cannot state -- a widened pattern inflates this tuple without
        # tripping the leg that checks nothing it admits is refused.
        self.assertEqual((len(decimals), len(rationals)), (8, 5), (decimals, rationals))
        self.assertEqual(sorted(decimals + rationals),
                         sorted(text for text in LEXICON if pattern.match(text)),
                         "the halves are not the grammar's own admitted set")
        self.assertEqual(sorted(set(decimals) & set(rationals)), [],
                         "a form matched by both halves is ambiguous")
        self.assertEqual([text for text in decimals + rationals if not pattern.match(text)], [],
                         (decimals, rationals))

    def test_the_int_width_pattern_selects_exactly_the_specification_enumerated_widths(self):
        expected = core_integer_widths(self.docs["core.md"])
        self.assertEqual(len(expected), 8, expected)
        selected = tuple(sorted(name for name in model.PRIMITIVES
                                if model.INT_WIDTH_RX.fullmatch(name)))
        drift: dict = {}
        _compare("INT_WIDTH_RX.domain", expected, selected, drift)
        self.assertEqual(drift, {}, f"INT_WIDTH_RX disagrees with core.md: {drift}")
        for name in expected:
            with self.subTest(primitive=name):
                match = model.INT_WIDTH_RX.fullmatch(name)
                self.assertEqual(f"{match[1]}int{match[2]}", name)
                self.assertEqual(int(match[2]) in (8, 16, 32, 64), True, name)


class MutationControlTests(PinnedSource):
    """Each leg is shown red by construction, on the same code path the pass runs through."""

    def _drift_after(self, mutate, name: str) -> dict:
        """The exact report an injected edit makes, measured against the same derivation of the
        committed bytes.

        Mutated-vs-committed rather than mutated-vs-`model` keeps the known answer about the
        mutation alone: `model.py` carries its own drift (findings §4), and a leg that reported that
        drift inside its expected answer would be asserting the wrong thing in both worlds. The
        mutated derivation is additionally required to be red against the module table, so a leg
        cannot pass while the drift it demonstrates stays invisible to the guard that consumes it.
        """
        docs = {key: copy.deepcopy(self.docs[key]) for key in (*DOCUMENT_KINDS, "core.md")}
        mutate(docs)
        derived = derive_tables(docs)
        report = _compare_table(name, derived[name], self.derived[name], {})
        self.assertTrue(report,
                        f"mutating {name}'s source produced no drift: {derived[name]!r}")
        self.assertTrue(_compare_table(name, derived[name], getattr(model, name), {}),
                        f"mutating {name}'s source left model.{name} reading as agreement")
        return report

    def test_a_field_the_schema_dropped_is_reported_as_model_only(self):
        report = self._drift_after(lambda docs: docs["interface"]["properties"].pop("members"),
                                   "INTERFACE_FIELDS")
        self.assertEqual(report, {"INTERFACE_FIELDS:model_only": ("members",)})

    def test_a_field_the_schema_added_is_reported_as_schema_only(self):
        report = self._drift_after(
            lambda docs: docs["interface"]["properties"].update(deadline={"type": "string"}),
            "INTERFACE_FIELDS")
        self.assertEqual(report, {"INTERFACE_FIELDS:schema_only": ("deadline",)})

    def test_a_rename_reports_in_both_directions_at_once(self):
        def rename(docs):
            properties = docs["binding"]["properties"]
            properties["technology_v2"] = properties.pop("technology")
        report = self._drift_after(rename, "BINDING_FIELDS")
        self.assertEqual(report, {"BINDING_FIELDS:model_only": ("technology",),
                                  "BINDING_FIELDS:schema_only": ("technology_v2",)})

    def test_a_reorder_is_reported_as_order_even_though_membership_matches(self):
        def reverse(docs):
            items = list(docs["composition"]["properties"].items())
            docs["composition"]["properties"] = dict(reversed(items))
        report = self._drift_after(reverse, "COMPOSITION_FIELDS")
        self.assertEqual(sorted(report), ["COMPOSITION_FIELDS:order"], report)

    def test_a_dropped_required_entry_goes_red_through_the_projection(self):
        def drop(docs):
            docs["review_payload"]["required"].remove("document")
            docs["review_payload"]["properties"].pop("document")
        report = self._drift_after(drop, "PROJECTED")
        self.assertEqual(sorted(report), ["PROJECTED[review_payload]:model_only",
                                         "PROJECTED[review_payload]:schema_only"], report)
        self.assertIn(("format", "contract", "document"),
                      report["PROJECTED[review_payload]:model_only"])

    def test_a_variant_losing_a_declared_field_goes_red(self):
        def shrink(docs):
            docs["interface"]["$defs"]["namedType"]["oneOf"][0]["properties"].pop("unit")
        report = self._drift_after(shrink, "NAMED_TYPE_VARIANTS")
        # Both directions fire: the declared list the table still carries, and the shorter list
        # the grammar now states, are each unknown to the other side.
        self.assertEqual(sorted(report), ["NAMED_TYPE_VARIANTS[scalar]:model_only",
                                         "NAMED_TYPE_VARIANTS[scalar]:schema_only"], report)
        self.assertIn(("kind", "base", "unit", "range"),
                      report["NAMED_TYPE_VARIANTS[scalar]:model_only"])

    def test_a_reworded_specification_row_stops_the_derivation_instead_of_agreeing(self):
        def reword(docs):
            docs["core.md"] = docs["core.md"].replace("element numeric or bool primitive",
                                                      "element numeric primitive")
        with self.assertRaises(Unlocable) as caught:
            self._drift_after(reword, "TENSOR_ELEMENTS")
        self.assertIn("tensor row", str(caught.exception))

    def test_an_empty_derivation_and_an_empty_table_are_both_refused(self):
        for derived, declared, key in (((), model.INTERFACE_FIELDS, "empty_derivation"),
                                       (model.INTERFACE_FIELDS, (), "empty_table"),
                                       ((), (), "empty_derivation")):
            with self.subTest(key=key):
                self.assertIn(f"ANY_TABLE:{key}", _compare("ANY_TABLE", derived, declared, {}))

    def test_a_shape_mismatch_is_refused_rather_than_compared(self):
        for derived, declared in ((("a", "b"), {"a": 1}), ({"a": 1}, ("a", "b"))):
            with self.subTest(derived=type(derived).__name__):
                self.assertIn("ANY_TABLE:shape", _compare("ANY_TABLE", derived, declared, {}))

    def test_a_facet_rename_reds_the_read_liveness_leg(self):
        docs = copy.deepcopy(self.docs["interface"])
        timing = docs["$defs"]["facets"]["properties"]["timing"]["properties"]
        timing["jitter_us"] = timing.pop("jitter_ns")
        declared = _documented_facet_properties(docs["$defs"]["facets"]["properties"])["timing"]
        missing = tuple(field for field in MODEL_READ_FIELDS["timing"] if field not in declared)
        self.assertEqual(missing, ("jitter_ns",), (declared, missing))
        report = {}
        _compare("facets.timing", declared, MODEL_READ_FIELDS["timing"], report)
        self.assertEqual(sorted(report), ["facets.timing:model_only", "facets.timing:schema_only"],
                         report)

    def test_a_dropped_enum_literal_reds_the_vocabulary_leg(self):
        docs = copy.deepcopy(self.docs["interface"])
        effect = docs["$defs"]["member"]["oneOf"][0]["properties"]["effect"]
        effect["enum"] = [value for value in effect["enum"] if value != "physical"]
        admitted = tuple(docs["$defs"]["member"]["oneOf"][0]["properties"]["effect"]["enum"])
        stale = tuple(literal for literal in MODEL_VOCABULARY["member.effect"][0]
                      if literal not in admitted)
        self.assertEqual(stale, ("physical",), admitted)

    def test_the_unmodified_pinned_bytes_rederive_from_a_temp_tree_too(self):
        # Proves the derivation reads the tree rather than a constant baked into this file. The
        # 6.0.0 reader fixes its own root, so the relocation is done by pointing the module's root
        # at a copy: the record still gates the digests, and every artifact has to re-verify there.
        with tempfile.TemporaryDirectory(prefix="zarc-oaif6-model-") as work:
            mirror = Path(work) / "contract"
            shutil.copytree(CONTRACT, mirror, copy_function=shutil.copyfile)
            prose = Path(work) / "docs"
            shutil.copytree(DOCS_MIRROR / "specification", prose / "specification",
                            copy_function=shutil.copyfile)
            with mock.patch.object(authority, "CONTRACT", mirror):
                docs = {name: authority.document(path)
                        for name, path in sorted(authority.SCHEMA_ARTIFACTS.items())}
            with mock.patch.object(sys.modules[__name__], "DOCS_MIRROR", prose):
                docs["core.md"] = pinned_prose(CORE_SPEC, self.auth)
            derived = derive_tables(docs)
            # The relocated read has to yield the same 28 tables as the in-place one, member for
            # member and position for position. That is what "the derivation reads the bytes it was
            # handed, not a constant baked into this file" means, and it holds independently of
            # whether `model.py` agrees with either copy.
            self.assertEqual(len(derived), 28, sorted(derived))
            self.assertEqual(derived, self.derived)

    def test_a_one_byte_edit_to_a_pinned_schema_is_refused_before_any_derivation(self):
        # The fail-closed half: tampered bytes must never reach the comparison at all.
        with tempfile.TemporaryDirectory(prefix="zarc-oaif6-model-") as work:
            mirror = Path(work) / "contract"
            shutil.copytree(CONTRACT, mirror, copy_function=shutil.copyfile)
            target = mirror / "schemas" / "interface.schema.json"
            raw = bytearray(target.read_bytes())
            position = raw.index(b'"profiles"')
            raw[position] = ord("x")
            self.assertEqual(len(raw), len(target.read_bytes()))
            target.write_bytes(bytes(raw))
            with mock.patch.object(authority, "CONTRACT", mirror):
                with self.assertRaises(authority.DigestMismatch) as caught:
                    authority.resolve(authority.SCHEMA_ARTIFACTS["interface"])
                self.assertIn("interface.schema.json", str(caught.exception))
                self.assertIn("sha256", str(caught.exception))
                # The untouched sibling still resolves, so the refusal above is about content and
                # not about the temporary tree being unusable.
                self.assertTrue(authority.resolve(authority.SCHEMA_ARTIFACTS["binding"]))

    def test_a_one_byte_edit_to_a_pinned_prose_file_is_refused_before_any_derivation(self):
        # `TENSOR_ELEMENTS` and the primitive table come out of markdown, so the prose half of the
        # record is held to the same fail-closed rule as the schemas.
        with tempfile.TemporaryDirectory(prefix="zarc-oaif6-model-") as work:
            prose = Path(work) / "docs"
            shutil.copytree(DOCS_MIRROR / "specification", prose / "specification",
                            copy_function=shutil.copyfile)
            target = prose / CORE_SPEC
            raw = bytearray(target.read_bytes())
            position = raw.index(b"| Primitive | Value space |")
            raw[position] = ord("x")
            self.assertEqual(len(raw), len(target.read_bytes()))
            target.write_bytes(bytes(raw))
            with mock.patch.object(sys.modules[__name__], "DOCS_MIRROR", prose):
                with self.assertRaises(authority.DigestMismatch) as caught:
                    pinned_prose(CORE_SPEC, self.auth)
                self.assertIn("specification/core.md", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
