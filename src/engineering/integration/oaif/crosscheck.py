# SPDX-License-Identifier: Apache-2.0
"""Independent recomputation of the pinned OAIF 2.0.0 contract digests.

The pin's `contract_digests` were produced by the reference implementation
against a verified clean checkout. This module reproduces each one from scratch
with ZARC's own restricted parser and canonicalizer, so agreement is evidence
about the format, not evidence that ZARC can import upstream's code: a producer
claiming a digest can be checked without trusting the producer or the reference.

Every pinned artifact byte is separately hash-verified through `authority.py`,
every pinned document is structurally validated against the pinned schema, and
each interface is re-checked semantically. The report is per-path, and the exit
status is nonzero on any divergence or unresolved source — a crosscheck that
cannot reach the pinned content has not verified anything.
"""
from __future__ import annotations

import hashlib
from typing import Any

# Submodule imports, not `from engineering.oaif2 import authority`: going through the
# package facade while __init__ imports this module makes the package and crosscheck a
# module-level cycle that only resolves by __init__ statement order.
import engineering.oaif2.authority as authority
import engineering.oaif2.model as model
from engineering.oaif2.canonical import digest, load_document
from engineering.oaif2.validate import validate

REPORT_SCHEMA = "zarc.oaif2.crosscheck/1"
PASS = "PASS"
DIVERGENT = "DIVERGENT"
UNRESOLVED = authority.UNRESOLVED
DOCUMENT_KINDS = {
    "oaif/2.0.0": "interface",
    "oaif.value/2.0.0": "value",
    "oaif.binding/2.0.0": "binding",
    "oaif.composition/2.0.0": "composition",
    "oaif.review-payload/2.0.0": "review_payload",
}


def _entry(pin: authority.Pin, relative: str, root, cache, fetch) -> dict[str, Any]:
    try:
        resolved = authority.resolve_path(pin, relative, root=root, cache=cache, fetch=fetch)
    except authority.DigestMismatch as exc:
        return {"path": relative, "state": DIVERGENT, "reason": str(exc)}
    except authority.AuthorityError as exc:
        return {"path": relative, "state": UNRESOLVED, "reason": str(exc)}
    return {"path": relative, "state": authority.RESOLVED, "source": resolved.source,
            "sha256": resolved.sha256, "size": resolved.size}


def crosscheck(
    *,
    pin: authority.Pin | None = None,
    root=None,
    cache=None,
    fetch: bool = False,
) -> dict[str, Any]:
    """Recompute every pinned digest and report per-path agreement."""
    try:
        record = pin or authority.load_pin()
    except authority.AuthorityError as exc:
        return {"schema": REPORT_SCHEMA, "status": UNRESOLVED, "reason": str(exc),
                "pin": {"path": str(authority.PIN_PATH), "sha256": None},
                "upstream": {"repository": authority.UPSTREAM_REPOSITORY, "revision": None,
                             "status": None},
                "findings": [], "diverged": [], "unresolved": [str(authority.PIN_PATH)],
                "paths": {}}

    artifacts = {relative: _entry(record, relative, root, cache, fetch)
                 for relative in record.paths()}
    unresolved = sorted(path for path, item in artifacts.items() if item["state"] != authority.RESOLVED)
    if unresolved:
        return {
            "schema": REPORT_SCHEMA, "status": UNRESOLVED,
            "upstream": {"repository": record.repository, "revision": record.revision,
                         "status": record.status},
            "pin": {"path": str(record.path), "sha256": _pin_sha256(record)},
            "findings": list(record.findings),
            "paths": artifacts,
            "unresolved": unresolved,
            "diverged": [],
            "reason": f"{len(unresolved)} pinned artifact(s) have no verifiable source",
        }

    sources = {path: item["source"] for path, item in sorted(artifacts.items())}
    diverged: list[dict[str, Any]] = []
    checked: dict[str, str] = {}
    for relative, expected in sorted(record.contract_digests.items()):
        content = authority.resolve(record, relative, root=root, cache=cache, fetch=fetch)
        try:
            computed = digest(load_document(content, relative))
        except Exception as exc:
            computed = f"REFUSED {type(exc).__name__}: {exc}"[:200]
        checked[relative] = computed
        if computed != expected:
            diverged.append({"path": relative, "expected": expected, "actual": computed})

    schemas = authority.schemas(record, root=root, cache=cache, fetch=fetch)
    registry = model.profile_registry(authority.profiles(record, root=root, cache=cache, fetch=fetch))
    structural: dict[str, list[str]] = {}
    semantic: dict[str, list[str]] = {}
    for relative in sorted(record.paths("examples/")):
        content = authority.resolve(record, relative, root=root, cache=cache, fetch=fetch)
        document = load_document(content, relative)
        kind = DOCUMENT_KINDS.get(str(document.get("format")))
        if kind is None:
            structural[relative] = [f"unmapped format {document.get('format')!r}"]
            continue
        errors = validate(document, schemas[kind], location="$")
        if errors:
            structural[relative] = errors
        if kind == "interface":
            findings = model.interface_findings(document, registry, allow_unadmitted=True)
            if findings:
                semantic[relative] = findings

    gates = authority.gate_comparison(record, root=root, cache=cache, fetch=fetch)
    identity = record.record["canonical_identity"]
    status = PASS if not diverged and not structural and not semantic else DIVERGENT
    return {
        "schema": REPORT_SCHEMA,
        "status": status,
        "pin": {"path": str(record.path), "sha256": _pin_sha256(record),
                "schema_id": record.record["schema"], "recorded": record.record.get("recorded")},
        "upstream": {"repository": record.repository, "revision": record.revision,
                     "status": record.status, "contract_format": record.contract_format,
                     "candidate_version": record.candidate_version},
        "canonical_identity": {"representation": identity.get("representation"),
                               "rfc8785_compatible": identity.get("rfc8785_compatible"),
                               "implementation": "engineering.oaif2",
                               "rules": list(identity.get("rules") or [])},
        "findings": list(record.findings),
        "artifacts": {"checked": len(artifacts), "verified": len(artifacts) - len(unresolved)},
        "digests": {"checked": len(checked), "agreed": len(checked) - len(diverged),
                    "diverged": diverged, "computed": checked,
                    "expected": {key: record.contract_digests[key]
                                 for key in sorted(record.contract_digests)}},
        "structural": {"checked": len(record.paths("examples/")), "invalid": structural},
        "semantic": {"checked": sum(1 for path in record.contract_digests), "findings": semantic},
        "profiles": {"format": "oaif.profiles/2", "core": "implicit",
                     "declared": sorted(registry), "obligations": {
                         name: list(registry[name].required_facets) for name in sorted(registry)}},
        "gates": {"divergent": gates["divergent"], "only_upstream": gates["only_upstream"],
                  "only_pin": gates["only_pin"], "consumer_cutover": record.gate("consumer_cutover"),
                  "release_authorization": record.gate("release_authorization"),
                  "normative_admission": record.gate("normative_admission")},
        "sources": sources,
        "unresolved": unresolved,
        "diverged": [item["path"] for item in diverged],
    }


def _pin_sha256(pin: authority.Pin) -> str | None:
    try:
        return hashlib.sha256(pin.path.read_bytes()).hexdigest()
    except OSError:
        return None


def authority_report(
    *,
    pin: authority.Pin | None = None,
    root=None,
    cache=None,
    fetch: bool = False,
    materialize: bool = False,
) -> dict[str, Any]:
    """Pin identity, per-artifact resolution state and gate agreement.

    This is the check that answers "is the pinned authority reachable and
    self-consistent" without recomputing contract digests, and it is the only
    place the revision-keyed cache is written.
    """
    try:
        record = pin or authority.load_pin()
    except authority.AuthorityError as exc:
        return {"schema": REPORT_SCHEMA, "status": UNRESOLVED, "reason": str(exc),
                "pin": {"path": str(authority.PIN_PATH), "sha256": None},
                "upstream": {"repository": authority.UPSTREAM_REPOSITORY, "revision": None,
                             "status": None},
                "findings": [], "artifacts": {"checked": 0, "verified": 0},
                "paths": {}, "unresolved": [str(authority.PIN_PATH)], "materialized": None}
    written = None
    if materialize:
        try:
            written = sorted(item.path for item in authority.materialize(
                record, cache=cache, root=root, fetch=fetch))
        except authority.AuthorityError as exc:
            return {**authority_report(pin=record, root=root, cache=cache, fetch=fetch),
                    "status": UNRESOLVED, "reason": str(exc), "materialized": None}
    artifacts = {relative: _entry(record, relative, root, cache, fetch)
                 for relative in record.paths()}
    blocked = sorted(path for path, item in artifacts.items() if item["state"] != authority.RESOLVED)
    try:
        gates = authority.gate_comparison(record, root=root, cache=cache, fetch=fetch)
    except authority.AuthorityError as exc:
        gates = {"error": str(exc), "divergent": [], "only_pin": [], "only_upstream": []}
        blocked.append("governance/release-gates.json")
    return {
        "schema": REPORT_SCHEMA,
        "status": PASS if not blocked else (DIVERGENT if gates.get("divergent") else UNRESOLVED),
        "pin": {"path": str(record.path), "sha256": _pin_sha256(record),
                "schema_id": record.record["schema"], "recorded": record.record.get("recorded")},
        "upstream": {"repository": record.repository, "revision": record.revision,
                     "status": record.status, "candidate_version": record.candidate_version,
                     "contract_format": record.contract_format},
        "findings": list(record.findings),
        "cache": {"root": str(cache or authority.default_cache_root()),
                  "revision_dir": str(authority.cache_dir(record.revision, cache))},
        "artifacts": {"checked": len(artifacts),
                      "verified": sum(1 for item in artifacts.values()
                                      if item["state"] == authority.RESOLVED)},
        "paths": artifacts,
        "materialized": sorted(written) if written is not None else None,
        "gates": {"divergent": gates.get("divergent", []),
                  "only_upstream": gates.get("only_upstream", []),
                  "only_pin": gates.get("only_pin", []),
                  "upstream_status": gates.get("upstream_status"),
                  "pin_status": record.status},
        "authorization": {name: record.gates[name] for name in sorted(record.gates)},
        "unresolved": sorted(set(blocked)),
    }


def render(report: dict[str, Any]) -> str:
    if "artifacts" not in report:
        lines = [f"OAIF 2.0.0 crosscheck: {report['status']}",
                 f"  pin           {report['pin']['path']}",
                 f"  upstream      {report['upstream']['repository']}"
                 f"@{report['upstream']['revision']}",
                 f"  reason        {report.get('reason', 'no verifiable pinned content')}",
                 f"  unresolved    {', '.join(report['unresolved']) or 'none'}"]
        return "\n".join(lines)
    lines = [
        f"OAIF 2.0.0 crosscheck: {report['status']}",
        f"  pin           {report['pin']['path']}",
        f"  upstream      {report['upstream']['repository']}@{report['upstream']['revision']}",
        f"  candidate     {report['upstream'].get('candidate_version')} "
        f"({report['upstream']['status']})",
        f"  artifacts     {report['artifacts']['verified']}/{report['artifacts']['checked']} verified",
        f"  digests       {report['digests']['agreed']}/{report['digests']['checked']} agreed",
        f"  structural    {report['structural']['checked'] - len(report['structural']['invalid'])}"
        f"/{report['structural']['checked']} valid",
        f"  semantic      {report['semantic']['checked'] - len(report['semantic']['findings'])}"
        f"/{report['semantic']['checked']} clean",
        f"  consumer      cutover={report['gates']['consumer_cutover']} "
        f"release={report['gates']['release_authorization']}",
    ]
    for path in report["diverged"]:
        entry = next(item for item in report["digests"]["diverged"] if item["path"] == path)
        lines.append(f"  DIVERGED      {path}: expected {entry['expected'][:16]}... "
                     f"got {entry['actual'][:16]}...")
    for path, errors in report["structural"]["invalid"].items():
        lines.append(f"  INVALID       {path}: {errors[0]}")
    for path, findings in report["semantic"]["findings"].items():
        lines.append(f"  SEMANTIC      {path}: {findings[0]}")
    for finding in report["findings"]:
        lines.append(f"  NOTE          {finding}")
    return "\n".join(lines)


__all__ = ["DIVERGENT", "DOCUMENT_KINDS", "PASS", "REPORT_SCHEMA", "UNRESOLVED",
           "authority_report", "crosscheck", "render"]
