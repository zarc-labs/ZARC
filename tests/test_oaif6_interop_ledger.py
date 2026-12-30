# SPDX-License-Identifier: Apache-2.0
"""The Edition 6 interoperability ledger must not claim more than its cited code can support.

Why this file exists. `docs/governance/oaif6-interop-capability-ledger-2026-12-28.json` states, per
Edition 6 target, an evidence tier. A capability register with no gate is a document people edit
optimistically: the row that reads `SYNTHETIC_EXCHANGE` tomorrow may still cite the metadata-only
function it cited today. This test is what stops that. It re-derives three halves of every row from
real bytes -- the authority half from the pinned Edition 6 corpus, the implementation half from the
tracked Python source it cites -- and refuses any row whose tier outruns its backing.

All three halves come from outside the ledger (WP13). The authority half is read from
`contract/edition6/mappings.json` and `contract/edition6/bundle.schema.json`, whose digests are
pinned in `contract/authority.json`; the implementation half is read as text from the cited path and
walked as a call graph. Nothing here imports the module under test's *opinion* about a target: the
gate must be able to fail that module too.

The negative controls are the substance of this file, not an accessory. `test_tier_inflation_*`
rewrites a row in memory to a tier above its citation and asserts the derived ceiling rejects it, and
`test_ceiling_drops_when_the_backing_token_is_removed` deletes the encoder call from a copy of the
cited source and asserts the same row then fails. A gate that passes those two is measuring; one that
only passes the positive half is decoration.

The third half is execution, added the same day after a census found three tiered rows citing code that
no test dereferences: grading what a function does is not the same as proving anybody ran it. A row above
DECLARATION must cite a symbol a tracked test imports and dereferences in code, and a
VIRTUAL_WIRE_EVIDENCE row must also be named by the leg that provisions the kernel link it claims to
have crossed. See `TierMustBeEarnedByExecutionTest`; its arms are mutation-proven by
`C:/workspace/zonal-lab/deepreview-2026-12-29/mutate-execution-gate.py`, whose seven neutered predicates
each turn at least one named test red.
"""
from __future__ import annotations

import ast
import copy
import json
import re
import subprocess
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


_DEFINITIONS: dict[tuple[int, int], dict[str, list]] = {}


def definitions(text: str) -> dict[str, list]:
    """Every function, method-bearing class and coroutine in a module, keyed by name.

    Cached on content, not on path: the mirror control rewrites one cited file in a temporary tree, so a
    path key would serve a stale tree, and the AST is the only expensive part of this function (measured
    2026-12-29: 462 uncached calls cost 25.8 s of profile time, which is what made the module slow).
    """
    key = (len(text), hash(text))
    if key not in _DEFINITIONS:
        out: dict[str, list] = {}
        try:
            tree = ast.parse(text)
        except SyntaxError:
            tree = None
        if tree is not None:
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    out.setdefault(node.name, []).append(node)
        _DEFINITIONS[key] = out
    return _DEFINITIONS[key]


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


# --------------------------------------------------------------------------- the execution half
#
# A tier says something WAS OBSERVED, so citing live code is only half of it: a function can resolve a
# mapping row, pack a struct and bind a socket flawlessly and still never be executed by anything in
# the repository. Dead backing is exactly the failure this ledger was written to prevent, so `tests/`
# is read as evidence too. The predicate (stated because "no test calls X" needs an exact one): a test
# file counts when it (a) imports the cited module -- by dotted name, by `import` or out of its
# package -- and (b) dereferences the cited symbol in CODE, as a bare name it imported or through a
# receiver bound to that module. Importing-but-not-using does not count, and neither does a mention in
# a docstring, comment or string literal, for the same reason `code_only` drops them above.
#
# Cost is bounded deliberately. Measured 2026-12-29 on this checkout: 671 test files, 0.14 s to read,
# 1.29 s to AST all of them. The nine cited symbols' text-prefiltered candidate sets are 1-47 files, so
# the parse is done lazily per candidate and cached, and the whole gate adds well under a second.

#: The leg whose verdict is "everything discovered must PASS", and whose substrate a wire tier needs.
PRIORITY_BATCH = ".github/workflows/verify-priority-batch.yml"
_TEXT_CACHE: dict[str, dict[str, str]] = {}
_TREE_CACHE: dict[tuple[str, str], object] = {}


def module_dotted(path: str) -> str:
    """`src/engineering/x/y.py` -> `engineering.x.y`: the name a test has to import to reach it."""
    return path[len("src/"):].removesuffix(".py").replace("/", ".")


def _test_texts(repo: Path) -> dict[str, str]:
    key = str(repo)
    if key not in _TEXT_CACHE:
        out: dict[str, str] = {}
        root = repo / "tests"
        if root.is_dir():
            for path in sorted(root.rglob("*.py")):
                out[path.relative_to(repo).as_posix()] = path.read_text(encoding="utf-8", errors="replace")
        _TEXT_CACHE[key] = out
    return _TEXT_CACHE[key]


def _tree(repo: Path, rel: str, text: str):
    key = (str(repo), rel)
    if key not in _TREE_CACHE:
        try:
            _TREE_CACHE[key] = ast.parse(text)
        except SyntaxError:
            _TREE_CACHE[key] = None
    return _TREE_CACHE[key]


def _file_evidence(tree, dotted_name: str, pkg: str, leaf: str, symbol: str) -> bool:
    """Does this parsed test file import the cited module and dereference the cited symbol in code?

    One traversal, because `ast.walk` dominates the cost: measured 2026-12-29, three walks per candidate
    file made a full `validate` take 4.8 s, and the gate has to stay cheap enough to run per row.
    """
    names = {dotted_name, "src." + dotted_name, pkg, "src." + pkg}
    direct_names = {dotted_name, "src." + dotted_name}
    imports, receivers, direct, from_module = False, set(), False, False
    attribute_hits, name_hits, local = [], [], False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in direct_names:
                    imports = True
                    if alias.asname:                                  # `import …oaif6_can_binding as binding`
                        receivers.add(alias.asname)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if base not in names:
                continue
            imports = True
            if base in direct_names:
                from_module = True
            for alias in node.names:
                if base in direct_names and (alias.name == symbol or alias.name == "*"):
                    direct = True
                if base in (pkg, "src." + pkg) and alias.name == leaf:  # the module out of its package
                    receivers.add(alias.asname or alias.name)
        elif isinstance(node, ast.Attribute) and node.attr == symbol:
            attribute_hits.append(node.value)
        elif isinstance(node, ast.Name) and node.id == symbol:
            name_hits.append(node)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == symbol:
            # A file that defines the name itself is not evidence about the shipped one.
            local = True
    if not imports:
        return False
    for base in attribute_hits:
        if isinstance(base, (ast.Name, ast.Attribute)) and (set(dotted(base).split("."))
                                                            & (receivers | {leaf}) or from_module):
            return True
    return bool(direct and not local and name_hits)


_EXEC_CACHE: dict[tuple, list[str]] = {}


def executing_tests(implementation: dict, repo: Path = REPO) -> list[str]:
    """The tracked test files that import the cited module and dereference the cited symbol in code."""
    path, symbol = implementation.get("path", ""), implementation.get("symbol", "")
    if not path.startswith("src/") or not symbol:
        return []
    key = (str(repo), path, symbol)
    if key in _EXEC_CACHE:            # depends only on names, and a mirror tree is its own key
        return _EXEC_CACHE[key]
    dotted_name = module_dotted(path)
    leaf = dotted_name.rsplit(".", 1)[1]
    pkg = dotted_name.rsplit(".", 1)[0]
    word = re.compile(r"\b" + re.escape(symbol) + r"\b")
    hits: list[str] = []
    for rel, text in _test_texts(repo).items():
        if symbol not in text or not word.search(text):   # prefilter: no mention cannot dereference
            continue
        tree = _tree(repo, rel, text)
        if tree is not None and _file_evidence(tree, dotted_name, pkg, leaf, symbol):
            hits.append(rel)
    _EXEC_CACHE[key] = hits
    return hits


def wired_group_files(repo: Path = REPO) -> set[str]:
    """Every `tests/…` file named by a selector in the priority batch driver's GROUPS table.

    A selector may be `module.Class.method`, so each is trimmed component-by-component until it names a
    tracked file. Returning the empty set when the workflow is absent is meaningful to the caller: no
    leg, therefore no earned wire tier.
    """
    workflow = repo / PRIORITY_BATCH
    if not workflow.is_file():
        return set()
    lines = workflow.read_text(encoding="utf-8").splitlines()
    start = next((i for i, line in enumerate(lines) if line.strip().startswith("GROUPS")), None)
    if start is None:
        return set()
    selectors: list[str] = []
    depth = 0
    for line in lines[start:]:
        selectors += re.findall(r'"(tests\.[^"]+)"', line)
        depth += line.count("{") - line.count("}")
        if depth <= 0:
            break
    out: set[str] = set()
    for selector in selectors:
        parts = selector.split(".")
        for n in range(len(parts), 0, -1):
            candidate = "/".join(parts[:n]) + ".py"
            if (repo / candidate).is_file():
                out.add(candidate)
                break
    return out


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
    wired = wired_group_files(repo)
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
        # --- a tier above DECLARATION is an observation, so something must have run the citation --
        if (implementation and implementation["path"].startswith("src/")
                and rank(row["evidence_tier"]) > rank("DECLARATION")):
            runners = executing_tests(implementation, repo)
            if not runners:
                findings.append(
                    f"{rid}: claims {row['evidence_tier']} on {implementation['path']}:"
                    f"{implementation['line']} {implementation['symbol']!r}, but no tracked test imports that "
                    f"module and dereferences that symbol -- code nobody executes backs a declaration, "
                    f"not an evidence tier")
            elif row["evidence_tier"] == "VIRTUAL_WIRE_EVIDENCE" and not (set(runners) & wired):
                findings.append(
                    f"{rid}: claims VIRTUAL_WIRE_EVIDENCE, which is only observable over a provisioned kernel "
                    f"link, and its executing module(s) {runners} are not in {PRIORITY_BATCH}'s GROUPS -- "
                    f"no leg of this repository can raise this tier")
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

        Re-measured 2026-12-30 (interoperability wave A) as the eleven ids below: the six scoped-subset
        rows joined the list, each carrying its own NOT RUN / NOT_ESTABLISHED disclaimer, and so does
        `E6I-28-MQTT`, whose dated correction states that no broker is contacted. The count grew while
        the predicate stayed identical -- this is a census growth, not a relaxed threshold: no row was
        removed, and no token moved out of a row into prose the gate cannot attribute.

        Re-measured again 2026-12-30 (interoperability wave D) as the twenty ids below. The predicate was
        not touched; nine rows joined on their own merits, and two of them (AMQP, FMI) plus `E6I-S-LIN-FWD`
        were re-worded so each states its own unmet obligation in the canonical spaced tokens rather than
        a near-synonym -- a stronger disclaimer inside the row, never a wider selector in the gate. The
        census is reproducible with the loop below; it is pinned to the list, so a disclaimer that leaves a
        row still fails here by name.

        Re-measured 2026-12-30 (interoperability wave E) as twenty-five ids: the five rows that wave E added
        (CAN frame, DDS topic, gRPC wire, SHM layout, TSN gate control list) each carry their own disclaimer,
        and each quotes the exact token its module publishes -- NOT_RUN_REGISTER_READ_NO_BUS_CONTACTED,
        DDS_DISCOVERY_AND_RTPS_DELIVERY NOT RUN, NOT_RUN_ENCODED_IN_PROCESS_NO_RPC_EXECUTED,
        NOT_RUN_LAYOUT_ENCODED_IN_PROCESS_NO_PEER_ATTACHED and NOT RUN_SCHEDULE_MODELLED_ONLY_NO_TC_NO_INTERFACE
        -- so the row states the limit instead of the record narrating it. The predicate in the loop below is
        byte-identical to the one wave D left; only the census grew.
        """
        text = LEDGER_PATH.read_text(encoding="utf-8")
        self.assertIn("NOT RUN", text, "the ledger carries no fail-closed NOT RUN token at all")
        self.assertIn("NOT_ESTABLISHED", text)
        carrying = sorted(row["id"] for row in self.record["rows"]
                          if "NOT RUN" in json.dumps(row) or "NOT_ESTABLISHED" in json.dumps(row))
        self.assertEqual(carrying, ["E6I-28-MQTT", "E6I-S-AMQP-FWD", "E6I-S-ASAM-MDF-FWD",
                                    "E6I-S-ASYNCAPI-FWD", "E6I-S-CAN-FRAME", "E6I-S-DBC-FWD",
                                    "E6I-S-DDS-FWD", "E6I-S-DDS-XTYPES-FWD", "E6I-S-DOIP-FWD",
                                    "E6I-S-FMI-FWD", "E6I-S-GRAPHQL-FWD", "E6I-S-GRPC-FWD",
                                    "E6I-S-KUKSA-FWD", "E6I-S-LIN-FWD", "E6I-S-MQTT-FWD",
                                    "E6I-S-OPC-UA-FWD", "E6I-S-OPENAPI-FWD", "E6I-S-PROTOBUF-FWD",
                                    "E6I-S-SHM-LAYOUT", "E6I-S-SPARKPLUG-B", "E6I-S-TSN-GCL",
                                    "E6I-S-UDS-FWD", "E6I-S-VSS-FWD", "E6I-S-VSS-INV",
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


class TierMustBeEarnedByExecutionTest(unittest.TestCase):
    """A tier is an observation claim, so the cited symbol must be reached by a test that runs.

    The ceiling derivation grades what a function *does*; nothing before this class graded whether
    anything *executed* it. The gap was real on this checkout when the gate was written: two
    METADATA_PROJECTION rows cited ``CandidateBundle.mapping`` and one cited
    ``edition6_interop_ledger.require_admitted``, and the modules touching them either exercised a
    neighbouring symbol or only read the ledger as data. That is why the predicate asks for an import
    of the cited module plus a code dereference of the cited symbol, and why a
    VIRTUAL_WIRE_EVIDENCE row additionally has to be named by the one leg that provisions a substrate
    (``verify-priority-batch.yml``'s GROUPS): a wire tier asserted by a module no CI step runs is a
    claim about a kernel link nobody opened.

    What turns these red: deleting a test module that reaches a cited symbol, or dropping a selector
    from GROUPS while the rows keep their wire tier. Both are exercised, so a predicate that simply
    always passes cannot survive here.
    """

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
        cls.tiered = [row for row in cls.record["rows"]
                      if rank(row["evidence_tier"]) > rank("DECLARATION")
                      and (row.get("implementation") or {}).get("path", "").startswith("src/")]

    def _findings(self, record=None, repo=REPO):
        return validate(record or self.record, self.catalogue, self.cases, self.projection_cases,
                        self.targets, repo)

    def test_the_census_sees_the_tiered_rows(self) -> None:
        """Anti-vacuity: the gate below iterates over rows this test also counts."""
        # 15 at the revision this class was written, re-measured 2026-12-30 as 21: interoperability
        # wave A added six tiered rows whose citations sit under src/, and the list of cited symbols
        # grew by the six they dereference. Growth in both, never a substitution.
        # Re-measured the same day again as 30, and the symbol census from 12 names to 22: wave D added
        # nine rows (seven METADATA_PROJECTION, two SYNTHETIC_EXCHANGE), each citing the entry point its
        # executed test actually dereferences. Measured with the same predicate this class uses, not
        # transcribed; both lists grew, and `test_a_symbol_no_test_reaches_goes_red` still proves the
        # execution arm refuses a symbol nobody calls.
        # Re-measured 2026-12-30 (interoperability wave E) as 35 rows and 27 symbols: wave E added five
        # SYNTHETIC_EXCHANGE rows (CAN frame, DDS topic, gRPC wire, SHM layout, TSN gate control list), each
        # citing the encoder its executed test dereferences. The predicate -- tier above DECLARATION and a
        # citation under src/ -- is byte-identical to the one above; only the census moved, and it moved by
        # exactly the rows this wave earned.
        self.assertEqual(len(self.tiered), 35, f"expected the 35 tiered src-cited rows, saw {len(self.tiered)}")
        self.assertEqual(sorted({row["implementation"]["symbol"] for row in self.tiered}),
                         ["compose", "dbc_exchange", "edition6_did_binding", "edition6_exchange_for_tuple",
                          "edition6_grpc_exchange", "edition6_projection_for_tuple",
                          "edition6_protobuf_exchange", "edition6_schedule_for_tuple",
                          "edition6_sparkplug_exchange", "encode_frame_for_tuple", "encode_keyed_diagnostic",
                          "encode_speed_sample",
                          "exchange_local",
                          "exchange_virtual", "mapping", "project", "project_document", "project_pinned",
                          "project_row_read_exchange", "project_speed", "read_event_publish",
                          "registered_round_trip", "require_admitted", "reverse_lookup", "round_trip",
                          "stream_layout_for_tuple", "write_edition6_file"])

    def test_every_tiered_row_is_reached_by_a_test(self) -> None:
        unexecuted = [(row["id"], row["evidence_tier"], row["implementation"]["symbol"])
                      for row in self.tiered if not executing_tests(row["implementation"])]
        self.assertEqual(unexecuted, [],
                         f"rows whose cited code no test dereferences: {unexecuted}")

    def test_the_wire_rows_are_wired_to_a_leg_that_provisions_a_substrate(self) -> None:
        wired = wired_group_files()
        self.assertIn("tests/simulation/test_oaif6_can_binding_virtual.py", wired,
                      "the batch driver no longer names the CAN leg, so the vcan rows cannot be earned")
        for row in self.tiered:
            if row["evidence_tier"] != "VIRTUAL_WIRE_EVIDENCE":
                continue
            with self.subTest(row=row["id"]):
                runners = set(executing_tests(row["implementation"]))
                self.assertTrue(runners & wired,
                                f"{row['id']} claims a wire tier; its tests {sorted(runners)} are not in GROUPS "
                                f"{sorted(wired)}")

    def test_a_symbol_no_test_reaches_goes_red(self) -> None:
        """Two real shipped symbols nobody dereferences, one per tier class, isolated from other findings.

        `admit` and `assess` are chosen because their own bodies keep the ceiling intact: `admit` still
        encodes and resolves, `assess` still resolves, so the red below can only come from the execution
        arm. The positive control is the same row citing its real, executed symbol in the same call.
        """
        for row_id, path, line, symbol, tier in (
                ("E6I-S-CAN-FD-ZARC-REGISTER", "src/engineering/integration/oaif/edition6_candidate.py",
                 400, "admit", "SYNTHETIC_EXCHANGE"),
                ("E6I-S-UNSUPPORTED-REFUSAL", "src/engineering/integration/oaif/edition6_interop_ledger.py",
                 413, "assess", "METADATA_PROJECTION")):
            with self.subTest(row=row_id):
                self.assertEqual(executing_tests({"path": path, "symbol": symbol}), [],
                                 f"{symbol} is now dereferenced by a test; this control needs a new dead symbol")
                baseline = [f for f in self._findings() if row_id in f]
                self.assertEqual(baseline, [], f"the unmutated ledger already reports {row_id}: {baseline}")
                self.assertTrue(executing_tests(next(r for r in self.record["rows"] if r["id"] == row_id)
                                                ["implementation"]),
                                "the positive control failed: the real citation is itself unexecuted")

                def swap(record: dict, row_id=row_id, path=path, line=line, symbol=symbol) -> None:
                    for row in record["rows"]:
                        if row["id"] == row_id:
                            row["evidence_tier"] = tier
                            row["implementation"] = {"path": path, "line": line, "symbol": symbol}

                hits = [f for f in self._findings(self._copy(swap)) if row_id in f]
                self.assertEqual(len(hits), 1,
                                 f"the unexecuted citation was not refused by exactly one predicate: {hits}")
                self.assertIn("no tracked test imports that module", hits[0])
                self.assertNotIn("supports at most", hits[0],
                                 "the red came from the ceiling, so the execution predicate is unproven")

    def test_unwiring_the_leg_from_the_batch_groups_goes_red(self) -> None:
        """Mirror the workflow with the CAN selector deleted, in a tree that keeps everything else.

        The mirror carries only the three files this predicate reads -- the workflow, the cited module
        and the executing test -- which is enough for both arms: with the selector present the row
        validates clean, with it deleted only the GROUPS finding appears. Nothing tracked is rewritten.
        """
        row = next(r for r in self.record["rows"] if r["id"] == "E6I-S-CAN-VIRTUAL")
        files = {PRIORITY_BATCH: (REPO / PRIORITY_BATCH).read_text(encoding="utf-8"),
                 row["implementation"]["path"]: (REPO / row["implementation"]["path"]).read_text(encoding="utf-8"),
                 "tests/simulation/test_oaif6_can_binding_virtual.py":
                     (REPO / "tests/simulation/test_oaif6_can_binding_virtual.py").read_text(encoding="utf-8")}
        selector = '"tests.simulation.test_oaif6_can_binding_virtual"'
        self.assertIn(selector, files[PRIORITY_BATCH], "the workflow no longer names the module, so this "
                                                       "control has nothing to delete and would prove nothing")

        def build(tmp: Path, workflow: str) -> Path:
            mirror = tmp / "tree"
            for rel, text in files.items():
                target = mirror / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8")
            (mirror / PRIORITY_BATCH).write_text(workflow, encoding="utf-8")
            return mirror

        def row_findings(mirror: Path) -> list[str]:
            # Only this row, and only from the two execution predicates, so unrelated rows missing from
            # the mirror cannot make the assertion pass or fail by accident.
            return [f for f in self._findings(repo=mirror)
                    if f.startswith(row["id"] + ":") and ("no tracked test imports" in f or "GROUPS" in f)]

        with tempfile.TemporaryDirectory() as tmp:
            wired = build(Path(tmp) / "a", files[PRIORITY_BATCH])
            self.assertEqual(sorted(wired_group_files(wired)),
                             ["tests/simulation/test_oaif6_can_binding_virtual.py"],
                             "the mirror's GROUPS reader found something else, so the control is not isolated")
            self.assertEqual(row_findings(wired), [],
                             "the identical mirror with the selector present already reports the wire row")
            unwired = build(Path(tmp) / "b", files[PRIORITY_BATCH].replace(selector, '"deleted.selector"'))
            hits = row_findings(unwired)
            self.assertEqual(len(hits), 1, f"deleting the leg did not go red: {hits}")
            self.assertIn("GROUPS", hits[0])
            self.assertIn("VIRTUAL_WIRE_EVIDENCE", hits[0])

    def test_a_prose_mention_of_a_cited_symbol_is_not_execution(self) -> None:
        """The same file, importing the same module, with the symbol only in a docstring and a string."""
        body = '''# SPDX-License-Identifier: Apache-2.0
"""This module is about exchange_virtual, which it never calls."""
from engineering.simulation import oaif6_can_binding as binding

NOT_A_CALL = "exchange_virtual(binding.exchange_virtual)"


def test_nothing():
    return binding
'''
        with tempfile.TemporaryDirectory() as tmp:
            mirror = Path(tmp)
            (mirror / "tests").mkdir()
            (mirror / "tests" / "prose_only.py").write_text(body, encoding="utf-8")
            citation = {"path": "src/engineering/simulation/oaif6_can_binding.py", "symbol": "exchange_virtual"}
            self.assertEqual(executing_tests(citation, mirror), [],
                             "a docstring or a string literal was counted as executing the symbol")
            # Positive control on the same predicate: the tracked file that really calls it does count.
            self.assertIn("tests/simulation/test_oaif6_can_binding_virtual.py", executing_tests(citation))

    @staticmethod
    def _copy(mutate) -> dict:
        record = json.loads(json.dumps(edition6_ledger_for_controls()))
        mutate(record)
        return record


def edition6_ledger_for_controls() -> dict:
    """Fresh ledger bytes for a mutation, so no control can leak an edit into another."""
    return json.loads(LEDGER_PATH.read_text(encoding="utf-8"))


class Edition6InteropRefusalSurfaceTest(unittest.TestCase):
    """The refusal half of the capability: an unsupported mapping must say what is missing."""

    #: Catalogue tuples that the interoperability wave A of 2026-12-30 moved from refusal to admission,
    #: with the row each one now admits as and the tier it earned. Transcribed deliberately: this is the
    #: list of claims the wave makes, and it is what the derivation below is checked against.
    WAVE_A_ADMITTED = {
        "E6I-06-DDS-XTYPES": ("E6I-S-DDS-XTYPES-FWD", "SYNTHETIC_EXCHANGE"),
        "E6I-11-OPC-UA": ("E6I-S-OPC-UA-FWD", "SYNTHETIC_EXCHANGE"),
        "E6I-14-GRAPHQL": ("E6I-S-GRAPHQL-FWD", "METADATA_PROJECTION"),
        "E6I-16-ASAM-MDF": ("E6I-S-ASAM-MDF-FWD", "SYNTHETIC_EXCHANGE"),
        "E6I-24-DBC": ("E6I-S-DBC-FWD", "METADATA_PROJECTION"),
        "E6I-28-MQTT": ("E6I-S-MQTT-FWD", "METADATA_PROJECTION"),
    }

    @classmethod
    def setUpClass(cls) -> None:
        from engineering.integration.oaif import edition6_interop_ledger as surface
        cls.surface = surface
        cls.rows = json.loads(LEDGER_PATH.read_text(encoding="utf-8"))["rows"]
        cls.catalogue = sorted((r for r in cls.rows if r["kind"] == "catalogue"),
                               key=lambda r: r["id"])

    def _classify(self) -> tuple:
        """Split every catalogue row into (admitting, refusing) by asking the live surface."""
        admit, refuse = [], []
        for row in self.catalogue:
            try:
                admit.append((row["id"], self.surface.require_admitted(
                    row["target"], row["edition"], row["selector"])))
            except self.surface.InteropRefusal as caught:
                refuse.append((row["id"], caught))
        return admit, refuse

    def _admissible_tuples(self) -> set:
        """Catalogue tuples for which the ledger holds a row at or above METADATA_PROJECTION."""
        floor = self.surface.tier_rank("METADATA_PROJECTION")
        return {(r["target"], r["edition"], r["selector"]) for r in self.rows
                if self.surface.tier_rank(r["evidence_tier"]) >= floor}

    def test_the_surface_partitions_the_catalogue_and_the_split_is_derivable(self) -> None:
        """Admission follows the rows, not a hand-kept list -- and the census pins how many do.

        Rewritten 2026-12-30 (interoperability wave A). This class used to hardcode five tuples and
        assert all five refused; four of them had become admissible, which is the outcome the ledger
        exists to record. Asserting a fixed list of refusals cannot distinguish "still unsupported"
        from "silently dropped from the test", so the split is now derived from the rows and the
        assertion is that the derivation and the live surface agree for every one of the 32 catalogue
        tuples. The counts stay pinned so an empty partition still fails.

        Re-measured 2026-12-30 (interoperability wave D) as the 20/12 split below: nine more catalogue
        tuples moved from refusal to admission, and each admitted tuple is still checked against the row
        that earns it and its tier in the loops that follow. The split was counted by running the live
        surface over the ledger's catalogue rows, not by hand.

        Re-measured 2026-12-30 (interoperability wave E) as the 25/7 split below: the CAN, DDS, gRPC, SHM
        and TSN catalogue tuples each earned a SYNTHETIC_EXCHANGE row, which clears the admission floor.
        The predicate is untouched -- the live surface is still run over all 32 catalogue tuples and both
        partitions are still derived from the rows -- so this is census growth, not a widened threshold.
        """
        admit, refuse = self._classify()
        admissible = self._admissible_tuples()
        self.assertEqual((len(admit), len(refuse)), (25, 7),
                         f"the admitted/refusing split moved: admitted "
                         f"{sorted(a for a, _ in admit)}")
        self.assertEqual(len(admit) + len(refuse), len(self.catalogue),
                         "a catalogue tuple neither admitted nor refused: a third state appeared")
        for catalog_id, admitted in admit:
            source = next(r for r in self.catalogue if r["id"] == catalog_id)
            with self.subTest(catalog=catalog_id):
                self.assertIn((source["target"], source["edition"], source["selector"]), admissible,
                              f"{catalog_id} admits but no row of that tuple is tiered")
                self.assertEqual((admitted["target"], admitted["edition"], admitted["selector"]),
                                 (source["target"], source["edition"], source["selector"]),
                                 f"{catalog_id} admitted a different tuple than the catalogue declares")
        for catalog_id, caught in refuse:
            source = next(r for r in self.catalogue if r["id"] == catalog_id)
            with self.subTest(catalog=catalog_id):
                self.assertNotIn((source["target"], source["edition"], source["selector"]),
                                 admissible, f"{catalog_id} refuses while a tiered row exists")
                self.assertEqual("INTEROP_UNSUPPORTED", caught.reason)

    def test_catalogue_only_targets_refuse_and_name_the_missing_authority(self) -> None:
        """Every refusing tuple must name the rule and the gap, not merely decline."""
        _, refuse = self._classify()
        admissible = self._admissible_tuples()
        # Measured 2026-12-30 (deep review) as a floor of 20; interoperability wave D made that number
        # unmeetable by a *correct* ledger, because nine more catalogue tuples earned a tier and the
        # truthful census is 12. Lowering the bound alone would have been a relaxation, so the anti-vacuity
        # it existed for is now structural and exact rather than one-sided: the refusing ids must be
        # derivable from the rows -- an empty partition can only satisfy that if every tuple is tiered, and
        # the partition-sum law in test_the_surface_partitions_the_catalogue_and_the_split_is_derivable
        # pins that arithmetic -- and the count is pinned to the measured census, so a tuple that quietly
        # leaves this test's view is as loud as one that leaves the ledger. Growth is loud too.
        self.assertEqual([cid for cid, _ in refuse],
                         [row["id"] for row in self.catalogue
                          if (row["target"], row["edition"], row["selector"]) not in admissible],
                         "the surface refused a different set than the rows support: the partition is no "
                         "longer derived from the ledger")
        self.assertEqual(len(refuse), 7,
                         "the refusing partition no longer matches the wave E census of 2026-12-30 "
                         "(25 admitted, 7 refusing, measured by running the live surface over all 32 "
                         "catalogue tuples); re-derive it from the rows before touching this number")
        for catalog_id, caught in refuse:
            with self.subTest(catalog=catalog_id):
                message = str(caught)
                self.assertIn("INTEROP_UNSUPPORTED", message)
                self.assertIn("no native protocol support", message,
                              "the refusal must cite the rule it is holding, not just decline")
                self.assertIn("Missing authority", message)
                self.assertNotIn("Traceback", message)

    def test_wave_a_admits_forward_at_the_recorded_tier_and_still_refuses_inverse(self) -> None:
        """The six claims wave A makes, each pinned to a row, a tier and a still-closed reverse leg.

        Admitting a forward projection must not quietly grant the reverse one: LANGUAGE.md:46 allows a
        reverse lookup only for an unambiguous Vehicle.Speed entry, and none of these six tuples is
        that. A row that inflates its own tier, or an FWD row that opens the inverse direction, fails
        here rather than in review.
        """
        for catalog_id, (row_id, tier) in sorted(self.WAVE_A_ADMITTED.items()):
            with self.subTest(catalog=catalog_id):
                source = next(r for r in self.catalogue if r["id"] == catalog_id)
                admitted = self.surface.require_admitted(source["target"], source["edition"],
                                                         source["selector"])
                self.assertEqual(admitted["id"], row_id)
                self.assertEqual(admitted["evidence_tier"], tier,
                                 f"{row_id} admits at a tier other than the ledger row's")
                self.assertEqual(self.surface.tier_rank(admitted["evidence_tier"]),
                                 self.surface.tier_rank(tier))
                with self.assertRaises(self.surface.InteropRefusal) as caught:
                    self.surface.require_admitted(source["target"], source["edition"],
                                                  source["selector"], direction="in")
                self.assertEqual("INVERSE_REFUSED", caught.exception.reason)
                self.assertIn("LANGUAGE.md:46", str(caught.exception))
        _, refuse = self._classify()
        self.assertFalse({cid for cid, _ in refuse} & set(self.WAVE_A_ADMITTED),
                         "a wave A tuple is back in the refusing partition")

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

    def test_an_asynchronous_operation_on_a_synchronous_target_refuses(self) -> None:
        """LANGUAGE.md:48 -- SOME/IP, gRPC, OpenAPI and AUTOSAR Adaptive operations are synchronous."""
        self.assertEqual(set(self.surface.SYNCHRONOUS_OPERATION_TARGETS),
                         {"SOME/IP", "gRPC", "OpenAPI", "AUTOSAR Adaptive"})
        row = {"target": "gRPC", "edition": "proto3", "selector": "/vehicle/speed",
               "member": "operation", "unit": "1", "meaning": "sample", "loss": [], "mandatory": []}
        base = {"name": "operation", "kind": "operation", "type": "uint16", "unit": "1",
                "meaning": "sample", "quality": ["valid"]}
        # The three states that must not refuse: sync declared, no call block at all, and a
        # non-operation kind. Only a declared asynchronous mode contradicts the edition.
        for accepted in ({"mode": "sync"}, None, {}):
            member = dict(base) if accepted is None else dict(base, call=accepted)
            self.surface.assert_operation_mode(row, member, "gRPC proto3 /vehicle/speed")
        for mode in ("async", "oneway", "client-stream", "server-stream", "duplex"):
            with self.subTest(mode=mode):
                with self.assertRaises(self.surface.InteropRefusal) as caught:
                    self.surface.assert_operation_mode(
                        row, dict(base, call={"mode": mode}), "gRPC proto3 /vehicle/speed")
                self.assertIn("OPERATION_MODE_CONTRADICTS_EDITION", str(caught.exception))
                self.assertIn("LANGUAGE.md:48", str(caught.exception))
        # A property, not an operation, is outside the sentence.
        self.surface.assert_operation_mode(row, dict(base, kind="property", call={"mode": "async"}),
                                           "gRPC proto3 /vehicle/speed")
        # And the rule belongs to those four targets only: an async operation elsewhere is the
        # provider's business, not an edition contradiction.
        self.surface.assert_operation_mode(dict(row, target="DDS"),
                                           dict(base, call={"mode": "async"}), "DDS proto3 /speed")

    def test_the_projection_route_applies_the_synchronous_operation_rule(self) -> None:
        # The named guard has to sit on the path a projection actually travels, or the constant is a
        # comment. preserve_declaration is that path; without the wiring every refusal above is
        # reachable only by calling the helper directly.
        row = {"target": "OpenAPI", "edition": "3.1.0", "selector": "/vehicle/speed",
               "member": "operation", "unit": "1", "meaning": "sample", "loss": [], "mandatory": []}
        member = {"name": "operation", "kind": "operation", "type": "uint16", "unit": "1",
                  "meaning": "sample", "quality": ["valid"], "range": None,
                  "call": {"mode": "server-stream"}}
        with self.assertRaises(self.surface.InteropRefusal) as caught:
            self.surface.preserve_declaration({}, row, member, value=7, quality="valid")
        self.assertIn("OPERATION_MODE_CONTRADICTS_EDITION", str(caught.exception))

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


# ---------------------------------------------------------------------------
# Wave records: the ledger's account of what each interoperability wave did.
#
# `implementation_wave_a_2026-12-30` and `test_hardening_wave_b_2026-12-30` sat in the ledger with nothing
# reading them: `grep -rn "test_hardening_wave_b_2026-12-30" tests/` returned no hits before this class
# existed, so a count in either record could stop being true and the suite would stay green. Wave C adds its
# record and this instrument in the same branch, and the instrument covers wave B too -- wave B's published
# `methods_after` is re-derived from the revision wave C was cut from, so an older record is pinned by a
# later one instead of quietly rotting. Every predicate below is the repository's own:
# `re.findall(r"def (test_[a-z0-9_]+)", blob)`, the same one both records say they used.

WAVE_B_KEY = "test_hardening_wave_b_2026-12-30"
WAVE_C_KEY = "implementation_wave_c_2026-12-30"
WAVE_D_KEY = "implementation_wave_d_2026-12-30"
WAVE_E_KEY = "implementation_wave_e_2026-12-30"
# Added 2026-12-30 (interoperability wave E). Joining the tuple, rather than being checked by an adjacent
# copy, is what makes this record falsifiable by the same instrument as waves B, C and D.
WAVE_KEYS = (WAVE_B_KEY, WAVE_C_KEY, WAVE_D_KEY, WAVE_E_KEY)
WAVE_LABELS = {WAVE_B_KEY: "wave B", WAVE_C_KEY: "wave C", WAVE_D_KEY: "wave D", WAVE_E_KEY: "wave E"}
WAVE_METHOD = re.compile(r"def (test_[a-z0-9_]+)")


def wave_test_methods(text: str) -> int:
    """Count test methods exactly as the wave records' own `method` field describes."""
    return len(WAVE_METHOD.findall(text))


def wave_blob(rev: str, rel: str):
    """The committed blob for `rel` at `rev`, or None if the object is unreachable."""
    proc = subprocess.run(["git", "show", f"{rev}:{rel}"], capture_output=True, text=True,
                      cwd=REPO, timeout=120)
    return None if proc.returncode else proc.stdout


def wave_live_methods(rel: str):
    """Test methods in the file as the working tree holds it now, or None if it is gone."""
    path = REPO / rel
    return None if not path.is_file() else wave_test_methods(path.read_text(encoding="utf-8"))


def wave_cited_paths(rev: str) -> set[str] | None:
    """The `src/` paths the ledger cited at `rev`, read from that revision's own ledger blob.

    None when the object is unreachable, which the caller must report rather than treat as "cited nothing".
    A wave record's `uncited_modules` is a claim about the revision the wave committed, so it can only be
    re-derived against the rows that existed then -- the same mistake `methods_after` made before
    `count_basis_dated_2026-12-30`, and the reason a later wave's honest row addition read as a defect.
    """
    blob = wave_blob(rev, "docs/governance/oaif6-interop-capability-ledger-2026-12-28.json")
    if blob is None:
        return None
    try:
        rows = json.loads(blob)["rows"]
    except (json.JSONDecodeError, KeyError, TypeError):
        return None
    return {(r.get("implementation") or {}).get("path") for r in rows if r.get("implementation")} - {None}


def wave_chain_link(prev_head: str, base: str):
    """Measure whether a wave's base continues the previous wave's head.

    Rewritten 2026-12-30 (interoperability wave E). The law used to be a shared SHA prefix, which only ever
    held while a wave was cut from the exact commit the previous wave landed on. Wave E is cut from the
    pre-main tip, which descends from wave D's head ``407370873e72`` without naming it, so the prefix test
    would have refused an honest record and invited the wrong repair -- editing the recorded base until it
    matched. Ancestry is the claim the prefix was standing in for, and it subsumes the prefix case: every
    commit that shares a prefix with another is its descendant or its ancestor. Measured with
    ``git merge-base --is-ancestor <previous head> <this base>`` (rc 0 ancestor, rc 1 not, anything else an
    object this clone cannot read). Returns True, False or None, and None is reported as a measurement
    failure by the caller rather than folded into "does not continue".
    """
    proc = subprocess.run(["git", "merge-base", "--is-ancestor", prev_head, base], cwd=REPO,
                          capture_output=True, text=True, timeout=120)
    if proc.returncode == 0:
        return True
    if proc.returncode == 1:
        return False
    return None


def wave_record_findings(record: dict, live_counts: dict | None = None) -> list[str]:
    """Every way the wave records can disagree with the tree, returned as data instead of raised.

    `live_counts` exists for the mutation controls: it replaces the working-tree read for named paths so a
    law about the live tree can be falsified without rewriting a tracked file on disk.
    """
    findings: list[str] = []
    b, c = record.get(WAVE_B_KEY), record.get(WAVE_C_KEY)
    if not b or not c:
        return [f"missing wave record(s): {[k for k in (WAVE_B_KEY, WAVE_C_KEY) if not record.get(k)]}"]
    base = c["base"]
    overrides = dict(live_counts or {})
    ordered = [(WAVE_LABELS[k], record[k]) for k in WAVE_KEYS if isinstance(record.get(k), dict)]
    # A record that names its lanes is one this instrument can reconcile file-by-file. Wave B predates the
    # lane table, so it is carried by law 3 (its counts reproduce at wave C's base) and by the chain law.
    laneled = [(label, rec) for label, rec in ordered if rec.get("lanes")]

    def lane_files(rec: dict, half: str) -> set[str]:
        return {f for lane in rec["lanes"].values() for f in lane[half]}

    # 1. an after-count is a claim about the revision the wave committed, so it re-derives from that revision's
    #    blobs; and the live tree may only grow past it, because a wave that removes another wave's test
    #    methods has to stay visible. Run over every lane-bearing record, so wave E cannot repeat the mistake
    #    that made wave D's honest test additions read as wave C documentation defects.
    for label, rec in laneled:
        rh = rec.get("head")
        if not rh:
            findings.append(f"the {label} record pins no head revision, so its after-counts cannot be "
                            f"re-derived from an object that cannot drift")
        for rel, row in sorted(rec["test_files"].items()):
            if rh:
                blob = wave_blob(rh, rel)
                if blob is None:
                    findings.append(f"{rel}: no blob at {label} head {rh[:9]}, so {label}'s count for it "
                                    f"cannot be re-derived")
                else:
                    got = wave_test_methods(blob)
                    if got != row["methods_after"]:
                        findings.append(f"{rel}: {label} records methods_after {row['methods_after']}, "
                                        f"{rh[:9]} carries {got}")
            live = overrides[rel] if rel in overrides else wave_live_methods(rel)
            if live is None:
                findings.append(f"{rel}: recorded in the {label} map, absent from the working tree")
            elif live < row["methods_after"]:
                findings.append(f"{rel}: the working tree has {live} methods where {label} published "
                                f"{row['methods_after']} -- {label}'s tests were removed")
        lane_tests = lane_files(rec, "test_files")
        lane_src = lane_files(rec, "src_files")
        for rel in sorted(lane_tests - set(rec["test_files"])):
            findings.append(f"{rel}: a lane's own file list names it, but the {label} test_files map omits it")
        for rel in sorted(set(rec["test_files"]) - lane_tests):
            findings.append(f"{rel}: in the {label} map, but no lane's file list admits editing it")
        for rel in sorted(lane_src - set(rec.get("src_files", {}))):
            findings.append(f"{rel}: a lane's own file list names it, but the {label} src_files map omits it")
        for rel in sorted(set(rec.get("src_files", {})) - lane_src):
            findings.append(f"{rel}: in the {label} src_files map, but no lane's file list admits editing it")

    # 2. the chain: what the previous wave published is what the next wave says it found, and the next wave is
    #    cut from the revision the previous one committed (or a descendant of it), never from an earlier
    #    ancestor. Rewritten 2026-12-30 (interoperability wave E) from a shared-SHA-prefix test to ancestry:
    #    wave E is cut from the pre-main tip, which descends from wave D's head without sharing its prefix, so
    #    the old test refused a true record. The prefix case still passes, because a prefix match implies
    #    ancestry here; an unreadable object is a measurement failure, not a "no".
    for (pl, prev), (label, rec) in zip(ordered, ordered[1:]):
        if prev.get("head") and rec.get("base"):
            chain = wave_chain_link(prev["head"], rec["base"])
            if chain is False:
                findings.append(f"{label}: base {rec['base'][:9]} is not a descendant of {pl}, whose head is "
                                f"{prev['head'][:9]} -- the wave was cut from an earlier revision than the "
                                f"one it claims to continue")
            elif chain is None:
                findings.append(f"{label}: cannot measure whether base {rec['base'][:9]} continues {pl} "
                                f"{prev['head'][:9]}: git merge-base --is-ancestor returned neither yes nor "
                                f"no, so an object is unreachable from this clone")
        for rel, row in sorted(rec.get("test_files", {}).items()):
            link = prev.get("test_files", {}).get(rel)
            if link and row["methods_before"] != link["methods_after"]:
                findings.append(f"{rel}: {label} records {row['methods_before']} methods before its own work, "
                                f"where {pl} published {link['methods_after']}")

    # 3. wave B's published counts reproduce at the revision wave C was cut from.
    for rel, row in sorted(b["test_files"].items()):
        blob = wave_blob(base, rel)
        if blob is None:
            findings.append(f"{rel}: no blob at {base[:9]}, so wave B's count for it cannot be re-derived")
            continue
        got = wave_test_methods(blob)
        if got != row["methods_after"]:
            findings.append(f"{rel}: wave B records methods_after {row['methods_after']}, "
                            f"{base[:9]} carries {got}")

    # 4. totals are derived from their own maps, never typed beside them.
    for label, rec in ordered:
        t, tf = rec.get("totals"), rec.get("test_files")
        if not t or not tf:
            continue
        after = sum(v["methods_after"] for v in tf.values())
        before = sum(v["methods_before"] or 0 for v in tf.values())
        if t.get("methods_after") != after:
            findings.append(f"{label} totals.methods_after is {t.get('methods_after')}, the map sums to {after}")
        if t.get("methods_before") != before:
            findings.append(f"{label} totals.methods_before is {t.get('methods_before')}, the map sums to "
                            f"{before}")
        if "methods_added" in t and t["methods_added"] != after - before:
            findings.append(f"{label} totals.methods_added is {t['methods_added']}, the maps differ by "
                            f"{after - before}")
        if "test_files" in t and t["test_files"] != len(tf):
            findings.append(f"{label} totals.test_files is {t['test_files']}, the map holds {len(tf)}")
        if "src_modules" in t and t["src_modules"] != len(rec.get("src_files", {})):
            findings.append(f"{label} totals.src_modules is {t['src_modules']}, the map holds "
                            f"{len(rec.get('src_files', {}))}")
        if "files_touched" in t and t["files_touched"] != len(tf) + len(rec.get("src_files", {})):
            findings.append(f"{label} totals.files_touched does not equal the record's own maps' union")
        if rec.get("lanes") and lane_files(rec, "src_files") != set(rec.get("src_files", {})):
            findings.append(f"the lane table and the {label} src_files map name different modules")

    # 5. the uncited census: which hardened modules no row cited. Lawful (a DECLARATION row owes no citation)
    #    and worth pinning -- but as a claim about the wave's own revision. Rows a later wave adds can only
    #    shrink the set; a module that leaves it gained a citation, and one that joins it had one deleted.
    live_cited = {(r.get("implementation") or {}).get("path") for r in record["rows"]
                  if r.get("implementation")} - {None}
    for label, rec in laneled:
        recorded = sorted(rec.get("uncited_modules", []))
        rh = rec.get("head")
        if not rh:
            continue
        cited_at = wave_cited_paths(rh)
        if cited_at is None:
            findings.append(f"{label}: the ledger blob at {rh[:9]} is unreadable, so its uncited census "
                            f"cannot be re-derived")
            continue
        expect = sorted(lane_files(rec, "src_files") - cited_at)
        if expect != recorded:
            findings.append(f"uncited_modules is stale at {rh[:9]}: that revision says {expect}, the record "
                            f"says {recorded}")
        lost = sorted(p for p in lane_files(rec, "src_files") - set(recorded) if p not in live_cited)
        if lost:
            findings.append(f"{label}: {lost} were cited at {rh[:9]} and no row cites them now -- a citation "
                            f"was deleted without a record saying so")
    for label, rec in laneled:
        for cite in rec.get("row_citations", []):
            row = next((r for r in record["rows"] if r["id"] == cite["row"]), None)
            if row is None or (row.get("implementation") or {}).get("path") != cite["path"]:
                findings.append(f"{cite['row']}: the {label} record cites a row whose implementation moved")
            elif row.get("evidence_tier") != cite["tier"]:
                findings.append(f"{cite['row']}: recorded tier {cite['tier']}, the ledger says "
                                f"{row.get('evidence_tier')} -- a tier moved without a wave record saying so")
    return findings


class WaveRecordCurrencyTest(unittest.TestCase):
    """A wave record is a claim about the tree, so the tree answers it."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.record = json.loads(LEDGER_PATH.read_text(encoding="utf-8"))

    def test_the_wave_records_reproduce_from_the_tree(self) -> None:
        self.assertEqual(wave_record_findings(self.record), [],
                         "the wave records do not reproduce against the tree they describe")

    def test_positive_control_the_wave_validator_can_pass(self) -> None:
        """Without a clean answer from the unmutated document, every red below is unfalsifiable."""
        self.assertEqual([], wave_record_findings(copy.deepcopy(self.record)))

    def mutated(self, mutate):
        record = copy.deepcopy(self.record)
        mutate(record)
        return record

    def test_a_mutated_method_count_goes_red(self) -> None:
        rel = sorted(self.record[WAVE_C_KEY]["test_files"])[0]
        findings = wave_record_findings(self.mutated(
            lambda r: r[WAVE_C_KEY]["test_files"][rel].update(methods_after=0)))
        self.assertTrue(any(rel in f for f in findings), findings)

    def test_a_removed_wave_c_method_goes_red_even_when_the_head_blob_matches(self) -> None:
        """The live half of law 1 stands on its own: a later wave may add methods, never subtract."""
        rel = sorted(self.record[WAVE_C_KEY]["test_files"])[0]
        published = self.record[WAVE_C_KEY]["test_files"][rel]["methods_after"]
        findings = wave_record_findings(self.record, live_counts={rel: published - 1})
        self.assertTrue(any(rel in f and "were removed" in f for f in findings), findings)

    def test_a_record_that_pins_no_head_revision_goes_red(self) -> None:
        findings = wave_record_findings(self.mutated(lambda r: r[WAVE_C_KEY].pop("head")))
        self.assertTrue(any("pins no head" in f for f in findings), findings)

    def test_a_phantom_test_file_goes_red(self) -> None:
        findings = wave_record_findings(self.mutated(
            lambda r: r[WAVE_C_KEY]["test_files"].__setitem__(
                "tests/simulation/test_oaif6_never_written.py",
                {"methods_before": 0, "methods_after": 7, "new_in_wave_c": True})))
        self.assertTrue(any("never_written" in f for f in findings), findings)

    def test_a_dropped_file_goes_red(self) -> None:
        rel = sorted(self.record[WAVE_C_KEY]["test_files"])[0]
        findings = wave_record_findings(self.mutated(
            lambda r: r[WAVE_C_KEY]["test_files"].pop(rel)))
        self.assertTrue(any(rel in f for f in findings),
                        f"dropping {rel} from the map must be visible: {findings}")

    def test_a_stale_wave_b_count_goes_red(self) -> None:
        rel = sorted(self.record[WAVE_B_KEY]["test_files"])[0]
        findings = wave_record_findings(self.mutated(
            lambda r: r[WAVE_B_KEY]["test_files"][rel].update(methods_after=
                                                              r[WAVE_B_KEY]["test_files"][rel]["methods_after"] + 3)))
        self.assertTrue(any(rel in f and "wave B" in f for f in findings), findings)

    def test_a_typed_total_instead_of_a_derived_one_goes_red(self) -> None:
        findings = wave_record_findings(self.mutated(
            lambda r: r[WAVE_C_KEY]["totals"].update(methods_added=1)))
        self.assertTrue(any("methods_added" in f for f in findings), findings)

    def test_an_unedited_module_added_to_the_uncited_census_goes_red(self) -> None:
        findings = wave_record_findings(self.mutated(
            lambda r: r[WAVE_C_KEY]["uncited_modules"].append("src/engineering/simulation/not_a_wave_c.py")))
        self.assertTrue(any("uncited_modules" in f for f in findings), findings)

    def test_a_tier_move_without_a_record_goes_red(self) -> None:
        cite = self.record[WAVE_C_KEY]["row_citations"][0]
        findings = wave_record_findings(self.mutated(
            lambda r: next(row for row in r["rows"] if row["id"] == cite["row"]).__setitem__(
                "evidence_tier", "VIRTUAL_WIRE_EVIDENCE" if cite["tier"] != "VIRTUAL_WIRE_EVIDENCE"
                else "METADATA_PROJECTION")))
        self.assertTrue(any("tier" in f for f in findings), findings)

    def test_a_base_cut_from_an_earlier_revision_goes_red(self) -> None:
        """The chain law stays a law after the ancestry rewrite, not a formality.

        Added 2026-12-30 (interoperability wave E). Wave E's base is a descendant of wave D's head rather
        than a SHA-prefix continuation of it, which is what forced the rewrite; this control proves the
        rewritten law still refuses a wave that claims to continue something it was not cut from. Wave D's
        own base is the counterexample: it is an ancestor of wave D's head, so pointing wave E at it is not
        ancestry, and the finding must name wave D.
        """
        findings = wave_record_findings(self.mutated(
            lambda r: r[WAVE_E_KEY].update(base=r[WAVE_D_KEY]["base"])))
        self.assertTrue(any("is not a descendant of wave D" in f for f in findings), findings)

    def test_an_unreadable_revision_is_a_measurement_failure_not_a_pass(self) -> None:
        """A base git cannot read must not silently satisfy the chain law."""
        findings = wave_record_findings(self.mutated(
            lambda r: r[WAVE_E_KEY].update(base="0000000000000000000000000000000000000000")))
        self.assertTrue(any("cannot measure whether base" in f for f in findings), findings)

    def test_a_wrong_wave_e_count_goes_red(self) -> None:
        """Wave E is checked by this instrument, so a false number in its record is refusable."""
        rel = sorted(self.record[WAVE_E_KEY]["test_files"])[0]
        findings = wave_record_findings(self.mutated(
            lambda r: r[WAVE_E_KEY]["test_files"][rel].update(methods_after=0)))
        self.assertTrue(any(rel in f and "wave E" in f for f in findings), findings)

    def test_a_wave_record_nobody_reads_goes_red(self) -> None:
        """Every dated wave block in the ledger must be inside WAVE_KEYS.

        Added 2026-12-30 (interoperability wave E). Waves B, C and D each arrived with a record and an
        instrument written for it; nothing anywhere said that the next wave has to join the tuple. That is
        the silent-failure shape this law exists to close: a record outside WAVE_KEYS is an unchecked claim,
        and the suite stays green while it rots. The census reads the ledger's own top-level keys, so a wave
        F that forgets to join goes red here rather than in review.
        """
        dated = {key for key in self.record
                 if re.match(r"^(implementation|test_hardening)_wave_[a-z]_2026-12-30$", key)}
        # Wave A is excluded by identity, not by a looser pattern, and the exclusion is a finding rather than
        # a pass: `implementation_wave_a_2026-12-30` predates the lane schema (it carries `targets` with
        # per-module `lines`, `test_methods` and a `strongest_citation`, and pins no `base`, `head` or
        # `test_files` map), so none of the five laws above can read it and its module censuses are
        # re-derived by nothing. Naming it here keeps that invisible in exactly one place, and a wave F that
        # joins the ledger without joining WAVE_KEYS still goes red on the set comparison.
        self.assertEqual(dated - set(WAVE_KEYS), {"implementation_wave_a_2026-12-30"},
                         "the ledger carries an unaccounted wave record this instrument never reads")
        self.assertEqual(set(WAVE_KEYS) - dated, set(),
                         "WAVE_KEYS names a record the ledger no longer carries")


if __name__ == "__main__":
    unittest.main()
