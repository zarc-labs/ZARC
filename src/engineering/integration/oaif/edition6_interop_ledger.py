# SPDX-License-Identifier: Apache-2.0
"""The ZARC-side half of the Edition 6 interoperability capability ledger.

This module does not add any interoperability. It reads the committed ledger and the pinned
Edition 6 corpus and answers one question for a caller: can ZARC project this target at all, and
if not, what authority is missing. Every refusal names the rule it is holding rather than failing
plainly, because a bare failure hides whether the gap is ZARC's or the specification's.

Why the ledger and this module are separate artifacts. `docs/governance/oaif6-interop-capability-ledger-2026-12-28.json`
is the claim; this module is the enforcement of the claim's ceiling. Neither one alone is worth
anything: a ledger nobody checks becomes fiction, and a checker with no ledger has nothing to check.
`tests/test_oaif6_interop_ledger.py` re-derives both halves from real bytes and real
tracked source and refuses a row whose evidence tier exceeds what its cited path can support.

Where the expectations come from (WP13). Every constant and bound below is read from the pinned
Edition 6 corpus at call time, never restated from ZARC's own implementation:

* the target vocabulary is `$defs.mapping.properties.target.enum` in `contract/edition6/bundle.schema.json`,
  which LANGUAGE.md:3 makes the normative concrete grammar;
* the primitive type names are `$defs.typeName.oneOf[0].enum` in the same file, so this module cannot
  drift from the schema's own idea of what a primitive is;
* the mapping rows are `contract/edition6/mappings.json`, whose bytes are digest-pinned in
  `authority.json` and reached only through it (see :func:`_corpus_text`);
* the projection law is LANGUAGE.md:46 and the mapping admission rule is README.md:19, quoted in the
  refusal messages themselves so a reader never has to trust a paraphrase.

Hard limits of this module. It resolves metadata and checks preservation. It never opens a socket,
never touches a vehicle network, never runs a target, and never converts an unsupported mapping into
a nearest-match fallback. `LANGUAGE.md:46` -- mapping acceptance confers no native protocol support,
and nothing here pretends otherwise.
"""
from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from engineering.output_policy import checkout_root

#: Refusal type. `reason` is the machine token and `missing_authority` names what would have to
#: exist for the request to succeed, so a caller can distinguish "ZARC has not written this" from
#: "the pinned specification forbids this".
class InteropRefusal(ValueError):
    def __init__(self, reason: str, detail: str, missing_authority: str = "") -> None:
        self.reason = reason
        self.missing_authority = missing_authority
        super().__init__(f"{reason}: {detail}" + (f" Missing authority: {missing_authority}."
                                                  if missing_authority else ""))


#: Rank over the evidence tiers, low to high. A row may report a tier at or below what its backing
#: code supports; reporting above it is the failure this ledger exists to prevent.
TIER_ORDER = ("NONE", "DECLARATION", "METADATA_PROJECTION", "SYNTHETIC_EXCHANGE",
              "VIRTUAL_WIRE_EVIDENCE")

#: Rank over the ZARC binding-surface grades, weakest to strongest.
SURFACE_ORDER = ("ABSENT", "EXTERNAL_BLOCKED", "DECLARATION_ONLY", "FIXTURE_ONLY",
                 "SYNTHETIC_EXCHANGE", "REAL_IMPLEMENTATION")

#: The Edition 6 subdirectory of the pinned corpus, as `authority.json` keys its paths.
CORPUS_SUBDIR = "edition6/"
CATALOGUE = CORPUS_SUBDIR + "mappings.json"
SCHEMA = CORPUS_SUBDIR + "bundle.schema.json"
CASES = CORPUS_SUBDIR + "cases.json"
LEDGER_RELPATH = "docs/governance/oaif6-interop-capability-ledger-2026-12-28.json"
LEDGER_SCHEMA = "zarc.oaif6-interop-capability-ledger/1"

#: The four decimal frame-selector families named at LANGUAGE.md:48, with each family's own
#: (max_frame_id, max_total_bits) pair taken from that sentence. CAN FD alone reaches 512 bits.
FRAME_SELECTOR_LIMITS = {"CAN": (2047, 64), "CAN FD": (2047, 512),
                         "DBC": (2047, 64), "LIN": (59, 64)}

#: Targets LANGUAGE.md:48 declares synchronous. Enforced by :func:`assert_operation_mode`, reached
#: from :func:`preserve_declaration` through :func:`assert_projection_admits_member` at the end here.
SYNCHRONOUS_OPERATION_TARGETS = frozenset({"SOME/IP", "gRPC", "OpenAPI", "AUTOSAR Adaptive"})

#: Targets LANGUAGE.md:48 declares read-only, so an inverse write claim about them is a refusal.
READ_ONLY_TARGETS = frozenset({"UDS", "GraphQL"})

#: The only implicit unit conversion Edition 6 admits (LANGUAGE.md:40 and PROFILE.md OA-68), as the
#: exact rational factor in each direction. Anything else must refuse.
PERMITTED_CONVERSIONS = {("km/h", "m/s"): Decimal(5) / Decimal(18),
                         ("m/s", "km/h"): Decimal(18) / Decimal(5)}

#: The six quality states the corpus vocabulary uses in its own examples; used only to recognise a
#: promotion attempt, never to invent an admissible state (that always comes from the member).
NON_VALID_QUALITIES = frozenset({"stale", "invalid", "unavailable", "uncertain"})

FRAME_SELECTOR = re.compile(r"([0-9]{1,4}):([0-9]{1,3}):([0-9]{1,2})")
PACKAGE_ROOT = Path(__file__).resolve().parent
# Routed through the shared checkout anchor (Z1-006) rather than recomputed from this module's own
# depth: the wheel ships src/, so a literal parents index asserts a layout the installed tree does
# not have. Inside a checkout the helper answers with the same directory, and `output_policy` is a
# root module, so the route costs the package-layering census nothing.
REPO_ROOT = checkout_root(__file__)
#: The corpus root these reads belong to. Named as text, not as a directory this module opens: the
#: bytes below are resolved by `authority.py` and this module never joins a path onto it.
CORPUS_ROOT = "src/engineering/integration/oaif/contract"


def _corpus_text(relpath: str) -> str:
    """Pinned Edition 6 bytes for `relpath`, taken through the package's one authority reader.

    `relpath` is corpus-relative (`edition6/mappings.json`), which is the key form
    `src/engineering/integration/oaif/authority.json` pins. Two properties matter and neither survives
    a local `PACKAGE_ROOT / "contract" / relpath`:

    * a second resolver of the pinned corpus skips the re-hash, so a hand-edited vendored file would
      read as a clean answer here while every other consumer refused it.
      `engineering.tooling.verification.oaif6_vendor.reader_findings` (the Z-WP02.4 single-reader rule)
      exists to refuse exactly this shape;
    * the record's own relative-path rule refuses `..`, absolute and drive-prefixed paths, so a path
      that reaches this function from a document cannot escape the corpus.

    Every failure still arrives as `InteropRefusal`: a path the record does not name, bytes that are
    absent, and bytes whose digest moved are three distinct `AuthorityError`s from the reader, and they
    all refuse here rather than resolving to a different answer. The refusal keeps naming the corpus
    root so a caller can tell "this build ships no Edition 6 corpus" from "the corpus disagrees with
    its pin".
    """
    from engineering.integration.oaif import authority  # noqa: PLC0415 (single reader of pinned bytes)

    try:
        raw = authority.artifact_bytes(relpath)
    except authority.AuthorityError as exc:
        raise InteropRefusal(
            "CORPUS_UNREADABLE",
            f"the single authority refuses to resolve the pinned Edition 6 file {relpath}: {exc}",
            f"digest-pinned OAIF 6.0.0 bytes under {CORPUS_ROOT}, matching the row this record pins") from exc
    try:
        return raw.decode("utf-8")
    except UnicodeError as exc:
        raise InteropRefusal("CORPUS_NOT_UTF8", f"the pinned Edition 6 file {relpath} is not UTF-8: {exc}",
                             "a vendored Edition 6 document that decodes as UTF-8") from exc


def schema_target_vocabulary() -> tuple[str, ...]:
    """The normative target list, read from the pinned schema rather than restated here."""
    schema = json.loads(_corpus_text(SCHEMA))
    enum = schema["$defs"]["mapping"]["properties"]["target"].get("enum")
    if not isinstance(enum, list) or not enum:
        raise InteropRefusal("SCHEMA_VOCABULARY_MISSING",
                             f"{SCHEMA} carries no $defs.mapping.properties.target.enum",
                             "an Edition 6 bundle schema that declares the target vocabulary")
    return tuple(enum)


def schema_primitive_type_names() -> frozenset[str]:
    """The primitive half of `typeName` per the pinned schema (LANGUAGE.md:12)."""
    schema = json.loads(_corpus_text(SCHEMA))
    for branch in schema["$defs"]["typeName"]["oneOf"]:
        if isinstance(branch, dict) and isinstance(branch.get("enum"), list):
            return frozenset(branch["enum"])
    raise InteropRefusal("SCHEMA_VOCABULARY_MISSING",
                         f"{SCHEMA} declares no primitive enum under $defs.typeName.oneOf",
                         "an Edition 6 bundle schema that enumerates primitive type names")


def catalogue_rows() -> dict[tuple[str, str, str], dict[str, Any]]:
    """Every Edition 6 catalogue mapping row, keyed by its exact (target, edition, selector).

    LANGUAGE.md:46 makes that triple unique; a duplicate is corpus corruption and refuses here
    rather than silently becoming whichever row a dict happened to keep.
    """
    document = json.loads(_corpus_text(CATALOGUE))
    rows: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in document.get("mapping", []):
        key = (row["target"], row["edition"], row["selector"])
        if key in rows:
            raise InteropRefusal("DUPLICATE_MAPPING", f"{CATALOGUE} carries two rows for {key}",
                                 "an Edition 6 catalogue in which each target, edition and selector tuple is unique")
        rows[key] = row
    vocabulary = set(schema_target_vocabulary())
    unmentioned = sorted(vocabulary - {key[0] for key in rows})
    unlisted = sorted({key[0] for key in rows} - vocabulary)
    if unmentioned or unlisted:
        raise InteropRefusal("TARGET_VOCABULARY_MISMATCH",
                             f"{CATALOGUE} rows and the schema target enum disagree: "
                             f"schema-only {unmentioned}, catalogue-only {unlisted}",
                             "an Edition 6 catalogue consistent with its own bundle schema")
    return rows


def bundle_mapping_rows(relpath: str) -> dict[tuple[str, str, str], dict[str, Any]]:
    """Mapping rows of any pinned Edition 6 bundle, keyed the same way as the catalogue.

    ZARC's projectors resolve rows from admitted bundles such as `genesis-zonal.json`, whose members
    carry real semantics; the catalogue `mappings.json` carries the placeholder kind-rows. Keeping the
    two lookups separate is what stops a genesis-backed projection being reported as catalogue support.
    """
    document = json.loads(_corpus_text(relpath))
    rows: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in document.get("mapping", []):
        key = (row["target"], row["edition"], row["selector"])
        if key in rows:
            raise InteropRefusal("DUPLICATE_MAPPING", f"{relpath} carries two rows for {key}",
                                 "an Edition 6 bundle in which each target, edition and selector tuple is unique")
        rows[key] = row
    return rows


def load_ledger() -> dict[str, Any]:
    """The committed ledger, refusing if it is not the schema this module grades."""
    path = REPO_ROOT / LEDGER_RELPATH
    if not path.is_file():
        raise InteropRefusal("LEDGER_MISSING", f"no interoperability ledger at {LEDGER_RELPATH}",
                             "the committed Edition 6 interoperability capability ledger")
    record = json.loads(path.read_text(encoding="utf-8"))
    if record.get("schema") != LEDGER_SCHEMA:
        raise InteropRefusal("LEDGER_SCHEMA", f"ledger declares schema {record.get('schema')!r}, "
                             f"expected {LEDGER_SCHEMA!r}",
                             "a ledger written against this module's schema")
    if not record.get("rows"):
        raise InteropRefusal("LEDGER_EMPTY", "the interoperability ledger carries no rows",
                             "a populated Edition 6 capability ledger")
    return record


def tier_rank(tier: str) -> int:
    if tier not in TIER_ORDER:
        raise InteropRefusal("UNKNOWN_TIER", f"{tier!r} is not one of {list(TIER_ORDER)}",
                             "an evidence tier this ledger defines")
    return TIER_ORDER.index(tier)


def assert_no_mandatory_loss(row: dict[str, Any], where: str) -> None:
    """Refuse a projection that would silently drop an obligation it declared mandatory.

    README.md:19 and LANGUAGE.md:40 both put this as an admission refusal, not a warning.
    """
    overlap = sorted(set(row.get("mandatory", [])) & set(row.get("loss", [])))
    if overlap:
        raise InteropRefusal(
            "MANDATORY_LOSS",
            f"{where} declares {overlap} both mandatory and lost; a projection that honoured this row "
            f"would silently remove an obligation the row says must survive",
            "an Edition 6 row whose mandatory and loss sets do not intersect")


def conversion_factor(from_unit: str, to_unit: str) -> Decimal:
    """The exact rational factor for the single conversion Edition 6 permits implicitly."""
    key = (from_unit, to_unit)
    if from_unit == to_unit:
        return Decimal(1)
    if key not in PERMITTED_CONVERSIONS:
        raise InteropRefusal(
            "CONVERSION_UNSUPPORTED",
            f"no Edition 6 authority converts {from_unit!r} to {to_unit!r}; LANGUAGE.md:40 permits only "
            f"km/h to m/s and back at exact ratios 5/18 and 18/5 and refuses all other implicit conversions",
            "a normative conversion rule for that unit pair, which Edition 6 does not carry")
    return PERMITTED_CONVERSIONS[key]


def resolve_named_type(contract: dict[str, Any], type_name: Any, *, where: str = "boundary") -> dict[str, Any]:
    """Exact named-type resolution at the interoperability boundary.

    LANGUAGE.md:26 requires a type name beginning with `@` to resolve within the contract and rejects
    duplicate names. A miss refuses with the names that do exist, so a near-miss spelling cannot be
    silently accepted as the intended type.
    """
    if not isinstance(type_name, str) or not type_name:
        raise InteropRefusal("TYPE_NAME_INVALID", f"{where} type name is {type_name!r}; expected a "
                             "non-empty string, either a primitive or an @-prefixed contract type",
                             "a contract member declaring a resolvable type name")
    if not type_name.startswith("@"):
        primitives = schema_primitive_type_names()
        if type_name not in primitives:
            raise InteropRefusal("TYPE_UNSUPPORTED",
                                 f"{where} type {type_name!r} is neither an @-prefixed contract type nor one "
                                 f"of the primitives the pinned schema enumerates {sorted(primitives)}",
                                 "an Edition 6 primitive or a named contract definition for that type")
        return {"primitive": type_name}
    wanted = type_name[1:]
    definitions = contract.get("types") or []
    names = [d.get("name") for d in definitions if isinstance(d, dict)]
    matches = [i for i, n in enumerate(names) if n == wanted]
    if len(matches) > 1:
        raise InteropRefusal("TYPE_DUPLICATE",
                             f"{where} type {type_name!r} resolves to {len(matches)} contract definitions; "
                             "LANGUAGE.md:26 rejects duplicate names",
                             "a contract with one definition per type name")
    if not matches:
        raise InteropRefusal("TYPE_UNRESOLVED",
                             f"{where} type {type_name!r} does not resolve within the contract; declared "
                             f"names are {sorted(n for n in names if isinstance(n, str))}",
                             "the named type declaration in the same contract, which Edition 6 requires "
                             "LANGUAGE.md:26 to be local rather than federated")
    definition = definitions[matches[0]]
    if definition.get("kind") not in {"record", "variant", "enum", "flags", "fixed", "array",
                                      "sequence", "optional", "map", "tensor", "opaque"}:
        raise InteropRefusal("TYPE_KIND_UNKNOWN",
                             f"{where} type {type_name!r} has kind {definition.get('kind')!r}, outside the "
                             "definition kinds LANGUAGE.md:13 lists",
                             "an Edition 6 definition kind for that type")
    return {"primitive": None, "name": wanted, "definition": definition}


def preserve_declaration(contract: dict[str, Any], row: dict[str, Any], member: dict[str, Any],
                         value: Any = None, quality: Any = None) -> dict[str, Any]:
    """Unit, quality and range preservation for one projected member.

    Returns a structured report, because the ledger needs to say *which* obligations survived and not
    merely that something passed. Every check refuses with the rule it enforces.
    """
    where = f"{row.get('target')} {row.get('edition')} {row.get('selector')}"
    assert_projection_admits_member(row, member, where)
    if row.get("unit") != member.get("unit"):
        raise InteropRefusal("UNIT_NOT_PRESERVED",
                             f"{where}: mapping unit {row.get('unit')!r} but member unit "
                             f"{member.get('unit')!r}; README.md:19 requires preserving unit exactly",
                             "a mapping row and a contract member that state the same unit")
    if row.get("meaning") != member.get("meaning"):
        raise InteropRefusal("MEANING_NOT_PRESERVED",
                             f"{where}: mapping meaning {row.get('meaning')!r} but member meaning "
                             f"{member.get('meaning')!r}; LANGUAGE.md:30 makes meaning the physical "
                             "quantity, and README.md:19 requires preserving it exactly",
                             "a mapping row whose meaning agrees with the member it projects")
    declared = conversion_factor(member.get("unit"), row.get("unit"))

    admissible = member.get("quality")
    if quality is not None:
        if not isinstance(admissible, list) or quality not in admissible:
            raise InteropRefusal("QUALITY_UNDECLARED",
                                 f"{where}: quality {quality!r} is not among the member's declared states "
                                 f"{admissible!r}; LANGUAGE.md:30 makes the member's quality list the only "
                                 "admissible set",
                                 "a member declaring that quality state")
        if quality in NON_VALID_QUALITIES:
            raise InteropRefusal("QUALITY_PROMOTION_REFUSED",
                                 f"{where}: quality {quality!r} must not be exported as valid; LANGUAGE.md:30 "
                                 "says invalid, stale, uncertain or unavailable observations must not silently "
                                 "become valid",
                                 "a valid observation, which no relabelling of this one can supply")

    bounds = member.get("range")
    checked_range = "not_declared"
    if bounds is not None:
        if not (isinstance(bounds, list) and len(bounds) == 2):
            raise InteropRefusal("RANGE_MALFORMED",
                                 f"{where}: member range is {bounds!r}; LANGUAGE.md:27 declares inclusive "
                                 "bounds as two decimal strings",
                                 "a member declaring its range as an ordered pair of decimal strings")
        try:
            low, high = Decimal(str(bounds[0])), Decimal(str(bounds[1]))
        except InvalidOperation as error:
            raise InteropRefusal("RANGE_NOT_DECIMAL",
                                 f"{where}: member range bounds {bounds!r} are not decimal strings: {error}",
                                 "a member declaring decimal bound strings") from error
        checked_range = f"{low}..{high}"
        if value is not None:
            if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
                raise InteropRefusal("RANGE_VALUE_NOT_NUMERIC",
                                     f"{where}: a range is declared but the value {value!r} is "
                                     f"{type(value).__name__}",
                                     "a numeric value, since only a number can sit in a declared range")
            if not (low <= Decimal(str(value)) <= high):
                raise InteropRefusal("RANGE_EXCEEDED",
                                     f"{where}: value {value!r} is outside the declared inclusive bounds "
                                     f"{checked_range}; LANGUAGE.md:27 says overflow always refuses",
                                     "a value within the range the contract declares for this member")

    return {"schema": "zarc.oaif6-preservation-report/1", "target": row.get("target"),
            "edition": row.get("edition"), "selector": row.get("selector"),
            "member": row.get("member"), "unit": row.get("unit"), "meaning": row.get("meaning"),
            "unit_preserved": True, "meaning_preserved": True, "declared_loss": list(row.get("loss", [])),
            "mandatory": list(row.get("mandatory", [])), "conversion_factor": str(declared),
            "quality": quality, "quality_states": list(admissible) if isinstance(admissible, list) else None,
            "range": checked_range, "type_resolution": None,
            "scope": "METADATA_AND_VALUE_PRESERVATION_ONLY_NOT_TRANSPORT",
            "native_protocol_support": "NOT_CONFERRED", "delivery": "NOT RUN",
            "acceptance": "NOT RUN"}


def check_frame_selector(target: str, selector: str) -> tuple[int, int, int]:
    """Validate a decimal frame selector against the limits LANGUAGE.md:48 states per family."""
    limits = FRAME_SELECTOR_LIMITS.get(target)
    if limits is None:
        raise InteropRefusal("SELECTOR_FAMILY_UNSUPPORTED",
                             f"{target} is not one of the frame-selector families {sorted(FRAME_SELECTOR_LIMITS)}; "
                             "LANGUAGE.md:48 gives decimal frame rules to those and no others",
                             "an Edition 6 rule describing selectors for this target")
    match = FRAME_SELECTOR.fullmatch(selector)
    if match is None:
        raise InteropRefusal("SELECTOR_MALFORMED",
                             f"{target} selector {selector!r} is not three decimal parts; LANGUAGE.md:48 "
                             "says the selector contains decimal frame ID, starting bit and bit width",
                             "a frame:id:bit:width selector written in the decimal form Edition 6 declares")
    frame_id, start, width = (int(part) for part in match.groups())
    max_frame, max_bits = limits
    if frame_id > max_frame or start + width > max_bits or width not in (8, 16, 32, 64):
        raise InteropRefusal("SELECTOR_OUT_OF_DOMAIN",
                             f"{target} selector {selector!r} exceeds its declared domain (frame id up to "
                             f"{max_frame}, bits within {max_bits}); LANGUAGE.md:48 says only little-endian "
                             "uint8/16/32/64 signals fit",
                             f"a {target} allocation inside frame id 0-{max_frame} and {max_bits} bits")
    return frame_id, start, width


#: The Edition 6 bundles ZARC's own projectors resolve rows from, besides the catalogue, as the bare
#: document names the ledger and the corpus directory use.
PROJECTED_BUNDLE_NAMES = ("genesis-zonal.json",)
#: The same bundles in the corpus-relative form `authority.json` pins and `_corpus_text` accepts.
#: The distinction is load-bearing: `contract/genesis-zonal.json` is not a path, only
#: `contract/edition6/genesis-zonal.json` is, and asking the reader for the bare name made every
#: bundle-backed lookup refuse with a corpus-absence token before the caller's own question -- is
#: this tuple declared anywhere in the pinned edition? -- could be answered. Derived from the names
#: above so the two lists cannot drift apart.
PROJECTED_BUNDLES = tuple(f"{CORPUS_SUBDIR}{name}" for name in PROJECTED_BUNDLE_NAMES)


def assess(target: str, edition: str, selector: str,
           ledger: dict[str, Any] | None = None) -> dict[str, Any]:
    """Look up ledger rows for an exact Edition 6 tuple, with the authority half re-derived.

    Authority comes first and independently of the ledger: the tuple must exist in the pinned
    catalogue or in a pinned bundle ZARC actually projects, so a row cannot be invented in JSON for a
    tuple the corpus does not declare.
    """
    catalogue = catalogue_rows()
    key = (target, edition, selector)
    authority_row = catalogue.get(key)
    authority_source = CATALOGUE
    if authority_row is None:
        for relpath in PROJECTED_BUNDLES:
            found = bundle_mapping_rows(relpath).get(key)
            if found is not None:
                # `relpath` is already corpus-relative, which is the form every refusal quotes.
                authority_row, authority_source = found, relpath
                break
    if authority_row is None:
        near = sorted(k[2] for k in catalogue if k[0] == target)
        raise InteropRefusal(
            "MAPPING_ROW_ABSENT",
            f"no pinned Edition 6 document carries a mapping row for {key}; catalogue selectors for that "
            f"target are {near}",
            "an Edition 6 mapping row for that target, edition and selector, which only the OAIF "
            "maintainers can add")
    assert_no_mandatory_loss(authority_row, f"{target} {edition} {selector}")
    record = ledger or load_ledger()
    matches = [r for r in record["rows"] if (r.get("target"), r.get("edition"), r.get("selector")) == key]
    if not matches:
        raise InteropRefusal("LEDGER_ROW_UNRESOLVED",
                             f"tuple {key} is declared in {authority_source} but no ledger row covers it",
                             "one ledger row per Edition 6 tuple")
    catalogue_matches = [r for r in matches if r["kind"] == "catalogue"]
    if len(catalogue_matches) > 1:
        raise InteropRefusal("LEDGER_ROW_AMBIGUOUS",
                             f"tuple {key} matches {len(catalogue_matches)} catalogue ledger rows; expected at most 1",
                             "one catalogue row per Edition 6 tuple")
    return {"authority_row": authority_row, "authority_source": authority_source,
            "ledger_rows": matches, "catalogue_row": catalogue_matches[0] if catalogue_matches else None,
            "best": max(matches, key=lambda r: tier_rank(r["evidence_tier"])),
            "zarc_can_project": any(tier_rank(r["evidence_tier"]) >= tier_rank("METADATA_PROJECTION")
                                    for r in matches)}


def require_admitted(target: str, edition: str, selector: str, direction: str = "out",
                     ledger: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return the strongest ledger row ZARC can actually perform, or refuse naming the gap.

    Three distinct refusals, deliberately never collapsed into one: the edition has no authority for
    the tuple, the edition admits the tuple but forbids the direction, and the tuple and direction are
    fine but ZARC has written no projector. Those need different fixes and a caller cannot tell them
    apart from a single generic failure.
    """
    if direction not in ("in", "out", "both"):
        raise InteropRefusal("DIRECTION_INVALID", f"direction {direction!r} is not in, out or both",
                             "a caller naming the projection direction it means")
    assessed = assess(target, edition, selector, ledger)
    candidates = [r for r in assessed["ledger_rows"]
                  if direction in ({"in", "out"} if r["direction"] == "both" else {r["direction"]})]
    if not candidates:
        declared = sorted({r["direction"] for r in assessed["ledger_rows"]})
        if direction == "in":
            raise InteropRefusal(
                "INVERSE_REFUSED",
                f"{target} {edition} {selector}: LANGUAGE.md:46 admits a reverse lookup only for an "
                "unambiguous Vehicle.Speed entry and says all other inverse requests must refuse; the "
                f"ledger declares direction {declared} for this tuple",
                "an Edition 6 rule permitting the inverse leg for this target, which does not exist")
        raise InteropRefusal("FORWARD_REFUSED",
                             f"{target} {edition} {selector}: the ledger declares direction {declared} and "
                             "admits no forward projection",
                             "an Edition 6 forward projection rule for this target")
    row = max(candidates, key=lambda r: tier_rank(r["evidence_tier"]))
    if tier_rank(row["evidence_tier"]) < tier_rank("METADATA_PROJECTION"):
        raise InteropRefusal(
            "INTEROP_UNSUPPORTED",
            f"{target} {edition} {selector}: declared in {assessed['authority_source']} but ZARC carries no "
            f"projection for it (evidence tier {row['evidence_tier']}, binding surface "
            f"{row['binding_surface']}). LANGUAGE.md:46 states mapping acceptance confers no native "
            "protocol support, and README.md:19 states serialization and transport require separate "
            f"evidence. Scope limitation recorded: {row['scope_limitation']}",
            f"a ZARC projector for {target} plus the separate serialization and transport evidence; "
            f"external owner: {row['external_owner']}")
    if target in READ_ONLY_TARGETS and direction == "in":
        raise InteropRefusal("TARGET_READ_ONLY",
                             f"{target}: LANGUAGE.md:48 declares this target read-only, so a target-to-OAIF "
                             "write path cannot be admitted",
                             "an Edition 6 rule permitting writes to this target, which does not exist")
    return row


def implementation_present(row: dict[str, Any]) -> bool:
    """Whether the row's cited ZARC path exists as tracked source. Read-only; never imports it."""
    implementation = row.get("implementation")
    if not implementation:
        return False
    path = REPO_ROOT / implementation["path"]
    return path.is_file()


def supported_projection_targets(ledger: dict[str, Any] | None = None) -> list[str]:
    """Targets the ledger admits at or above METADATA_PROJECTION, computed from the rows."""
    record = ledger or load_ledger()
    return sorted({r["target"] for r in record["rows"]
                   if tier_rank(r["evidence_tier"]) >= tier_rank("METADATA_PROJECTION")
                   and r["kind"] in ("scoped_subset", "guard", "zarc_register_subset")})


#: Both guards below are defined after their only caller. That placement is not an accident of
#: drafting: `docs/governance/oaif6-interop-capability-ledger-2026-12-28.json` pins
#: `E6I-S-UNSUPPORTED-REFUSAL` to `edition6_interop_ledger.py:459 require_admitted`, an owner-gated
#: row this lane must not rewrite, and inserting lines above it would move the declaration out from
#: under its own citation and fail the ledger for a reason that has nothing to do with the claim.
def assert_operation_mode(row: dict[str, Any], member: dict[str, Any], where: str) -> None:
    """Refuse an asynchronous operation on a target the edition declares synchronous.

    LANGUAGE.md:48 states it flatly: "SOME/IP, gRPC, OpenAPI and AUTOSAR Adaptive operations are
    synchronous." `bundle.schema.json` `$defs.member.call.mode` admits six spellings -- sync, async,
    oneway, client-stream, server-stream, duplex -- so an operation carrying any of the last five
    under one of those four targets is a declaration the edition contradicts, not a variant ZARC is
    free to project.

    Two deliberate non-refusals keep this from asserting a rule the pinned contract does not carry.
    `$defs.member` lists `required` as name, kind, type, unit, meaning and access -- `call` is not
    required -- so an operation that declares no call block contradicts nothing and passes. And the
    guard keys on `kind == "operation"`, because the sentence is about operations; a property, event
    or stream on the same target keeps its own rules.
    """
    if row.get("target") not in SYNCHRONOUS_OPERATION_TARGETS or member.get("kind") != "operation":
        return
    call = member.get("call")
    mode = call.get("mode") if isinstance(call, dict) else None
    if mode is None or mode == "sync":
        return
    raise InteropRefusal(
        "OPERATION_MODE_CONTRADICTS_EDITION",
        f"{where}: member {member.get('name')!r} declares call.mode {mode!r} on "
        f"{row.get('target')}, but LANGUAGE.md:48 states SOME/IP, gRPC, OpenAPI and AUTOSAR Adaptive "
        "operations are synchronous; projecting this row would report an exchange the edition says "
        "cannot happen",
        f"a {row.get('target')} rule permitting an asynchronous operation, which Edition 6 does not "
        "carry")


def assert_projection_admits_member(row: dict[str, Any], member: dict[str, Any],
                                    where: str) -> None:
    """Every rule the row and the member must satisfy together before a preservation report exists.

    :func:`assert_no_mandatory_loss` reads the row alone, so it stays callable on its own. This is the
    point where the row's target and the member's own declaration are both in hand, which is what the
    synchronous-operation sentence needs.
    """
    assert_no_mandatory_loss(row, where)
    assert_operation_mode(row, member, where)


__all__ = ["InteropRefusal", "TIER_ORDER", "SURFACE_ORDER", "PROJECTED_BUNDLES", "assess",
           "assert_no_mandatory_loss", "assert_operation_mode",
           "assert_projection_admits_member",
           "bundle_mapping_rows", "catalogue_rows", "check_frame_selector", "conversion_factor", "implementation_present",
           "load_ledger", "preserve_declaration", "require_admitted", "resolve_named_type",
           "schema_primitive_type_names", "schema_target_vocabulary", "supported_projection_targets",
           "tier_rank", "LEDGER_RELPATH", "LEDGER_SCHEMA"]
