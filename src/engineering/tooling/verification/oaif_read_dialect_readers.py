# SPDX-License-Identifier: Apache-2.0
"""The executable census of ZARC's OAIF 2.0.0 read-dialect readers.

``specification/core.md:24`` declares one read dialect. RI-15 recorded that ZARC had
acquired two independent implementations of it - ``integration.oaif_candidate.source``
and ``tooling.verification.oaif_candidate_authority.loads`` - and that no test fed one
refusal vector to more than one reader, so a divergence between them was silent. The
owner authorised resolving it, and this module is the part of the resolution that has
to stay true afterwards: it is the list ``tests/test_oaif200_read_dialect_differential.py``
feeds vectors to, and the expectation that discovery agrees with it.

A third self-implemented reader landed while that resolution was in flight (PR #1535,
``engineering.oaif2``, merged as ``fe96f42c``). RI-15's premise said "two, soon three"; the
three have arrived, and the census is written so that the number is measured rather than
recited.

Two separate questions are kept apart deliberately.

*Who implements the dialect themselves?* :func:`discover` answers that from the
filesystem, by looking for the syntactic fingerprints of the clause's numeric and
structural refusals. Exactly one module may do it unannounced, and it is
:data:`AUTHORITY_MODULE`; any other discovered module has to be an accountable registered
reader or :func:`classification_gap` reports it. A new self-implemented reader appearing
with neither is the regression RI-15 describes, so it is a test failure.

*Who offers the dialect to callers?* :data:`READERS` answers that, and it is a
declared list because readers are reached through differently named entry points. A
reader listed here whose entry point disappears is also a test failure, so the two
lists cannot rot independently.

Designation basis for :data:`AUTHORITY_MODULE`, clause by clause against
``docs/upstream/oaif-2.0.0/specification/core.md:24``:

* the clause admits two source forms ("restricted YAML 1.2-style JSON-compatible
  subset or RFC 8259 JSON"); the authority reads both, the campaign-side reader read
  neither;
* the clause enumerates six parser rejections ("aliases, anchors, explicit tags,
  directives, duplicate keys and multiple documents"); the authority enforces all six,
  the campaign-side reader enforced only duplicate names, and could not have seen the
  other five;
* the clause sets three resource ceilings ("1 MiB, nesting to 48 levels and parsed
  nodes to 50,000"); the authority enforces all three, the campaign-side reader enforced
  none;
* the clause interprets only "canonical integer tokens", which refuses ``-0``; the
  authority refused it, the campaign-side reader silently coerced it to ``0``.

So the designation follows from coverage of the clause, not from which module was
written first or which one the campaign owns.

Why a second self-implemented reader is allowed to stay
-------------------------------------------------------

``engineering.oaif2`` arrived from PR #1535 after RI-15 was authorised, and it is a
self-implemented reader the fingerprint scan finds. It is *not* folded into the authority,
and that is a technical decision rather than a preference:

* the campaign needs one dialect to import, and it has one;
* ``oaif2`` exists to re-derive the format independently. Its own
  ``crosscheck.py`` states the reason - agreement is "evidence about the format, not
  evidence that ZARC can import upstream's code", which is how a producer's digest claim
  gets checked "without trusting the producer or the reference". Routing its read path
  through the authority would delete the property that makes the cross-check evidence and
  turn the second opinion into an echo;
* it is standard-library only by that design, while the authority reaches the admitted YAML
  subset through ``pyyaml``, which the authority's own docstring records as hash-pinned in
  the CI tooling lock and absent on plain installs (it raises ``SourceToolUnavailable``).
  A verification path that must run without a third-party YAML library cannot delegate.

So the honest outcome is the one RI-15's authorisation named: the authority is designated
for consumers, ``oaif2`` is a declared independent reader, and the differential matrix in
``tests/test_oaif200_read_dialect_differential.py`` is what keeps the two honest.
:data:`DECLARED_DIVERGENCES` is where the two readings of the subset that are *not* yet
agreed are recorded, measured fresh on every run rather than remembered.
"""
from __future__ import annotations

import ast
import pathlib
import re

REPO_ROOT = pathlib.Path(__file__).resolve().parents[4]
SRC = REPO_ROOT / "src" / "engineering"

AUTHORITY_MODULE = "engineering.integration.oaif_candidate.source"
AUTHORITY_FILE = "src/engineering/integration/oaif_candidate/source.py"
READ_DIALECT_CLAUSE = "core.md:24"
CANONICALISATION_CLAUSE = "core.md:26"

#: The one module besides the authority that is allowed to implement the dialect itself,
#: and the two facts that make keeping it self-implemented a technical decision rather than
#: an oversight. Both are re-measured, not recited: the needle is read out of the file and
#: the dependency census is taken from the import statements.
INDEPENDENT_MODULE = "engineering.oaif2.canonical"
INDEPENDENT_FILE = "src/engineering/oaif2/canonical.py"
INDEPENDENT_PROOF_FILE = "src/engineering/oaif2/crosscheck.py"
INDEPENDENT_PROOF_NEEDLE = "not evidence that ZARC can import upstream's code"
#: Packages the independent reader may import beyond the standard library. It must import
#: none of these, and it must not import the authority either: delegating is the property
#: the declaration exists to refuse.
INDEPENDENT_FORBIDDEN_IMPORTS = ("yaml", "engineering.integration.oaif_candidate")

#: The clause and code each side attributes to an input the two readers do not classify
#: alike, and why. Measured, not remembered: :func:`measured_divergences` recomputes it and
#: ``tests/test_oaif200_read_dialect_differential.py`` fails if the table and the tree
#: disagree in either direction, so a divergence that is repaired has to be deleted from
#: the record rather than left as a stale excuse.
DECLARED_DIVERGENCES = (
    {
        "case": "R-05", "form": "json", "authority": "nonstandard-constant",
        "independent": "non-integer-number",
        "why": "core.md:24 separates 'only canonical integer tokens are implicitly "
               "interpreted' from the nonstandard-constant clause. The authority refuses "
               "NaN under the constant clause; the independent reader has one message for "
               "'non-integer or non-finite numeric token' and therefore names the numeric "
               "clause. Same verdict, different obligation cited.",
    },
    {
        "case": "R-06", "form": "json", "authority": "nonstandard-constant",
        "independent": "non-integer-number",
        "why": "Infinity is refused by both readers for the same reason as R-05: the "
               "independent derivation has one message covering non-integer and non-finite "
               "tokens together, so it cites the numeric-token clause where the authority "
               "cites the nonstandard-constant clause.",
    },
    {
        "case": "R-08", "form": "json", "authority": "malformed-source",
        "independent": "none",
        "why": "The authority re-types the parser's complaint as SourceError. The "
               "independent reader lets the standard library's JSONDecodeError escape, so "
               "it refuses with a verdict but with no clause citation at all. Both refuse; "
               "only one says why in terms of the clause.",
    },
    {
        "case": "Y-NONFINITE", "form": "yaml", "authority": "nonstandard-constant",
        "independent": "non-integer-number",
        "why": "The YAML leg of R-05: '-.inf' reaches the same merged numeric message.",
    },
    {
        "case": "Y-DIRECTIVE", "form": "yaml", "authority": "multiple-documents",
        "independent": "authoring-construct",
        "why": "A '%YAML 1.2' directive is refused by both. The authority's scanner sees "
               "the '---' that follows and reports the document-count obligation; the "
               "independent parser refuses the indicator itself, which is the clause about "
               "directives. Neither reading is wrong; the record exists so the difference "
               "is visible instead of averaged away.",
    },
)

#: The refusal whose treatment differed between the two readers RI-15 found, recorded
#: here so the differential test names the gap rather than quietly omitting it.
KNOWN_DIVERGENCE = {
    "token": "-0",
    "was": "source.py refused it as a noncanonical integer token; "
           "oaif_candidate_authority.loads accepted it as 0",
    "now": "both refuse it, because the second reader now delegates to the authority",
    "clause": f"{READ_DIALECT_CLAUSE}: only canonical integer tokens are implicitly "
              f"interpreted",
}

#: What the vector set exercises, and therefore what the matrix must cover per form.
VECTOR_CLASSES = ("read_refusal", "read_acceptance")


class Reader:
    """One module that hands the ``core.md:24`` dialect to callers."""

    def __init__(self, name: str, module: str, role: str, json_entry: str | None,
                 yaml_entry: str | None, note: str):
        self.name = name
        self.module = module
        self.role = role
        self.json_entry = json_entry
        self.yaml_entry = yaml_entry
        self.note = note

    def forms(self) -> tuple[str, ...]:
        return tuple(form for form, entry in (("json", self.json_entry),
                                              ("yaml", self.yaml_entry)) if entry)

    def __repr__(self) -> str:  # pragma: no cover - diagnostics only
        return f"Reader({self.name!r}, role={self.role!r}, forms={self.forms()!r})"


#: The readers the differential matrix feeds. Every entry must import and every named
#: entry point must be callable; ``role`` is ``"authority"`` for the one module that
#: implements the clause and ``"delegates"`` for a reader whose decisions come from it.
READERS: tuple[Reader, ...] = (
    Reader(
        name="oaif_candidate.source",
        module=AUTHORITY_MODULE,
        role="authority",
        json_entry="read_json_source",
        yaml_entry="read_yaml_source",
        note="The designated authority for core.md:24. Implements the refusals and the "
             "three resource ceilings, and carries the clause on every SourceError.",
    ),
    Reader(
        name="oaif_candidate_authority.loads",
        module="engineering.tooling.verification.oaif_candidate_authority",
        role="delegates",
        json_entry="loads",
        yaml_entry=None,
        note="Campaign-side reader kept for the cross-repo vector set's RuleRefusal type. "
             "It implements no dialect rule of its own any more: loads() calls the "
             "authority's read_json_source and re-types the refusal. It claims the JSON "
             "form only, because the frozen vector set exercises the JSON leg.",
    ),
    Reader(
        name="oaif2.canonical",
        module=INDEPENDENT_MODULE,
        role="independent",
        json_entry="read_json_source",
        yaml_entry="read_yaml_source",
        note="The campaign's deliberate second derivation of core.md:24, arrived through "
             "PR #1535 after RI-15 was authorised. It is kept self-implemented on purpose: "
             "its crosscheck records that agreement is evidence about the format rather "
             "than evidence that ZARC can import upstream's code, so routing its read path "
             "through the authority would turn the second opinion into an echo. It is also "
             "standard-library only, while the authority reaches the YAML subset through "
             "the admitted parser and raises SourceToolUnavailable without it. Registered "
             "here so the matrix compares it clause by clause; it is not a caller.",
    ),
)

#: Modules examined for the census and excluded, each with the reason it is not a
#: reader of this dialect. ``tests/test_oaif200_read_dialect_differential.py`` re-checks
#: the reason still holds, so an exclusion cannot outlive the fact that justified it.
NON_READERS: tuple[dict[str, str], ...] = (
    {
        "module": "engineering.integration.oaif_consumer.contracts",
        "reads": "OAIF checkout cataloguing records (registry.json, candidate "
                 "manifest.json and delivery.json) and ZARC review-vector files",
        "reason": "It parses those records with bare json.loads and asserts no clause "
                  "obligation, so it is not a reader of the core.md:24 dialect; it "
                  "reports digests and counts about candidate files rather than reading "
                  "a contract source. The consumer band is also not authorised to read "
                  "2.0.0 sources for admission: consumer_cutover is NOT_AUTHORIZED.",
    },
    {
        "module": "engineering.tooling.verification.oaif_governed_history",
        "reads": "zarc.oaif-governed-history-review/1",
        "reason": "A ZARC-authored transcript schema, not an OAIF contract source. It "
                  "refuses duplicate names and non-finite constants for its own record "
                  "integrity, which is why the fingerprint scan notices it.",
    },
    {
        "module": "engineering.tooling.verification.migration_references",
        "reads": "zarc.zero-legacy-migration-inventory/1",
        "reason": "A governance inventory, not an OAIF contract source.",
    },
    {
        "module": "engineering.tooling.verification.oaif_candidate_vectors",
        "reads": "the vendored candidate subset through the campaign authority",
        "reason": "It generates and checks the shared vector set; it delegates its "
                  "reading and its canonicalisation and defines no dialect rule itself.",
    },
)

# ---------------------------------------------------------------- discovery

_KWARG_MARKERS = {
    "object_pairs_hook": "duplicate-names",
    "parse_float": "non-integer-number",
}
# (?:0|[1-9] is the canonical-integer alternation that refuses 07, +7 and -0; it is not
# a general JSON feature and does not occur in a permissive reader.
_CANONICAL_INTEGER = re.compile(r"\(\?0\|\[1-9\]")
_YAML_EVENT_PARSE = re.compile(r"yaml\.(?:parse|compose)\(")
_AUTHORING_REFUSAL = re.compile(r"anchors,? aliases|aliases,? anchors", re.I)
MIN_INDEPENDENT_MARKERS = 2
# ``parse_constant`` is deliberately absent: refusing NaN is how any strict record
# reader in this tree is written, so it says nothing about the OAIF dialect. Refusing a
# non-integer *structural* number is what only a core.md:24 reader does.


def markers_for(path: pathlib.Path) -> set[str]:
    """Which core.md:24 obligations a module appears to implement itself."""
    text = path.read_text(encoding="utf-8", errors="replace")
    found: set[str] = set()
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return found
    keywords = {kw.arg for node in ast.walk(tree) if isinstance(node, ast.Call)
                for kw in node.keywords if kw.arg}
    for keyword, marker in _KWARG_MARKERS.items():
        if keyword in keywords:
            found.add(marker)
    if _CANONICAL_INTEGER.search(text):
        found.add("canonical-integer-token")
    if _YAML_EVENT_PARSE.search(text):
        found.add("yaml-subset-parse")
    if _AUTHORING_REFUSAL.search(text):
        found.add("authoring-construct-refusal")
    return found


def relative(path: pathlib.Path) -> str:
    return path.relative_to(REPO_ROOT).as_posix()


def dotted(relative_path: str) -> str:
    """The importable name of a source file under ``src``."""
    stem = relative_path[len("src/"):].removesuffix(".py")
    return stem.replace("/", ".").removesuffix(".__init__")


def module_path(module: str) -> pathlib.Path:
    """The source file implementing a dotted module name under ``src``."""
    path = REPO_ROOT / "src" / (module.replace(".", "/") + ".py")
    if not path.is_file():
        raise FileNotFoundError(f"{module} has no source file at {relative(path)}")
    return path


def discover() -> dict[str, list[str]]:
    """Every module under src/engineering that implements the dialect itself.

    Two independent fingerprints, not one: a single ``object_pairs_hook`` is a common
    way to read a strict record of any shape, whereas a module that both refuses
    duplicate member names and refuses non-integer structural tokens (or carries the
    canonical-integer alternation and the YAML anchor refusal) is reading OAIF's
    dialect rather than its own.
    """
    hits: dict[str, list[str]] = {}
    for path in sorted(SRC.rglob("*.py")):
        markers = markers_for(path)
        if len(markers) >= MIN_INDEPENDENT_MARKERS:
            hits[relative(path)] = sorted(markers)
    return hits


def accountable_modules() -> set[str]:
    """Modules allowed to appear in the census: the authority plus every registered reader.

    Registration is the accountability mechanism, so a module cannot self-declare: it has a
    :class:`Reader` entry whose entry points are imported and called by the matrix, and an
    ``independent`` role additionally has to survive the checks in
    ``tests/test_oaif200_read_dialect_differential.py``.
    """
    return {AUTHORITY_MODULE} | reader_modules()


def independent_implementations() -> list[str]:
    """Discovered dialect implementations that are neither the authority nor accountable."""
    accountable = accountable_modules()
    return sorted(name for name in discover() if dotted(name) not in accountable)


def classification_gap() -> list[str]:
    """Discovered modules not accounted for by the authority designation."""
    return independent_implementations()


def authority_refusal_codes() -> set[str]:
    """The refusal vocabulary the designated authority actually uses, read from its source.

    The independent reader cites codes from this vocabulary rather than inventing its own, so
    the comparison is between two namings of the same obligations. Derived by measurement so
    a renamed code here fails a test instead of silently widening the gap.
    """
    text = (REPO_ROOT / AUTHORITY_FILE).read_text(encoding="utf-8")
    return set(re.findall(r'refusal="([a-z][a-z0-9-]*)"', text))


def verdict(callable_, text: str) -> tuple[str, str, str]:
    """(outcome, clause, refusal) for one read attempt, without importing the test module."""
    try:
        callable_(text)
        return ("ACCEPT", "", "")
    except Exception as exc:  # noqa: BLE001 - capturing the refusal is the whole point
        clause = getattr(exc, "clause", None)
        refusal = getattr(exc, "refusal", None)
        return ("REFUSE",
                clause if isinstance(clause, str) and clause else "<no clause>",
                refusal if isinstance(refusal, str) and refusal
                else f"<no code: {type(exc).__name__}>")


def measured_divergences(json_pairs, yaml_pairs=()) -> list[dict]:
    """Where the authority and the declared independent reader cite different obligations.

    ``json_pairs``/``yaml_pairs`` are ``(case id, input text)`` sequences. Returns the
    differences as records keyed like :data:`DECLARED_DIVERGENCES`, so the test compares two
    measurements rather than trusting a constant.
    """
    authority_reader = authority()
    authority_module = load(authority_reader)
    others = [reader for reader in READERS if reader.role == "independent"]
    if len(others) != 1:
        raise AssertionError(f"expected exactly one declared independent reader, got {others!r}")
    independent_reader, independent_module = others[0], load(others[0])
    out: list[dict] = []
    for form, pairs in (("json", json_pairs), ("yaml", yaml_pairs)):
        authority_entry = (authority_reader.json_entry if form == "json"
                           else authority_reader.yaml_entry)
        other_entry = (independent_reader.json_entry if form == "json"
                       else independent_reader.yaml_entry)
        if not authority_entry or not other_entry:
            raise AssertionError(f"{form} cases were given but a reader claims no such form")
        for case, text in pairs:
            first = verdict(getattr(authority_module, authority_entry), text)
            second = verdict(getattr(independent_module, other_entry), text)
            if first[:3] != second[:3]:
                out.append({"case": case, "form": form,
                            "authority": cited(first), "independent": cited(second),
                            "outcome_agrees": first[0] == second[0]})
    return out


def cited(outcome: tuple[str, str, str]) -> str:
    """The refusal code an outcome cites, or ``none`` when it cites no code at all.

    ``verdict`` reports the exception type when a refusal carries no ``refusal`` attribute,
    which is diagnostic text rather than a vocabulary term; a divergence record has to name
    the absence, because "refused without saying which clause" is the thing RI-15 was about.
    """
    if outcome[0] == "ACCEPT":
        return "accept"
    return outcome[2] if not outcome[2].startswith("<no code") else "none"


def reader_modules() -> set[str]:
    return {reader.module for reader in READERS}


def authority() -> Reader:
    matches = [reader for reader in READERS if reader.role == "authority"]
    if len(matches) != 1:
        raise AssertionError(f"expected exactly one authority reader, got {matches!r}")
    return matches[0]


def load(reader: Reader):
    """Import a registered reader and prove its claimed entry points are callable."""
    import importlib
    module = importlib.import_module(reader.module)
    missing = [entry for entry in (reader.json_entry, reader.yaml_entry)
               if entry is not None and not callable(getattr(module, entry, None))]
    if missing:
        raise AssertionError(f"{reader.module} no longer exposes callable {missing}")
    return module


#: The package edge the designation creates, and the reverse edge that must never
#: appear. ``package_layering`` records the first and fails closed on the second: an
#: authority that imported from a consumer band would be a module-level cycle, and the
#: model permits none (``module_cycles_permitted: false``).
AUTHORITY_EDGE = "tooling->integration"
FORBIDDEN_REVERSE_EDGE = "integration->tooling"
LAYERING_MODEL = REPO_ROOT / "docs/architecture/5.0.0/package-layering.json"


def __all__() -> list[str]:
    return ["AUTHORITY_EDGE", "AUTHORITY_FILE", "AUTHORITY_MODULE",
            "CANONICALISATION_CLAUSE", "DECLARED_DIVERGENCES",
            "FORBIDDEN_REVERSE_EDGE", "INDEPENDENT_FILE", "INDEPENDENT_FORBIDDEN_IMPORTS",
            "INDEPENDENT_MODULE", "INDEPENDENT_PROOF_FILE", "INDEPENDENT_PROOF_NEEDLE",
            "KNOWN_DIVERGENCE",
            "LAYERING_MODEL", "NON_READERS", "READERS", "READ_DIALECT_CLAUSE",
            "VECTOR_CLASSES", "accountable_modules", "authority", "authority_refusal_codes",
            "classification_gap", "cited", "discover", "dotted", "load", "markers_for",
            "measured_divergences", "MIN_INDEPENDENT_MARKERS", "module_path",
            "reader_modules", "verdict"]
