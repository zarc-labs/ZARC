# SPDX-License-Identifier: Apache-2.0
"""The Edition 6 interoperability ledger must not claim more than its cited code can support.

Why this file exists. `docs/governance/oaif6-interop-capability-ledger-2026-12-28.json` states, per
Edition 6 target, an evidence tier. A capability register with no gate is a document people edit
optimistically: the row that reads `SYNTHETIC_EXCHANGE` tomorrow may still cite the metadata-only
function it cited today. This test is what stops that. It re-derives both halves of every row from
real bytes -- the authority half from the pinned Edition 6 corpus, the implementation half from the
tracked Python source it cites -- and refuses any row whose tier outruns its backing.

Both halves come from outside the ledger (WP13). The authority half is read from
`contract/edition6/mappings.json` and `contract/edition6/bundle.schema.json`, whose digests are
pinned in `contract/authority.json`; the implementation half is read as text from the cited path and
walked as a call graph. Nothing here imports the module under test's *opinion* about a target: the
gate must be able to fail that module too.

The negative controls are the substance of this file, not an accessory. `test_tier_inflation_*`
rewrites a row in memory to a tier above its citation and asserts the derived ceiling rejects it, and
`test_ceiling_drops_when_the_backing_token_is_removed` deletes the encoder call from a copy of the
cited source and asserts the same row then fails. A gate that passes those two is measuring; one that
only passes the positive half is decoration.
"""
from __future__ import annotations

import ast
import json
import re
import tempfile
import unittest
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LEDGER_PATH = REPO / "docs/governance/oaif6-interop-capability-ledger-2026-12-28.json"
CONTRACT = REPO / "src/engineering/integration/oaif/contract"
AUTHORITY_PATH = REPO / "src/engineering/integration/oaif/authority.json"
CATALOGUE_PATH = CONTRACT / "edition6/mappings.json"
SCHEMA_PATH = CONTRACT / "edition6/bundle.schema.json"
CASES_PATH = CONTRACT / "edition6/cases.json"
PROJECTION_CASES_PATH = CONTRACT / "conformance/projection-cases.json"

TIER_ORDER = ("NONE", "DECLARATION", "METADATA_PROJECTION", "SYNTHETIC_EXCHANGE", "VIRTUAL_WIRE_EVIDENCE")
KINDS = ("catalogue", "scoped_subset", "zarc_register_subset", "guard", "out_of_scope")
SURFACES = ("REAL_IMPLEMENTATION", "DECLARATION_ONLY", "SYNTHETIC_EXCHANGE", "FIXTURE_ONLY",
            "ABSENT", "EXTERNAL_BLOCKED")
DIRECTIONS = ("in", "out", "both")

# A row is "resolved" when the cited code reaches a mapping-row lookup, not when it merely mentions a
# protocol. `_selector(` is the Edition 6 tuple canonicaliser and `row_for(`/`projections()` reach the
# pinned binding register, which is how ZARC's CAN FD and LIN legs obtain their row.
RESOLVES_ROW = re.compile(r"\.mapping\(|projections\(\)|bundle_mapping_rows\(|catalogue_rows\(|"
                          r"catalog_rows\(|row_for\(|_selector\(")
# An encoder is a call that turns a value into bytes; naming a struct class is not enough on its own.
ENCODER = re.compile(r"struct\.pack\(|\b\w*[A-Za-z]\w*\.pack\(|Struct\(|encode_scalar\(|pack_fields\(|\bpack\(")
# A real substrate is an OS socket reaching a kernel facility. Loopback and vcan qualify; a Python
# bytes object does not.
SUBSTRATE = re.compile(r"socket\.socket\(|sendto\(|\.bind\(|AF_CAN|SOCK_RAW|socket\.socket")
CALL_REF = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(")

#: The tier a row may claim on the strength of the Edition 6 catalogue alone. LANGUAGE.md:46 says
#: mapping acceptance confers no native protocol support, so a catalogue row can never be a projection.
CATALOGUE_CEILING = "DECLARATION"


def dotted(target) -> str:
    """`socket.AF_CAN` and `bundle.mapping` as one readable name, or "" for a computed target."""
    parts: list[str] = []
    while isinstance(target, ast.Attribute):
        parts.append(target.attr)
        target = target.value
    if isinstance(target, ast.Name):
        parts.append(target.id)
    return ".".join(reversed(parts))


def code_only(node) -> str:
    """The calls, attribute dereferences and bare names a definition actually executes.

    Its docstring is dropped and comments never enter an AST, which is the whole point. Measured
    2026-12-29 against the previous line-slicing derivation: a function whose body was `return x`
    earned VIRTUAL_WIRE_EVIDENCE -- `resolves`, `encodes` and `substrate` all true -- because its
    docstring happened to contain the literal substrings `struct.pack(`, `socket.socket(` and
    `projections()`, and a comment did the same. A ceiling that prose can satisfy is not a ceiling,
    so the derivation reads behaviour instead of narrative.
    """
    body = list(node.body)
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
            and isinstance(body[0].value.value, str):
        body = body[1:]
    parts: list[str] = []
    for statement in body:
        for sub in ast.walk(statement):
            if isinstance(sub, ast.Call):
                name = dotted(sub.func)
                # A chained target (`Struct("!I").pack(...)`) has no readable dotted base, so the
                # leaf is emitted on its own; that is what `\bpack\(` in ENCODER is there to catch.
                leaf = getattr(sub.func, "attr", None) or getattr(sub.func, "id", None)
                if name:
                    parts.append(name + "(")
                if leaf and not name.endswith(leaf):
                    parts.append(leaf + "(")
            elif isinstance(sub, ast.Attribute):
                parts.append((dotted(sub) or sub.attr) + " ")
            elif isinstance(sub, ast.Name):
                parts.append(sub.id + " ")
    return "\n".join(parts)


def definitions(text: str) -> dict[str, list]:
    """Every function, method-bearing class and coroutine in a module, keyed by name."""
    out: dict[str, list] = {}
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return out
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.setdefault(node.name, []).append(node)
    return out


def declaration_lines(text: str) -> dict[str, list[int]]:
    """The line each name is declared on, so a `path:line` citation can be verified exactly."""
    return {name: [node.lineno for node in nodes] for name, nodes in definitions(text).items()}


def reachable(text: str, symbol: str, depth: int = 4) -> str:
    """The cited body plus everything it can reach inside the same file, to a bounded depth.

    Depth-bounded rather than whole-file, because a row must be backed by *its own* entrypoint: the
    metadata-only `reverse_lookup` sits in the same module as the encoding `project`, and grading the
    file instead of the symbol would let the weaker row borrow the stronger one's evidence. A class
    contributes its own method bodies, since that is where an adapter earns its encoder.
    """
    blocks = definitions(text)
    if symbol not in blocks:
        return ""
    seen: set[str] = set()
    frontier = [symbol]
    parts: list[str] = []
    for _ in range(depth):
        callers: list[str] = []
        for name in frontier:
            if name in seen:
                continue
            seen.add(name)
            for node in blocks.get(name, []):
                bodies = ([code_only(node)] if not isinstance(node, ast.ClassDef)
                          else [code_only(m) for m in node.body
                                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))])
                for corpus in bodies:
                    parts.append(corpus)
                    callers += CALL_REF.findall(corpus)
        frontier = [c for c in callers if c in blocks and c not in seen]
        if not frontier:
            break
    return "\n".join(parts)


def derived_ceiling(row: dict, repo: Path = REPO) -> tuple[str, dict[str, bool]]:
    """The highest tier the row's own citation can support, with the three predicates that earned it.

    `repo` is a parameter so a negative control can grade a row against a modified copy of the source
    tree without editing a tracked file.
    """
    implementation = row.get("implementation")
    flags = {"resolves": False, "encodes": False, "substrate": False}
    if not implementation:
        return "DECLARATION" if row["kind"] == "catalogue" else "NONE", flags
    source = repo / implementation["path"]
    if not source.is_file():
        return "NONE", flags
    text = source.read_text(encoding="utf-8")
    body = reachable(text, implementation["symbol"])
    if not body:
        return "NONE", flags
    flags["resolves"] = bool(RESOLVES_ROW.search(body))
    flags["encodes"] = bool(ENCODER.search(body))
    flags["substrate"] = bool(SUBSTRATE.search(body))
    if not flags["resolves"]:
        return "DECLARATION", flags
    if flags["substrate"] and flags["encodes"]:
        return "VIRTUAL_WIRE_EVIDENCE", flags
    if flags["encodes"]:
        return "SYNTHETIC_EXCHANGE", flags
    return "METADATA_PROJECTION", flags


def rank(tier: str) -> int:
    return TIER_ORDER.index(tier)


def validate(record: dict, catalogue: dict, cases: set, projection_cases: set,
            targets: list, repo: Path = REPO) -> list[str]:
    """Every cross-check between the ledger and reality. Returns findings; empty means the ledger holds."""
    findings: list[str] = []
    rows = record["rows"]
    seen_ids: set[str] = set()
    for row in rows:
        rid = row.get("id", "<missing id>")
        if rid in seen_ids:
            findings.append(f"{rid}: duplicate row id")
        seen_ids.add(rid)
        for field in ("id", "kind", "target", "edition", "selector", "direction", "semantics_claimed",
                      "unit_convention", "required_preservation", "permitted_loss", "evidence_tier",
                      "binding_surface", "reference_cases", "scope_limitation", "external_owner"):
            if field not in row:
                findings.append(f"{rid}: missing required column {field}")
        if row.get("kind") not in KINDS:
            findings.append(f"{rid}: kind {row.get('kind')!r} is not one of {list(KINDS)}")
        if row.get("evidence_tier") not in TIER_ORDER:
            findings.append(f"{rid}: evidence_tier {row.get('evidence_tier')!r} is not a defined tier")
            continue
        if row.get("binding_surface") not in SURFACES:
            findings.append(f"{rid}: binding_surface {row.get('binding_surface')!r} is not a defined grade")
        if row.get("direction") not in DIRECTIONS:
            findings.append(f"{rid}: direction {row.get('direction')!r} is not in, out or both")
        if not row.get("external_owner", "").strip():
            findings.append(f"{rid}: a row that is not implemented must name who owns the missing part")
        if not row.get("scope_limitation", "").strip():
            findings.append(f"{rid}: every row must state its own scope limitation")

        # --- the authority half, re-derived from the pinned corpus (WP13) ----------------------
        if row["kind"] == "catalogue":
            key = (row["target"], row["edition"], row["selector"])
            authority = catalogue.get(key)
            if authority is None:
                findings.append(f"{rid}: the pinned Edition 6 catalogue carries no row for {key}")
            else:
                for field in ("member", "datatype", "unit", "meaning"):
                    if row.get(field) != authority[field]:
                        findings.append(f"{rid}: {field} {row.get(field)!r} but the pinned catalogue row "
                                        f"declares {authority[field]!r}")
                if sorted(row.get("permitted_loss", [])) != sorted(authority["loss"]):
                    findings.append(f"{rid}: permitted_loss {row.get('permitted_loss')} but the pinned "
                                    f"catalogue row declares loss {authority['loss']}")
                if sorted(row.get("required_preservation", [])) != sorted(authority["mandatory"]):
                    findings.append(f"{rid}: required_preservation {row.get('required_preservation')} but "
                                    f"the pinned catalogue row declares mandatory {authority['mandatory']}")
                if row.get("permitted_loss") and not authority["loss"]:
                    findings.append(f"{rid}: claims a loss the catalogue does not declare")
            if rank(row["evidence_tier"]) > rank(CATALOGUE_CEILING):
                findings.append(
                    f"{rid}: a catalogue row claims {row['evidence_tier']} but LANGUAGE.md:46 says mapping "
                    f"acceptance confers no native protocol support, which caps the catalogue at "
                    f"{CATALOGUE_CEILING}")

        # --- the implementation half, re-derived from tracked source ---------------------------
        ceiling, flags = derived_ceiling(row, repo)
        if rank(row["evidence_tier"]) > rank(ceiling):
            findings.append(
                f"{rid}: claims {row['evidence_tier']} but its citation "
                f"{(row.get('implementation') or {}).get('path', '<no citation>')}"
                f":{(row.get('implementation') or {}).get('line', '-')} "
                f"supports at most {ceiling} (resolves_row={flags['resolves']}, "
                f"encodes={flags['encodes']}, crosses_substrate={flags['substrate']})")
        implementation = row.get("implementation")
        if implementation:
            if not implementation["path"].startswith("src/"):
                findings.append(f"{rid}: cites {implementation['path']!r} as backing, but only shipped "
                                f"code under src/ can support a tier -- a test fixture proves the gate, "
                                f"not the capability")
            path = repo / implementation["path"]
            if not path.is_file():
                findings.append(f"{rid}: cited path does not exist: {implementation['path']}")
            else:
                # The citation must land on the declaration itself, not merely on a line that happens
                # to contain the name. The old substring test let a row cite a call site or an
                # unrelated function's argument list and still be treated as backing its tier.
                text = path.read_text(encoding="utf-8")
                lines = text.split("\n")
                declared = declaration_lines(text).get(implementation["symbol"], [])
                if not 1 <= implementation["line"] <= len(lines):
                    findings.append(f"{rid}: cited line {implementation['line']} is outside "
                                    f"{implementation['path']} ({len(lines)} lines)")
                elif implementation["line"] not in declared:
                    where = (f"it is declared at {declared}" if declared else
                             "it is not declared as a function, method or class anywhere in the file")
                    findings.append(f"{rid}: line {implementation['line']} of "
                                    f"{implementation['path']} does not declare "
                                    f"{implementation['symbol']!r} ({where}), it reads "
                                    f"{lines[implementation['line'] - 1].strip()!r}")
        elif rank(row["evidence_tier"]) > rank("DECLARATION"):
            findings.append(f"{rid}: tier {row['evidence_tier']} with no implementation citation to support it")
        if row["binding_surface"] == "REAL_IMPLEMENTATION" and rank(row["evidence_tier"]) < rank("METADATA_PROJECTION"):
            findings.append(f"{rid}: binding_surface REAL_IMPLEMENTATION cannot sit on tier "
                            f"{row['evidence_tier']}; resolving no row means implementing nothing")
        if row["binding_surface"] in ("ABSENT", "EXTERNAL_BLOCKED") and implementation:
            findings.append(f"{rid}: binding_surface {row['binding_surface']} contradicts its own citation")

        # --- referenced cases must actually exist in the pinned case corpus -------------------
        for case in row.get("reference_cases", []):
            if case.startswith("PROJECTION-"):
                if case not in projection_cases:
                    findings.append(f"{rid}: references {case}, which conformance/projection-cases.json does not carry")
            elif case in cases:
                continue
            else:
                findings.append(f"{rid}: references {case}, which edition6/cases.json does not carry")

        # --- truthful fail-closed tokens -------------------------------------------------------
        if rank(row["evidence_tier"]) >= rank("METADATA_PROJECTION") and row["kind"] != "catalogue":
            if not re.search(r"NOT RUN|not run|NOT_ESTABLISHED|no |never|NOT ",
                             row["scope_limitation"], re.IGNORECASE):
                findings.append(f"{rid}: a projection row must state what it does not establish")

    # --- coverage: every Edition 6 target is ledgered exactly once at catalogue kind ----------
    ledgered = [row["target"] for row in rows if row["kind"] == "catalogue"]
    counted = Counter(ledgered)
    missing = [t for t in targets if counted[t] == 0]
    if missing:
        findings.append(f"targets declared by the Edition 6 catalogue but not ledgered: {missing}")
    extra = sorted(set(ledgered) - set(targets))
    if extra:
        findings.append(f"ledgered catalogue targets absent from the Edition 6 schema vocabulary: {extra}")
    duplicated = sorted(t for t, n in counted.items() if n > 1)
    if duplicated:
        findings.append(f"targets with more than one catalogue ledger row: {duplicated}")

    # --- the summary block must agree with the rows, not with whoever edited them -------------
    summary = record["summary"]
    derived_tiers = dict(Counter(row["evidence_tier"] for row in rows))
    if summary["by_evidence_tier"] != derived_tiers:
        findings.append(f"summary.by_evidence_tier {summary['by_evidence_tier']} disagrees with the rows "
                        f"{derived_tiers}")
    derived_surfaces = dict(Counter(row["binding_surface"] for row in rows))
    if summary["by_binding_surface"] != derived_surfaces:
        findings.append(f"summary.by_binding_surface {summary['by_binding_surface']} disagrees with the "
                        f"rows {derived_surfaces}")
    derived_kinds = dict(Counter(row["kind"] for row in rows))
    for kind, count in derived_kinds.items():
        if summary.get(f"{kind}_rows") != count:
            findings.append(f"summary.{kind}_rows {summary.get(f'{kind}_rows')} disagrees with {count} rows")
    if summary["rows_total"] != len(rows):
        findings.append(f"summary.rows_total {summary['rows_total']} disagrees with {len(rows)} rows")
    return findings


class Edition6InteropLedgerTest(unittest.TestCase):
    """The ledger is a claim about code; this class checks it against the code."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.record = json.loads(LEDGER_PATH.read_text(encoding="utf-8"))
        cls.catalogue_document = json.loads(CATALOGUE_PATH.read_text(encoding="utf-8"))
        cls.catalogue = {(r["target"], r["edition"], r["selector"]): r
                         for r in cls.catalogue_document["mapping"]}
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        cls.targets = list(cls.schema["$defs"]["mapping"]["properties"]["target"]["enum"])
        cls.cases = {c["id"] for c in json.loads(CASES_PATH.read_text(encoding="utf-8"))}
        cls.projection_cases = {c["id"] for c in
                                json.loads(PROJECTION_CASES_PATH.read_text(encoding="utf-8"))["cases"]}

    # ---- positive controls: the corpus is the corpus I measured, not the one the brief quoted --
    def test_pinned_authority_reproduces(self) -> None:
        """A stale digest pin here would make every derived expectation below meaningless."""
        row = json.loads(AUTHORITY_PATH.read_text(encoding="utf-8"))["files"]["edition6/mappings.json"]
        raw = CATALOGUE_PATH.read_bytes()
        import hashlib
        self.assertEqual(len(raw), row["bytes"], "mappings.json byte count drifted from the pin")
        self.assertEqual(hashlib.sha256(raw).hexdigest(), row["sha256"],
                         "mappings.json no longer hashes to the pinned digest")
        self.assertEqual(self.catalogue_document["format"], "oaif/6.0.0")
        self.assertEqual(self.catalogue_document["contract"]["id"], "org.example.mappings")

    def test_catalogue_targets_equal_the_schema_vocabulary(self) -> None:
        """The schema enum is the normative target list; the catalogue must cover it completely."""
        self.assertEqual(sorted({key[0] for key in self.catalogue}), sorted(self.targets),
                         "the Edition 6 catalogue and its own bundle schema disagree about the targets")
        self.assertEqual(len(self.catalogue), len(self.targets),
                         "two catalogue rows collapsed onto one target/edition/selector tuple")

    def test_every_catalogue_row_has_a_declared_loss_and_mandatory_set(self) -> None:
        """LANGUAGE.md:46 demands the mandatory loss marker; an empty set here is a missing obligation."""
        for key, row in self.catalogue.items():
            self.assertTrue(row["mandatory"], f"{key} declares no mandatory obligation")
            self.assertTrue(row["loss"], f"{key} declares no loss, yet README.md:19 admits no loss-free projection")
            self.assertFalse(set(row["mandatory"]) & set(row["loss"]),
                             f"{key}: mandatory and loss intersect, which LANGUAGE.md:40 refuses admission for")

    # ---- the gate itself -------------------------------------------------------------------
    def test_ledger_is_wellformed_and_agrees_with_reality(self) -> None:
        findings = validate(self.record, self.catalogue, self.cases, self.projection_cases, self.targets)
        self.assertEqual(findings, [], "the interoperability ledger does not reproduce:\n"
                         + "\n".join(f"  - {f}" for f in findings))

    def test_no_row_borrows_a_protocol_name_as_evidence(self) -> None:
        """A grep hit is not a binding: every above-declaration row must resolve a mapping row."""
        for row in self.record["rows"]:
            if rank(row["evidence_tier"]) > rank("DECLARATION"):
                self.assertTrue(row.get("implementation"),
                                f"{row['id']}: tier {row['evidence_tier']} with nothing cited")
                ceiling, flags = derived_ceiling(row)
                self.assertTrue(flags["resolves"],
                                f"{row['id']}: cites {row['implementation']['path']}:"
                                f"{row['implementation']['symbol']} which never resolves an Edition 6 "
                                "mapping row, so it cannot evidence a projection")
                self.assertGreaterEqual(rank(ceiling), rank(row["evidence_tier"]),
                                        f"{row['id']}: tier above its derived ceiling {ceiling}")

    def test_unsupported_tiers_dominates_and_is_honest(self) -> None:
        """The mandate grades an accurate UNSUPPORTED above a fabricated implementation."""
        tiers = Counter(row["evidence_tier"] for row in self.record["rows"])
        self.assertGreaterEqual(tiers["DECLARATION"] + tiers["NONE"], tiers["SYNTHETIC_EXCHANGE"]
                                + tiers["VIRTUAL_WIRE_EVIDENCE"] + tiers["METADATA_PROJECTION"],
                                "the ledger is more optimistic than the six targets with real projectors")
        self.assertLessEqual(tiers["VIRTUAL_WIRE_EVIDENCE"], 3,
                             "virtual-wire rows must stay rare enough to read individually")

    def test_only_two_targets_admit_an_inverse(self) -> None:
        """LANGUAGE.md:46: only an unambiguous Vehicle.Speed entry admits a reverse lookup.

        The rule binds ledgered projection rows. Guard and out-of-scope rows carry wildcard targets and
        selectors because they describe a refusal policy or an exclusion, not a leg anyone can request.
        """
        projected = ("catalogue", "scoped_subset", "zarc_register_subset")
        reverse = {row["target"] for row in self.record["rows"]
                   if row["kind"] in projected and row["direction"] in ("both", "in")}
        # Measured 2026-12-29: exactly VSS and KUKSA. The predicate used to be `reverse <= {...}`,
        # which is true of the empty set, so deleting every inverse row would have passed. Equality
        # makes the removal as loud as the addition.
        self.assertEqual(reverse, {"VSS", "KUKSA"},
                         f"targets claiming an inverse: {reverse}; LANGUAGE.md:46 admits exactly two")
        for row in self.record["rows"]:
            if row["kind"] in projected and row["direction"] in ("both", "in"):
                self.assertEqual(row["selector"], "Vehicle.Speed",
                                 f"{row['id']}: direction {row['direction']} on selector "
                                 f"{row['selector']!r} is not an admitted reverse lookup")

    def test_catalogue_rows_never_claim_physical_semantics_for_placeholder_members(self) -> None:
        """The catalogue's six kind-placeholder members carry meaning 'sample'; a row may not upgrade that."""
        for row in self.record["rows"]:
            if row["kind"] != "catalogue":
                continue
            authority = self.catalogue[(row["target"], row["edition"], row["selector"])]
            if authority["meaning"] == "sample":
                self.assertNotIn("km/h", row["unit_convention"],
                                 f"{row['id']}: the catalogue row is a placeholder with unit "
                                 f"{authority['unit']!r}, so no real unit convention may be claimed")
                self.assertNotIn("vehicle-ground-speed", row["semantics_claimed"],
                                 f"{row['id']}: placeholder row claims a physical quantity")

    def test_no_row_claims_an_evidence_level_or_a_native_protocol(self) -> None:
        """README.md:44 awards no level, and LANGUAGE.md:46 confers no native support."""
        pattern = re.compile(r"\bL[1-4]\s+(?:achieved|met|satisfied|awarded|earned)\b|native "
                             r"(?:protocol )?(?:support|implementation) (?:confirmed|established|achieved)")
        for row in self.record["rows"]:
            blob = " ".join(str(row.get(k, "")) for k in ("semantics_claimed", "scope_limitation"))
            self.assertIsNone(pattern.search(blob), f"{row['id']}: claims a level or native support")

    def test_projection_rows_declare_unmet_obligations_in_fail_closed_tokens(self) -> None:
        """Nothing may quietly report success where delivery was never exercised.

        Repaired 2026-12-29 (deep review): the predicate used to be two `assertIn` calls over
        `LEDGER_PATH.read_text()`, which a header note or a `tier_note` would satisfy while every row
        lost its own disclaimer. The token must now live in a row, and the row count is pinned to what
        the file carries today -- measured at `d819f118e` as the four ids below. Recording the count is
        deliberate: deleting a disclaimer is the edit this assertion exists to catch.
        """
        text = LEDGER_PATH.read_text(encoding="utf-8")
        self.assertIn("NOT RUN", text, "the ledger carries no fail-closed NOT RUN token at all")
        self.assertIn("NOT_ESTABLISHED", text)
        carrying = sorted(row["id"] for row in self.record["rows"]
                          if "NOT RUN" in json.dumps(row) or "NOT_ESTABLISHED" in json.dumps(row))
        self.assertEqual(carrying, ["E6I-S-KUKSA-FWD", "E6I-S-VSS-FWD", "E6I-S-VSS-INV",
                                    "E6I-X-UPSTREAM-BENCH"],
                         "the fail-closed tokens no longer sit in the rows that earned a tier; "
                         "a disclaimer moved into prose the gate cannot attribute")

    def test_derived_assets_the_ledger_depends_on_are_current(self) -> None:
        """The ledger cites paths that other gates rewrite; a stale citation must fail here first."""
        for row in self.record["rows"]:
            implementation = row.get("implementation")
            if not implementation:
                continue
            path = REPO / implementation["path"]
            self.assertTrue(path.is_file(), f"{row['id']}: {implementation['path']} is gone")
            self.assertTrue(re.match(r"^src/(engineering|runtime|website)/", implementation["path"]),
                            f"{row['id']}: implementation must sit under src/, not tests or docs")

    # ---- negative controls: prove the gate actually goes red ---------------------------------
    def _copy(self, mutate) -> dict:
        record = json.loads(json.dumps(self.record))
        mutate(record)
        return record

    def test_tier_inflation_without_backing_code_goes_red(self) -> None:
        """The point of the whole file: upgrade a row, and the gate must refuse it."""
        def bump(record: dict) -> None:
            for row in record["rows"]:
                if row["id"] == "E6I-S-VSS-INV":          # metadata-only inverse: no encoder cited
                    row["evidence_tier"] = "VIRTUAL_WIRE_EVIDENCE"
        findings = validate(self._copy(bump), self.catalogue, self.cases, self.projection_cases, self.targets)
        self.assertTrue(any("E6I-S-VSS-INV" in f and "supports at most" in f for f in findings),
                        f"tier inflation was not caught: {findings}")

    def test_catalogue_row_inflation_goes_red(self) -> None:
        """Even a correctly cited catalogue row may not exceed the ceiling LANGUAGE.md:46 sets."""
        def bump(record: dict) -> None:
            for row in record["rows"]:
                if row["id"] == "E6I-24-DBC":
                    row["evidence_tier"] = "METADATA_PROJECTION"
                    row["implementation"] = {"path": "src/engineering/platform/native_signal_generation.py",
                                             "line": 1, "symbol": ""}
        findings = validate(self._copy(bump), self.catalogue, self.cases, self.projection_cases, self.targets)
        self.assertTrue(any("E6I-24-DBC" in f and "no native protocol support" in f for f in findings),
                        f"catalogue inflation was not caught: {findings}")

    def test_fabricated_citation_goes_red(self) -> None:
        """A row pointing at a function that never resolves a mapping row must not earn a tier.

        Repaired 2026-12-29 (deep review): this control used to assert only `assertTrue(findings)`.
        The forged row trips several unrelated predicates at once -- the summary tallies disagree the
        moment a tier moves -- so the old assertion stayed green even with every citation predicate
        deleted. It now names the two findings that only a citation check can produce, and it states
        its own positive control, so a mutation that silences them is caught here rather than praised.
        """
        def forge(record: dict) -> None:
            for row in record["rows"]:
                if row["id"] == "E6I-05-DDS":
                    row["evidence_tier"] = "SYNTHETIC_EXCHANGE"
                    row["binding_surface"] = "REAL_IMPLEMENTATION"
                    row["implementation"] = {"path": "src/engineering/simulation/communication_dds.py",
                                             "line": 1, "symbol": "_unused"}

        self.assertEqual([f for f in validate(self.record, self.catalogue, self.cases,
                                             self.projection_cases, self.targets)
                          if "E6I-05-DDS" in f], [],
                         "the unmutated ledger already reports E6I-05-DDS, so the control below proves nothing")
        findings = validate(self._copy(forge), self.catalogue, self.cases,
                            self.projection_cases, self.targets)
        ceiling = [f for f in findings if "E6I-05-DDS" in f and "supports at most" in f]
        declaration = [f for f in findings if "E6I-05-DDS" in f and "does not declare" in f]
        self.assertEqual(len(ceiling), 1, f"the ceiling predicate did not name the forged row: {findings}")
        self.assertIn("resolves_row=False", ceiling[0],
                      "the finding must be earned by the resolution predicate, not by a summary tally")
        self.assertEqual(len(declaration), 1,
                         f"the citation line/symbol predicate did not name the forged row: {findings}")

    def test_ceiling_drops_when_the_backing_token_is_removed(self) -> None:
        """Delete the encoding calls from a mirror of the cited source and the same row must fail.

        This is the control that shows the gate reads code rather than reciting the ledger: the row's
        text is untouched, only its backing changes, and the tier becomes unsupported. The mirror lives
        in a temporary directory, so no tracked file is rewritten by a test run. The scrub is driven by
        the ENCODER pattern itself rather than by a hard-coded function name, because `project` reaches
        more than one encoder (`pack_fields` and `bundle.encode_scalar`) and a single-name rewrite would
        silently stop proving anything the day the code changes.
        """
        row = next(r for r in self.record["rows"] if r["id"] == "E6I-S-CAN-FWD")
        rel = Path(row["implementation"]["path"])
        original = (REPO / rel).read_text(encoding="utf-8")
        stripped = ENCODER.sub("removed_encoder(", original)
        self.assertNotEqual(stripped, original, "the positive control failed: no encoder token to remove")
        self.assertEqual(derived_ceiling(row)[0], "SYNTHETIC_EXCHANGE")
        with tempfile.TemporaryDirectory() as tmp:
            mirror = Path(tmp)
            cited = mirror / rel
            cited.parent.mkdir(parents=True, exist_ok=True)
            cited.write_text(stripped, encoding="utf-8")
            ceiling, flags = derived_ceiling(row, mirror)
            self.assertFalse(flags["encodes"], f"encoder predicate still fired after removal: {flags}")
            self.assertLess(rank(ceiling), rank("SYNTHETIC_EXCHANGE"),
                            f"removing the encoders still yielded {ceiling} with {flags}")
            self.assertTrue(flags["resolves"],
                            "the scrub also removed the row-resolution evidence, so the control below "
                            "would not isolate the encoder predicate")
            cited.write_text(original, encoding="utf-8")
            self.assertEqual(derived_ceiling(row, mirror)[0], "SYNTHETIC_EXCHANGE",
                             "the ceiling did not return once the encoders were restored")

    def test_reference_case_that_does_not_exist_goes_red(self) -> None:
        """A row may not cite a conformance case the pinned corpus never published."""
        def invent(record: dict) -> None:
            for row in record["rows"]:
                if row["id"] == "E6I-01-SOME-IP":
                    row["reference_cases"] = ["MAP-ALL", "MAP-01-edition", "MAP-01-loss",
                                              "MAP-99-edition", "MAP-01-selector"]
        findings = validate(self._copy(invent), self.catalogue, self.cases, self.projection_cases, self.targets)
        self.assertTrue(any("MAP-99-edition" in f for f in findings), f"phantom case not caught: {findings}")

    def test_stale_summary_goes_red(self) -> None:
        """Add a row without editing the counts and the summary must contradict the rows."""
        def add(record: dict) -> None:
            record["rows"].append(json.loads(json.dumps(
                next(r for r in record["rows"] if r["id"] == "E6I-01-SOME-IP"))))
            record["rows"][-1]["id"] = "E6I-DUP-CONTROL"
            record["rows"][-1]["target"] = "KUKSA-DUPLICATE-CONTROL"
        findings = validate(self._copy(add), self.catalogue, self.cases, self.projection_cases, self.targets)
        self.assertTrue(any("summary" in f for f in findings), f"stale summary not caught: {findings}")

    def test_wrong_unit_or_meaning_against_the_pinned_row_goes_red(self) -> None:
        """The authority half is checked too: an edited semantic must contradict the catalogue."""
        def drift(record: dict) -> None:
            for row in record["rows"]:
                if row["id"] == "E6I-10-VSS":
                    row["required_preservation"] = ["meaning"]      # catalogue says mandatory [meaning]
                    row["permitted_loss"] = ["nothing"]             # catalogue says [authorization]
        findings = validate(self._copy(drift), self.catalogue, self.cases, self.projection_cases, self.targets)
        self.assertTrue(any("E6I-10-VSS" in f and "permitted_loss" in f for f in findings),
                        f"semantic drift not caught: {findings}")

    def test_positive_control_the_validator_can_pass(self) -> None:
        """Without this, every red above could be a red that nothing ever avoids."""
        self.assertEqual(validate(self.record, self.catalogue, self.cases, self.projection_cases,
                                   self.targets), [],
                         "the unmutated ledger must validate clean before any negative control means anything")


class ProseIsNotBackingTest(unittest.TestCase):
    """Grade the derivation itself against a corpus whose tokens are narrative, not behaviour.

    Before 2026-12-29 the ceiling read a text slice of the cited file, so a body of `return x` earned
    VIRTUAL_WIRE_EVIDENCE from a docstring naming `struct.pack(`, `socket.socket(` and `projections()`
    (reproduced in `C:/workspace/zonal-lab/deepreview-2026-12-29/probe-f51.py`). The fixture this class
    loads is that exploit kept in the tree: three bodies that describe encoding, binding and row
    resolution, and one that does them. The class is only worth having because of the fourth body --
    if all four graded DECLARATION the predicate would be blind rather than strict, which is the failure
    mode this whole repair is about.

    What turns these red: restoring a text-slice `reachable()` (the three prose bodies then report
    VIRTUAL_WIRE_EVIDENCE with every flag set), or narrowing `code_only()` until `real_encoder` loses one.
    """

    FIXTURE = "tests/fixtures/interop/prose_only_backing.py"
    PROSE = ("docstring_only_encoder", "comment_only_encoder", "loopback_shaped_argument")

    @classmethod
    def setUpClass(cls) -> None:
        cls.record = json.loads(LEDGER_PATH.read_text(encoding="utf-8"))
        cls.catalogue_document = json.loads(CATALOGUE_PATH.read_text(encoding="utf-8"))
        cls.catalogue = {(r["target"], r["edition"], r["selector"]): r
                         for r in cls.catalogue_document["mapping"]}
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        cls.targets = list(cls.schema["$defs"]["mapping"]["properties"]["target"]["enum"])
        cls.cases = {c["id"] for c in json.loads(CASES_PATH.read_text(encoding="utf-8"))}
        cls.projection_cases = {c["id"] for c in
                                json.loads(PROJECTION_CASES_PATH.read_text(encoding="utf-8"))["cases"]}

    def _row(self, symbol: str) -> dict:
        return {"kind": "scoped_subset", "id": "CONTROL-CORPUS", "evidence_tier": "VIRTUAL_WIRE_EVIDENCE",
                "implementation": {"path": self.FIXTURE, "symbol": symbol}}

    def test_narrative_backing_earns_no_ceiling_above_declaration(self) -> None:
        for symbol in self.PROSE:
            ceiling, flags = derived_ceiling(self._row(symbol))
            self.assertEqual(ceiling, "DECLARATION", f"{symbol} graded {ceiling} from prose with {flags}")
            self.assertEqual(sorted(k for k, v in flags.items() if v), [],
                             f"{symbol} set {sorted(k for k, v in flags.items() if v)} from a "
                             f"docstring, comment or string literal rather than from a call")

    def test_the_executing_body_is_still_credited(self) -> None:
        """Anti-blindness control: the predicate must not have been switched off wholesale."""
        ceiling, flags = derived_ceiling(self._row("real_encoder"))
        self.assertEqual(ceiling, "VIRTUAL_WIRE_EVIDENCE", f"real code graded {ceiling} with {flags}")
        self.assertEqual(sorted(k for k, v in flags.items() if v), ["encodes", "resolves", "substrate"])

    def test_no_ledger_row_cites_a_test_fixture_as_backing(self) -> None:
        citing = [row["id"] for row in self.record["rows"]
                  if (row.get("implementation") or {}).get("path", "").startswith("tests/")]
        self.assertEqual(citing, [], f"ledger rows backed by fixtures instead of shipped code: {citing}")

    def test_repointing_a_real_row_at_the_fixture_goes_red(self) -> None:
        """The rule is enforced by the validator, not just observed by the census above."""
        def repoint(record: dict) -> None:
            for row in record["rows"]:
                if row["id"] == "E6I-S-CAN-VIRTUAL":
                    row["implementation"] = {"path": self.FIXTURE, "line": 33, "symbol": "real_encoder"}

        copy = json.loads(json.dumps(self.record))
        repoint(copy)
        findings = validate(copy, self.catalogue, self.cases, self.projection_cases, self.targets)
        hits = [f for f in findings if "E6I-S-CAN-VIRTUAL" in f and "only shipped code under src/" in f]
        self.assertEqual(len(hits), 1, f"the fixture citation was not refused by name: {findings}")
        self.assertEqual([f for f in findings if "E6I-S-CAN-VIRTUAL" in f], hits,
                         "the repointed row should trip only the fixture rule; any other finding here "
                         "means the control below does not isolate it")


class Edition6InteropRefusalSurfaceTest(unittest.TestCase):
    """The refusal half of the capability: an unsupported mapping must say what is missing."""

    @classmethod
    def setUpClass(cls) -> None:
        from engineering.integration.oaif import edition6_interop_ledger as surface
        cls.surface = surface

    def test_catalogue_only_targets_refuse_and_name_the_missing_authority(self) -> None:
        for target, edition, selector in (("DDS", "OMG DDS 1.4", "/vehicle/speed"),
                                          ("MQTT", "5.0", "vehicle/speed"),
                                          ("DBC", "OAIF DBC subset 1", "291:0:16"),
                                          ("GraphQL", "October 2021", "Speed"),
                                          ("OPC UA", "1.05", "ns=1;i=2")):
            with self.subTest(target=target):
                with self.assertRaises(self.surface.InteropRefusal) as caught:
                    self.surface.require_admitted(target, edition, selector)
                message = str(caught.exception)
                self.assertIn("INTEROP_UNSUPPORTED", message)
                self.assertIn("no native protocol support", message,
                              "the refusal must cite the rule it is holding, not just decline")
                self.assertIn("Missing authority", message)
                self.assertNotIn("Traceback", message)

    def test_unknown_tuples_refuse_before_any_projection_is_attempted(self) -> None:
        with self.assertRaises(self.surface.InteropRefusal) as caught:
            self.surface.require_admitted("Modbus", "1.0", "1")
        self.assertIn("MAPPING_ROW_ABSENT", str(caught.exception))

    def test_inverse_requests_refuse_except_for_the_speed_leaf(self) -> None:
        """LANGUAGE.md:46 -- all inverse requests but an unambiguous Vehicle.Speed must refuse."""
        for target, edition, selector in (("CAN FD", "ISO 11898-1:2015", "291:0:16"),
                                          ("uProtocol", "1.0", "//example/1/1/8001"),
                                          ("SOME/IP", "AUTOSAR R23-11", "1234:0001")):
            with self.subTest(target=target):
                with self.assertRaises(self.surface.InteropRefusal) as caught:
                    self.surface.require_admitted(target, edition, selector, direction="in")
                self.assertIn("INVERSE_REFUSED", str(caught.exception))
        for target, edition in (("VSS", "4.0"), ("KUKSA", "VAL v1")):
            row = self.surface.require_admitted(target, edition, "Vehicle.Speed", direction="in")
            self.assertEqual(row["evidence_tier"], "METADATA_PROJECTION",
                             f"{target}: the admitted inverse must stay a metadata lookup")

    def test_supported_subsets_resolve_and_state_their_ceiling(self) -> None:
        for target, edition, selector, direction, tier in (
                ("VSS", "4.0", "Vehicle.Speed", "out", "SYNTHETIC_EXCHANGE"),
                ("KUKSA", "VAL v1", "Vehicle.Speed", "out", "SYNTHETIC_EXCHANGE"),
                ("uProtocol", "1.0", "//example/1/1/8001", "out", "SYNTHETIC_EXCHANGE"),
                ("CAN", "OAIF CAN subset 1", "293:0:16", "out", "VIRTUAL_WIRE_EVIDENCE"),
                ("CAN FD", "ISO 11898-1:2015", "291:0:16", "out", "VIRTUAL_WIRE_EVIDENCE"),
                ("SOME/IP", "AUTOSAR R23-11", "1234:0001", "out", "VIRTUAL_WIRE_EVIDENCE")):
            with self.subTest(target=target):
                row = self.surface.require_admitted(target, edition, selector, direction=direction)
                self.assertEqual(row["evidence_tier"], tier)
                self.assertTrue(row["scope_limitation"], f"{row['id']}: a row needs its own limitation")

    def test_mandatory_loss_intersection_refuses_naming_the_obligation(self) -> None:
        row = {"target": "VSS", "edition": "4.0", "selector": "Vehicle.Speed",
               "mandatory": ["authorization"], "loss": ["authorization"]}
        with self.assertRaises(self.surface.InteropRefusal) as caught:
            self.surface.assert_no_mandatory_loss(row, "VSS 4.0 Vehicle.Speed")
        self.assertIn("MANDATORY_LOSS", str(caught.exception))
        self.assertIn("silently remove an obligation", str(caught.exception))

    def test_unnamed_type_refuses_at_the_boundary_naming_the_missing_declaration(self) -> None:
        contract = {"types": [{"name": "Zone", "kind": "enum", "bits": 8, "symbols": []}]}
        resolved = self.surface.resolve_named_type(contract, "@Zone", where="test")
        self.assertEqual(resolved["name"], "Zone")
        with self.assertRaises(self.surface.InteropRefusal) as caught:
            self.surface.resolve_named_type(contract, "@Vitals", where="test")
        self.assertIn("TYPE_UNRESOLVED", str(caught.exception))
        self.assertIn("LANGUAGE.md:26", str(caught.exception),
                      "named-type resolution must cite the local-resolution rule it enforces")
        for primitive in ("float32", "uint16", "bool"):
            self.assertEqual(self.surface.resolve_named_type(contract, primitive)["primitive"], primitive)
        with self.assertRaises(self.surface.InteropRefusal):
            self.surface.resolve_named_type(contract, "decimal128", where="test")

    def test_duplicate_named_type_refuses(self) -> None:
        contract = {"types": [{"name": "Zone", "kind": "enum"}, {"name": "Zone", "kind": "record"}]}
        with self.assertRaises(self.surface.InteropRefusal) as caught:
            self.surface.resolve_named_type(contract, "@Zone", where="test")
        self.assertIn("TYPE_DUPLICATE", str(caught.exception))

    def test_unit_and_meaning_must_survive_or_the_projection_refuses(self) -> None:
        catalogue = self.surface.catalogue_rows()
        row = catalogue[("VSS", "4.0", "Vehicle.Speed")]
        member = {"unit": "km/h", "meaning": "vehicle-ground-speed", "type": "float32",
                  "quality": ["valid", "stale"], "range": None}
        report = self.surface.preserve_declaration({}, row, member, value=42.25, quality="valid")
        self.assertTrue(report["unit_preserved"] and report["meaning_preserved"])
        self.assertEqual(report["native_protocol_support"], "NOT_CONFERRED")
        self.assertEqual(report["delivery"], "NOT RUN")
        for field, bad, token in (("unit", {"unit": "m/s"}, "UNIT_NOT_PRESERVED"),
                                  ("meaning", {"meaning": "wheel-speed"}, "MEANING_NOT_PRESERVED")):
            with self.subTest(field=field):
                poisoned = dict(member, **bad)
                with self.assertRaises(self.surface.InteropRefusal) as caught:
                    self.surface.preserve_declaration({}, row, poisoned, value=1.0, quality="valid")
                self.assertIn(token, str(caught.exception))

    def test_a_stale_observation_never_becomes_valid(self) -> None:
        """LANGUAGE.md:30 -- quality must not be silently promoted."""
        catalogue = self.surface.catalogue_rows()
        row = catalogue[("VSS", "4.0", "Vehicle.Speed")]
        member = {"unit": "km/h", "meaning": "vehicle-ground-speed", "type": "float32",
                  "quality": ["valid", "stale", "invalid", "unavailable"], "range": None}
        for quality in ("stale", "invalid", "unavailable"):
            with self.subTest(quality=quality):
                with self.assertRaises(self.surface.InteropRefusal) as caught:
                    self.surface.preserve_declaration({}, row, member, value=1.0, quality=quality)
                self.assertIn("QUALITY_PROMOTION_REFUSED", str(caught.exception))
        with self.assertRaises(self.surface.InteropRefusal) as caught:
            self.surface.preserve_declaration({}, row, member, value=1.0, quality="fresh")
        self.assertIn("QUALITY_UNDECLARED", str(caught.exception))

    def test_range_is_inclusive_decimal_and_overflow_refuses(self) -> None:
        """LANGUAGE.md:27 -- bounds are inclusive decimal strings and overflow always refuses."""
        catalogue = self.surface.catalogue_rows()
        row = catalogue[("VSS", "4.0", "Vehicle.Speed")]
        member = {"unit": "km/h", "meaning": "vehicle-ground-speed", "type": "float32",
                  "quality": ["valid"], "range": ["-40", "85"]}
        for edge in (-40, 85, 0):
            self.surface.preserve_declaration({}, row, member, value=edge, quality="valid")
        for outside in (-41, 86):
            with self.subTest(value=outside):
                with self.assertRaises(self.surface.InteropRefusal) as caught:
                    self.surface.preserve_declaration({}, row, member, value=outside, quality="valid")
                self.assertIn("RANGE_EXCEEDED", str(caught.exception))

    def test_only_the_km_per_h_pair_converts(self) -> None:
        from decimal import Decimal
        self.assertEqual(self.surface.conversion_factor("km/h", "m/s"), Decimal(5) / Decimal(18))
        self.assertEqual(self.surface.conversion_factor("m/s", "km/h"), Decimal(18) / Decimal(5))
        self.assertEqual(self.surface.conversion_factor("km/h", "km/h"), Decimal(1))
        for pair in (("mm", "m"), ("Cel", "F"), ("1", "km/h")):
            with self.subTest(pair=pair):
                with self.assertRaises(self.surface.InteropRefusal) as caught:
                    self.surface.conversion_factor(*pair)
                self.assertIn("CONVERSION_UNSUPPORTED", str(caught.exception))
                self.assertIn("refuses all other implicit conversions", str(caught.exception))

    def test_frame_selector_domains_are_the_ones_the_edition_states(self) -> None:
        check = self.surface.check_frame_selector
        check("CAN FD", "2047:0:64")
        check("CAN", "2047:0:64")
        check("LIN", "59:0:8")
        with self.assertRaises(self.surface.InteropRefusal):
            check("LIN", "60:0:8")          # LIN frame ids stop at 59
        with self.assertRaises(self.surface.InteropRefusal):
            check("CAN", "2048:0:16")       # classic CAN frame ids stop at 2047
        with self.assertRaises(self.surface.InteropRefusal):
            check("CAN", "2047:48:32")      # classic CAN carries at most 64 bits per frame
        with self.assertRaises(self.surface.InteropRefusal):
            check("CAN FD", "291:480:64")   # 480 + 64 exceeds the 512-bit CAN FD payload
        with self.assertRaises(self.surface.InteropRefusal):
            check("CAN", "291:0:12")        # only uint8/16/32/64 signals fit
        with self.assertRaises(self.surface.InteropRefusal):
            check("SOME/IP", "1234:0001")   # not a frame-selector family
        for family in ("CAN", "CAN FD", "LIN", "DBC"):
            with self.subTest(family=family):
                with self.assertRaises(self.surface.InteropRefusal):
                    check(family, "0x123:0:16")


if __name__ == "__main__":
    unittest.main()
