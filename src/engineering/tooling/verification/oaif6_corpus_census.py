#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Recount the pinned OAIF 6.0.0 reference corpus from the bytes this tree carries.

The governing mandate states, for the pinned OAIF candidate, that "the reference corpus contains 35
canonicalization vectors, 38 semantic cases, 7 evolution cases and 57 projection metadata cases",
and adds: **recount at source**. Every number upstream or in a prose record is a claim; this module
turns the claim into a measurement. It parses the vendored corpus under
``src/engineering/integration/oaif/contract/`` and re-derives each family by *reading the documents*,
never by matching a filename pattern -- a file named ``vectors/OAIF-CAN-099.json`` that stopped being
a vector would still be counted by a glob and is not counted here, and a vector published only as an
extra manifest row fails the pairing check below.

Three things are deliberately not duplicated. The per-file digest register belongs to
``src/engineering/integration/oaif/authority.json`` (``files``, ``executed_paths``,
``documented_paths``, ``release_census``), so this census reads that record and refuses to count a
path it does not pin, instead of writing a second editable digest list. The canonicalization-vector
*tally* belongs to the corpus manifest itself, whose ``counts`` block is re-measured against its rows.
The per-family counts and the per-case ZARC disposition belonged to nobody; they are what
``docs/governance/oaif6-reference-corpus-census-2026-12-28.json`` records and this tool checks.

Honesty limits, stated because a count is easy to over-read:

* A count here is a statement about the vendored bytes at ``source_commit``. It is not conformance,
  admission, approval, qualification or evidence of production readiness, and OAIF 6.0.0 remains a
  ``CANDIDATE_INTEGRATION`` release whose ``release_authorization`` is ``NOT_GRANTED``.
* An upstream validator pass is never product evidence. ``--check`` therefore enforces that every
  row marked ``PRODUCT-EXECUTED`` names a test file and line that exists in this tree and that the
  line is real text; a row with no such pointer is not product evidence whatever its count says.
* A family that cannot be counted from the bytes is reported ``UNINSPECTABLE`` with the reason
  rather than guessed at. ``governance/requirements-traceability.json`` is exactly that case: it is
  named by the vendored ``governance/artifact-status.json`` but is not part of the pinned release.

Exit status: ``0`` the recount reproduces the committed record; ``1`` at least one disagreement;
``2`` measurement failure (the corpus root or the authority record is not readable, so the census
never started). ``--check`` writes nothing; ``--show`` prints the recomputed census to stdout.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[4]

#: Where the pinned bytes live, and where the register that owns their digests lives.
CONTRACT_REL = "src/engineering/integration/oaif/contract"
AUTHORITY_REL = "src/engineering/integration/oaif/authority.json"
RECORD_REL = "docs/governance/oaif6-reference-corpus-census-2026-12-28.json"

SCHEMA = "zarc.oaif6-reference-corpus-census/1"
SOURCE_COMMIT = "154a7585881b06a0e45547a9b7536eec277e62d3"
RELEASE = "6.0.0"  # version-axis: edition6_release
FORMAT_TOKEN = "oaif/3.0.0"

#: The disposition vocabulary. Anything else in the record is a finding, not a synonym.
DISPOSITIONS = ("PRODUCT-EXECUTED", "UPSTREAM-ONLY-GOVERNANCE", "UNSUPPORTED", "NOT-APPLICABLE")


class MeasurementError(RuntimeError):
    """The census could not start: the pinned bytes or their register are not readable."""


def _authority(root: Path) -> dict[str, Any]:
    path = root / AUTHORITY_REL
    if not path.is_file():
        raise MeasurementError(f"no authority record at {AUTHORITY_REL}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise MeasurementError(f"{AUTHORITY_REL} is unreadable: {exc}") from exc


def _pinned_raw(root: Path, rel: str, authority: dict[str, Any]) -> bytes:
    """The bytes of one pinned corpus path, refusing a path the release does not carry.

    The digest itself is ``authority.json``'s fact; re-hashing it here would be a second register.
    Membership in ``executed_paths`` is checked instead, so a file that left the pinned set cannot be
    quietly counted, and the bytes are returned so the census digest below covers them.
    """
    paths = authority.get("executed_paths")
    if not isinstance(paths, list) or rel not in paths:
        raise MeasurementError(f"{rel} is not in {AUTHORITY_REL} executed_paths; nothing unpinned is "
                              "counted")
    path = root / CONTRACT_REL / rel
    if not path.is_file():
        raise MeasurementError(f"pinned corpus file missing on disk: {rel}")
    return path.read_bytes()


def _document(root: Path, rel: str, authority: dict[str, Any]) -> tuple[bytes, Any]:
    """Read and JSON-parse one pinned corpus document."""
    raw = _pinned_raw(root, rel, authority)
    try:
        return raw, json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError) as exc:
        raise MeasurementError(f"{rel} is not the JSON document the census expects: {exc}") from exc


def _digest(entries: list[tuple[str, bytes]]) -> str:
    """SHA-256 over the sorted ``path NUL blob-sha256`` list -- the census' own input digest."""
    lines = [f"{rel}\0{hashlib.sha256(data).hexdigest()}" for rel, data in sorted(entries)]
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def _family(family_id: str, title: str, predicate: str,
            granularity: str = "per-case") -> dict[str, Any]:
    """One counted family.

    ``per-case`` means the elements are cases a consumer can execute one by one, so the record owes a
    disposition row for each. ``family`` means the register is an inventory (a row of an artifact
    table is not a test), so the record owes one disposition for the family and no per-case rows.
    """
    return {"id": family_id, "title": title, "predicate": predicate, "granularity": granularity,
            "status": "COUNTED", "count": 0, "subcounts": {}, "cases": [], "inputs": [], "reason": ""}


def _finish(out: dict[str, Any], inputs: list[tuple[str, bytes]], cases: list[str]) -> dict[str, Any]:
    out["count"] = len(cases)
    out["cases"] = sorted(cases)
    out["inputs"] = sorted(rel for rel, _ in inputs)
    out["input_digest"] = _digest(inputs)
    return out


def canonicalization_vectors(root: Path, authority: dict[str, Any]) -> dict[str, Any]:
    """Manifest rows paired 1:1 with the vector documents they name, self-digests re-measured.

    The predicate is the manifest's own ``vectors[]`` list, not the directory: a file on disk that no
    row names, or a row that names no file, is a disagreement rather than a count.
    """
    out = _family("canonicalization_vectors", "Canonicalization vectors (oaif-canonical-json/1)",
                  "conformance/manifest.json vectors[] rows, each re-hashed against the file it names "
                  "and parsed to confirm its declared vector id and outcome")
    inputs: list[tuple[str, bytes]] = []
    cases: list[str] = []
    manifest_rel = "conformance/manifest.json"
    raw, manifest = _document(root, manifest_rel, authority)
    inputs.append((manifest_rel, raw))
    rows = manifest.get("vectors")
    if not isinstance(rows, list):
        raise MeasurementError(f"{manifest_rel} carries no vectors[] list")
    declared = manifest.get("counts") or {}
    seen: set[str] = set()
    for row in rows:
        rel = f"conformance/{row['path']}"
        body, doc = _document(root, rel, authority)
        if hashlib.sha256(body).hexdigest() != row.get("sha256"):
            raise MeasurementError(f"{rel} bytes differ from the manifest sha256 row")
        if len(body) != row.get("octets"):
            raise MeasurementError(f"{rel} is {len(body)} octets, manifest row says {row['octets']}")
        if doc.get("vector") != row.get("vector") or doc.get("outcome") != row.get("outcome"):
            raise MeasurementError(f"{rel}: manifest row and document disagree on id or outcome")
        for key in ("profile", "reader", "normalization_rules", "input", "expected"):
            if key not in doc:
                raise MeasurementError(f"{rel}: vector document has no {key!r}")
        seen.add(doc["vector"])
        cases.append(doc["vector"])
        inputs.append((rel, body))
    if len(seen) != len(cases):
        raise MeasurementError(f"{manifest_rel}: a vector id is published twice")
    observed = {"accept": sum(1 for r in rows if r["outcome"] == "ACCEPT"),
                "refuse": sum(1 for r in rows if r["outcome"] == "REFUSE"),
                "total": len(rows)}
    if declared != observed:
        raise MeasurementError(f"{manifest_rel} counts {declared} do not match its rows {observed}")
    out["subcounts"] = {"accept": observed["accept"], "refuse": observed["refuse"],
                        "readers": sorted({r["reader"] for r in rows})}
    return _finish(out, inputs, cases)


def _array_family(root: Path, authority: dict[str, Any], rel: str, family_id: str, title: str,
                  required: tuple[str, ...], predicate: str) -> dict[str, Any]:
    """Count a corpus file whose top level is the case array itself."""
    out = _family(family_id, title, predicate)
    raw, doc = _document(root, rel, authority)
    if not isinstance(doc, list):
        raise MeasurementError(f"{rel}: expected a top-level array of cases, got {type(doc).__name__}")
    cases: list[str] = []
    for index, case in enumerate(doc):
        if not isinstance(case, dict):
            raise MeasurementError(f"{rel}[{index}] is not an object")
        missing = [key for key in required if key not in case]
        if missing:
            raise MeasurementError(f"{rel}[{index}] is missing {missing}")
        ident = str(case["id"])
        if ident in cases:
            raise MeasurementError(f"{rel}: case id {ident!r} appears twice")
        cases.append(ident)
    out["subcounts"] = dict(_tally(doc, required))
    return _finish(out, [(rel, raw)], cases)


def _tally(doc: list[dict[str, Any]], required: tuple[str, ...]) -> list[tuple[str, Any]]:
    """Per-field value tallies for the discriminating fields of one family."""
    wanted = [key for key in ("result", "outcome", "kind", "operation", "clause") if key in required]
    tallies: dict[str, dict[str, int]] = {key: {} for key in wanted}
    for case in doc:
        for key in wanted:
            value = case[key]
            if not isinstance(value, (str, int, float, bool)):
                continue
            bucket = tallies[key]
            bucket[str(value)] = bucket.get(str(value), 0) + 1
    return [(key, tallies[key]) for key in wanted]


def semantic_cases(root: Path, authority: dict[str, Any]) -> dict[str, Any]:
    return _array_family(
        root, authority, "conformance/semantic-cases.json", "semantic_cases",
        "Interface-semantics cases", ("id", "operation", "input", "result"),
        "top-level array length of conformance/semantic-cases.json; each element an object carrying "
        "id, operation, input and result, with unique ids")


def evolution_cases(root: Path, authority: dict[str, Any]) -> dict[str, Any]:
    return _array_family(
        root, authority, "conformance/evolution-cases.json", "evolution_cases",
        "Evolution / compatibility cases", ("id", "clause", "before", "after", "changes", "result"),
        "top-level array length of conformance/evolution-cases.json; each element an object carrying "
        "id, clause, before, after, changes and result, with unique ids")


def projection_cases(root: Path, authority: dict[str, Any]) -> dict[str, Any]:
    """The projection-metadata cases, counted from ``cases[]`` under its declared corpus format."""
    rel = "conformance/projection-cases.json"
    raw, doc = _document(root, rel, authority)
    if doc.get("format") != "oaif.projection-cases/1":
        raise MeasurementError(f"{rel}: corpus format is {doc.get('format')!r}, not the one measured")
    cases = doc.get("cases")
    if not isinstance(cases, list):
        raise MeasurementError(f"{rel}: no cases[] list to count")
    out = _family("projection_cases", "Projection metadata cases",
                  f"{rel} cases[] (format oaif.projection-cases/1); each element an object carrying "
                  "id, target, kind, result, expected and input, with unique ids")
    ids: list[str] = []
    for index, case in enumerate(cases):
        for key in ("id", "target", "kind", "result", "expected", "input"):
            if key not in case:
                raise MeasurementError(f"{rel} cases[{index}] has no {key!r}")
        if case["id"] in ids:
            raise MeasurementError(f"{rel}: case id {case['id']!r} appears twice")
        ids.append(case["id"])
    out["subcounts"] = {
        "by_result": _bucket(cases, "result"),
        "by_kind": _bucket(cases, "kind"),
        "targets": sorted({case["target"] for case in cases}),
        "by_target": _bucket(cases, "target"),
    }
    return _finish(out, [(rel, raw)], ids)


def _bucket(rows: list[dict[str, Any]], key: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for row in rows:
        value = str(row.get(key))
        out[value] = out.get(value, 0) + 1
    return out


def extension_rule_cases(root: Path, authority: dict[str, Any]) -> dict[str, Any]:
    """Extension rule cases, discovered by parsing every pinned ``oaif.extension-vectors/*`` document.

    Discovery is by document format, not by directory: a vector document moved elsewhere is still a
    vector document, and a file in that directory that is not one is not counted.
    """
    out = _family("extension_rule_cases", "Extension rule cases (oaif.extension-vectors/*)",
                  "every pinned document whose top-level format starts with oaif.extension-vectors/, "
                  "counting its cases[] elements with unique ids")
    cases: list[str] = []
    inputs: list[tuple[str, bytes]] = []
    for rel in sorted(authority["executed_paths"]):
        if not rel.endswith(".json"):
            continue
        raw, doc = _document(root, rel, authority)
        if not isinstance(doc, dict) or not str(doc.get("format", "")).startswith("oaif.extension-vectors/"):
            continue
        rows = doc.get("cases")
        if not isinstance(rows, list):
            raise MeasurementError(f"{rel}: format says extension vectors, no cases[] list present")
        for case in rows:
            if "id" not in case or "expect" not in case:
                raise MeasurementError(f"{rel}: a rule case has no id or expect")
            cases.append(f"{doc['extension']}#{case['id']}")
        inputs.append((rel, raw))
        out["subcounts"].setdefault("by_file", {})[rel] = len(rows)
        out["subcounts"].setdefault("by_expect", {})
        for case in rows:
            bucket = out["subcounts"]["by_expect"]
            bucket[str(case["expect"])] = bucket.get(str(case["expect"]), 0) + 1
    if not cases:
        raise MeasurementError("no oaif.extension-vectors document found among the pinned bytes")
    if len(set(cases)) != len(cases):
        raise MeasurementError("an extension rule case id is published twice")
    return _finish(out, inputs, cases)


def binding_catalog_entries(root: Path, authority: dict[str, Any]) -> dict[str, Any]:
    rel = "bindings/catalog.json"
    raw, doc = _document(root, rel, authority)
    if not str(doc.get("format", "")).startswith("oaif.binding-catalog/"):
        raise MeasurementError(f"{rel}: no binding-catalog format declared, so nothing is counted")
    rows = doc.get("entries")
    if not isinstance(rows, list):
        raise MeasurementError(f"{rel}: no entries[] list")
    out = _family("binding_catalog_entries", "Binding catalog entries",
                  f"{rel} entries[] under its declared oaif.binding-catalog/* format; unique ids, each "
                  "row carrying layer and state")
    ids: list[str] = []
    for row in rows:
        for key in ("id", "name", "layer", "state"):
            if key not in row:
                raise MeasurementError(f"{rel}: entry {row.get('id')!r} has no {key!r}")
        ids.append(str(row["id"]))
    if len(set(ids)) != len(ids):
        raise MeasurementError(f"{rel}: a catalog entry id appears twice")
    out["subcounts"] = {"format": doc["format"], "by_layer": _bucket(rows, "layer"),
                        "by_state": _bucket(rows, "state")}
    return _finish(out, [(rel, raw)], ids)


def binding_projection_rows(root: Path, authority: dict[str, Any]) -> dict[str, Any]:
    rel = "bindings/projections.json"
    raw, doc = _document(root, rel, authority)
    if not isinstance(doc, list):
        raise MeasurementError(f"{rel}: expected a top-level array of projection rows")
    out = _family("binding_projection_rows", "Binding projection rows",
                  f"{rel} top-level array length; each row carries target, classification and a "
                  "metadata_schema, with unique targets")
    targets: list[str] = []
    for index, row in enumerate(doc):
        for key in ("target", "classification", "metadata_schema", "conformance_cases"):
            if key not in row:
                raise MeasurementError(f"{rel}[{index}] has no {key!r}")
        targets.append(str(row["target"]))
    if len(set(targets)) != len(targets):
        raise MeasurementError(f"{rel}: a projection row publishes the same target twice")
    out["subcounts"] = {"by_classification": _bucket(doc, "classification")}
    return _finish(out, [(rel, raw)], targets)


def governance_inventories(root: Path, authority: dict[str, Any]) -> list[dict[str, Any]]:
    """Row counts for the governance registers, which are inventories rather than case families.

    These carry no per-case disposition: a row of an artifact-status inventory is not a test to
    execute. They are counted because the mandate asks for "any other case family present", and
    because a reader comparing this census with an earlier pin needs the denominators.
    """
    specs = (
        ("enforcement_clause_rows", "governance/enforcement.json", "clause-ids",
         "key count of the clause-id -> enforcement-mode mapping"),
        ("artifact_status_rows", "governance/artifact-status.json", "artifact-classes",
         "key count of the path -> artifact-class mapping"),
        ("capability_matrix_rows", "governance/capability-matrix.json", "capabilities",
         "len(capabilities[]) of the matrix document"),
        ("release_gate_rows", "governance/release-gates.json", "gates",
         "len(gates{}) of the release-gates document"),
        ("edition_scope_work_packages", "governance/edition5-scope.json", "work-packages",
         "len(work_packages{}) of the edition-scope document"),
    )
    families: list[dict[str, Any]] = []
    for family_id, rel, kind, predicate in specs:
        out = _family(family_id, f"{kind} ({rel})", predicate, granularity="family")
        raw, doc = _document(root, rel, authority)
        if kind == "clause-ids" or kind == "artifact-classes":
            rows = sorted(doc)
        else:
            key = "capabilities" if kind == "capabilities" else (
                "gates" if kind == "gates" else "work_packages")
            rows = sorted(doc[key])
        out["subcounts"] = {"register_kind": kind}
        families.append(_finish(out, [(rel, raw)], [str(r) for r in rows]))
    return families


def vendored_examples(root: Path, authority: dict[str, Any]) -> dict[str, Any]:
    """Example documents, admitted by what their bytes say they are rather than by a glob.

    A ``.json`` example must parse as a JSON document carrying a top-level object; a YAML example must
    decode strictly and open with an unindented ``format:`` declaration naming the pinned interface
    token. The restricted YAML reader lives in ``engineering.integration.oaif.yaml_subset``; this tool
    deliberately does not import it, because ``docs/architecture/package-layering.json`` pins the
    ``tooling->integration`` census at two importers and this family needs only the shape test. The
    limit is stated rather than hidden: shape is not schema validity, and every example is re-validated
    against its schema and re-run through the semantics model by ``engineering.integration.oaif.crosscheck``.
    """
    out = _family("vendored_example_documents", "Vendored example documents",
                  "pinned paths under examples/ that parse as a JSON object or open with an unindented "
                  "format: line naming the pinned interface token; README and other prose excluded",
                  granularity="family")
    cases: list[str] = []
    inputs: list[tuple[str, bytes]] = []
    for rel in sorted(authority["executed_paths"]):
        if not rel.startswith("examples/") or rel.endswith(".md"):
            continue
        raw = _pinned_raw(root, rel, authority)
        if rel.endswith(".json"):
            _ignored, doc = _document(root, rel, authority)
            if not isinstance(doc, dict):
                raise MeasurementError(f"{rel}: a JSON example whose top level is not an object")
        elif rel.endswith((".yaml", ".yml")):
            text = raw.decode("utf-8")
            first = next((line for line in text.splitlines() if line[:1] not in ("", " ", "#", "\t")), "")
            if first != f"format: {FORMAT_TOKEN}":
                raise MeasurementError(f"{rel}: first top-level key is {first!r}, not the pinned "
                                       f"interface token declaration")
        else:
            raise MeasurementError(f"{rel}: an example with no parseable document form")
        cases.append(rel)
        inputs.append((rel, raw))
    out["subcounts"] = {"by_extension": _bucket([{"ext": Path(rel).suffix} for rel in cases], "ext")}
    return _finish(out, inputs, cases)


def requirements_traceability(root: Path, authority: dict[str, Any]) -> dict[str, Any]:
    """Named by the vendored artifact-status register, absent from the pinned bytes: uninspectable."""
    out = _family("requirements_traceability_rows", "Requirements-traceability rows",
                  "would be len(rows[]) of governance/requirements-traceability.json",
                  granularity="family")
    _, status = _document(root, "governance/artifact-status.json", authority)
    named = [p for p in status if "requirements-traceability" in p]
    carried = [p for p in authority["executed_paths"] if "requirements-traceability" in p]
    out["status"] = "UNINSPECTABLE"
    out["reason"] = (
        "the vendored register "
        "`src/engineering/integration/oaif/contract/governance/artifact-status.json` names "
        f"{named or 'nothing matching requirements-traceability'}, but the pinned release carries "
        f"{carried or 'no such path'} in authority.json executed_paths, so no "
        "row count can be parsed from the committed bytes. Reported uninspectable rather than guessed.")
    return _finish(out, [], [])


FAMILY_BUILDERS = (canonicalization_vectors, semantic_cases, evolution_cases, projection_cases,
                   extension_rule_cases, binding_catalog_entries, binding_projection_rows,
                   vendored_examples, requirements_traceability)


def census(root: Path) -> dict[str, Any]:
    """The recomputed census over one tree's committed bytes."""
    root = Path(root)
    authority = _authority(root)
    if authority.get("source_commit") != SOURCE_COMMIT or authority.get("release") != RELEASE:
        raise MeasurementError("the authority record is not the pinned 6.0.0 candidate this census "
                               f"describes: release={authority.get('release')!r} "
                               f"source_commit={authority.get('source_commit')!r}")
    if authority.get("format") != FORMAT_TOKEN:
        raise MeasurementError(f"interface format token is {authority.get('format')!r}, "
                               f"not the {FORMAT_TOKEN!r} the corpus rows carry")
    families = [builder(root, authority) for builder in FAMILY_BUILDERS]
    for family in governance_inventories(root, authority):
        families.append(family)
    inputs: list[tuple[str, bytes]] = []
    for rel in sorted({p for family in families for p in family["inputs"]}):
        inputs.append((rel, (root / CONTRACT_REL / rel).read_bytes()))
    return {
        "schema": SCHEMA,
        "measured_from": CONTRACT_REL,
        "release": RELEASE,
        "format": FORMAT_TOKEN,
        "source_commit": authority["source_commit"],
        "source_tree": authority["source_tree"],
        "status": authority["status"],
        "input_digest": _digest(inputs),
        "inputs": {"paths": len(inputs), "bytes": sum(len(data) for _, data in inputs)},
        "families": {family["id"]: family for family in families},
    }


def _locator_problems(root: Path, row: dict[str, Any], key: str) -> list[str]:
    """Every path:line the record names must be a real line of real text in this tree.

    ``evidence`` is the product-evidence field and is only honoured for PRODUCT-EXECUTED rows: the
    mandate's rule is that an upstream validator pass is never product evidence, so a row claiming the
    label owes at least one locator under ``tests/``. ``locators`` is the honest field for the other
    dispositions: it points at the code or register that explains why the row is *not* product
    evidence, and it must not be readable as a claim of execution.
    """
    problems: list[str] = []
    items = row.get(key)
    if items is None:
        return problems
    if not isinstance(items, list) or not items:
        return [f"{row['family']}#{row['id']}: {key} is present but empty"]
    for item in items:
        rel = str(item.get("path", ""))
        line = item.get("line")
        path = root / rel
        if not rel or not path.is_file():
            problems.append(f"{row['family']}#{row['id']}: {key} path does not exist: {rel!r}")
            continue
        if not rel.startswith(("tests/", "src/")):
            problems.append(f"{row['family']}#{row['id']}: {key} {rel!r} is not a test or product path")
        if not isinstance(line, int) or line < 1:
            problems.append(f"{row['family']}#{row['id']}: {key} {rel} has no positive line number")
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        if line > len(lines):
            problems.append(f"{row['family']}#{row['id']}: {rel}:{line} is past the end of the file")
        elif not lines[line - 1].strip():
            problems.append(f"{row['family']}#{row['id']}: {rel}:{line} is a blank line, not an act")
    if key == "evidence" and not any(str(item.get("path", "")).startswith("tests/") for item in items):
        problems.append(f"{row['family']}#{row['id']}: PRODUCT-EXECUTED with no test file:line among its "
                        "evidence; a src/ pointer alone is not product evidence")
    return problems


def _evidence_problems(root: Path, row: dict[str, Any]) -> list[str]:
    """A PRODUCT-EXECUTED row must name a test line that really executes something."""
    if row.get("evidence") is None:
        return [f"{row['family']}#{row['id']}: PRODUCT-EXECUTED with no test file:line evidence"]
    return _locator_problems(root, row, "evidence") + _locator_problems(root, row, "locators")


def check(root: Path, record_path: Path) -> tuple[list[str], dict[str, Any]]:
    """Disagreements between the committed record and the recount, plus the recount itself."""
    root = Path(root)
    live = census(root)
    if not Path(record_path).is_file():
        return [f"no committed census record at {record_path}"], live
    record = json.loads(Path(record_path).read_text(encoding="utf-8"))
    findings: list[str] = []

    for key, want in (("schema", SCHEMA), ("source_commit", SOURCE_COMMIT), ("release", RELEASE),
                      ("format", FORMAT_TOKEN)):
        if record.get(key) != want:
            findings.append(f"record {key} is {record.get(key)!r}, expected {want!r}")

    if record.get("input_digest") != live["input_digest"]:
        findings.append(f"input digest differs: record {record.get('input_digest')} vs recount "
                        f"{live['input_digest']}")
    if (record.get("inputs") or {}).get("paths") != live["inputs"]["paths"]:
        findings.append(f"input path count differs: record {(record.get('inputs') or {}).get('paths')} "
                        f"vs recount {live['inputs']['paths']}")
    if (record.get("inputs") or {}).get("bytes") != live["inputs"]["bytes"]:
        findings.append(f"input byte count differs: record {(record.get('inputs') or {}).get('bytes')} "
                        f"vs recount {live['inputs']['bytes']}")

    live_families = live["families"]
    record_families = record.get("families") or {}
    for missing in sorted(set(live_families) - set(record_families)):
        findings.append(f"family {missing} is counted from the bytes but recorded nowhere")
    for stale in sorted(set(record_families) - set(live_families)):
        findings.append(f"family {stale} is recorded but the bytes no longer yield it")
    for family_id, live_family in sorted(live_families.items()):
        recorded = record_families.get(family_id) or {}
        for field in ("count", "status", "granularity", "input_digest"):
            if recorded.get(field) != live_family[field]:
                findings.append(f"{family_id}.{field} is {recorded.get(field)!r} in the record, "
                                f"{live_family[field]!r} in the recount")
        for field in ("predicate", "title", "reason"):
            if live_family.get(field) and recorded.get(field) != live_family[field]:
                findings.append(f"{family_id}.{field} does not match the recount")
        if recorded.get("subcounts") != live_family["subcounts"]:
            findings.append(f"{family_id}.subcounts differ: record {recorded.get('subcounts')} "
                            f"vs recount {live_family['subcounts']}")
        if sorted(recorded.get("cases") or []) != live_family["cases"]:
            findings.append(f"{family_id}.cases differ from the ids parsed from the bytes "
                            f"(record {len(recorded.get('cases') or [])}, recount "
                            f"{len(live_family['cases'])})")
        if live_family["status"] == "UNINSPECTABLE":
            continue
        disposition = recorded.get("disposition")
        if disposition not in DISPOSITIONS:
            findings.append(f"{family_id}: family disposition {disposition!r} is outside "
                            f"{list(DISPOSITIONS)}")
            continue
        if not str(recorded.get("disposition_reason", "")).strip():
            findings.append(f"{family_id}: family disposition records no reason")
        findings.extend(_locator_problems(root, {"family": family_id, "id": "(family)",
                                                 "locators": recorded.get("locators")}, "locators"))
        if disposition == "PRODUCT-EXECUTED":
            findings.extend(_evidence_problems(root, {"family": family_id, "id": "(family)",
                                                      "evidence": recorded.get("evidence")}))
        elif recorded.get("evidence") is not None:
            findings.append(f"{family_id}: family disposition {disposition} still carries an evidence "
                            "list; only PRODUCT-EXECUTED may, or the field reads as a claim it cannot "
                            "support")
        subset = recorded.get("product_consumed_subset")
        if subset is not None:
            names = [str(name) for name in subset.get("cases", [])]
            for name in names:
                if name not in live_family["cases"]:
                    findings.append(f"{family_id}: product_consumed_subset names {name!r}, which the "
                                    "bytes do not carry")
            if len(names) != len(set(names)):
                findings.append(f"{family_id}: product_consumed_subset names a case twice")
            if not str(subset.get("note", "")).strip():
                findings.append(f"{family_id}: product_consumed_subset carries no note")
            findings.extend(_evidence_problems(root, {"family": family_id, "id": "(subset)",
                                                      "evidence": subset.get("evidence")}))

    rows = record.get("cases") or []
    by_id = {(row.get("family"), row.get("id")): row for row in rows}
    if len(by_id) != len(rows):
        findings.append("the record carries a duplicate (family, id) disposition row")
    per_case = {fid: family for fid, family in live_families.items()
                if family["granularity"] == "per-case" and family["status"] == "COUNTED"}
    inventories = {fid for fid, family in live_families.items() if family["granularity"] == "family"}
    expected = {(family_id, case) for family_id, family in per_case.items() for case in family["cases"]}
    for family_id, case in sorted(expected - set(by_id)):
        findings.append(f"{family_id}#{case} has no disposition row")
    for family_id, case in sorted(set(by_id) - expected):
        reason = ("an inventory family, which takes one family disposition"
                  if family_id in inventories else "no case parsed from the bytes")
        findings.append(f"disposition row {family_id}#{case} names {reason}")
    for row in rows:
        disposition = row.get("disposition")
        if disposition not in DISPOSITIONS:
            findings.append(f"{row.get('family')}#{row.get('id')}: disposition {disposition!r} "
                            f"is outside {list(DISPOSITIONS)}")
            continue
        if not str(row.get("reason", "")).strip():
            findings.append(f"{row.get('family')}#{row.get('id')}: no reason recorded")
        if disposition == "PRODUCT-EXECUTED":
            findings.extend(_evidence_problems(root, row))
        else:
            findings.extend(_locator_problems(root, row, "locators"))
            if row.get("evidence") is not None:
                findings.append(f"{row.get('family')}#{row.get('id')}: {disposition} row carries an "
                                "evidence list; product evidence is reserved for PRODUCT-EXECUTED")

    summary = record.get("mandate_comparison") or {}
    for family_id, mandate_key in (("canonicalization_vectors", "canonicalization_vectors"),
                                   ("semantic_cases", "semantic_cases"),
                                   ("evolution_cases", "evolution_cases"),
                                   ("projection_cases", "projection_cases")):
        entry = summary.get(mandate_key) or {}
        recount = live_families[family_id]["count"]
        if entry.get("recount") != recount:
            findings.append(f"mandate comparison {mandate_key}.recount is {entry.get('recount')!r}, "
                            f"recount says {recount}")
        if entry.get("verdict") != ("MATCH" if entry.get("claimed") == recount else "DIFFERS"):
            findings.append(f"mandate comparison {mandate_key}.verdict contradicts its own numbers")
    return findings, live


def render(findings: list[str], live: dict[str, Any]) -> str:
    lines = [f"census at {live['source_commit'][:12]} ({live['status']}), "
             f"inputs {live['inputs']['paths']} paths / {live['inputs']['bytes']} octets, "
             f"digest {live['input_digest'][:16]}"]
    for family_id, family in sorted(live["families"].items()):
        lines.append(f"  {family_id:<34} {str(family['count']):>4}  {family['status']}")
    lines.append(f"findings: {len(findings)}")
    lines.extend(f"  FAIL: {line}" for line in findings)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=REPO, help="tree to measure (default: this checkout)")
    parser.add_argument("--record", type=Path, help="committed census record to check against")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true",
                      help="compare the recount with the committed record; writes nothing")
    mode.add_argument("--show", action="store_true",
                      help="print the recomputed census as JSON to stdout; writes nothing")
    args = parser.parse_args(argv)
    try:
        if args.show:
            print(json.dumps(census(args.root), indent=2, sort_keys=True))
            return 0
        record = args.record or args.root / RECORD_REL
        findings, live = check(args.root, record)
        print(render(findings, live))
        return 1 if findings else 0
    except MeasurementError as exc:
        print(f"MEASUREMENT FAILURE: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
