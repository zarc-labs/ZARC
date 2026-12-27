# SPDX-License-Identifier: Apache-2.0
"""The pinned OAIF surface this build can see, and the declarations it can admit.

This module used to locate a sibling `OAIF` checkout through `OAIF_ROOT` and classify its
directory layout into `legacy` / `oaif200` / `unpinned_generation` / `incomplete`. That
classifier existed because there were four consumers and two layouts to tell apart. There is
one consumer now and the bytes it reads are installed beside this file, so surface resolution
means "hash-verify the vendored corpus and report what it declares" -- no environment
variable, no candidate roots, no layout inference, and no answer that depends on what else
happens to be checked out on the machine.

`validate_declaration` is the single admission route for a contract document. It runs the
structural subset in `validate.py` against the vendored schema for the document's kind, then
-- for an interface only -- the semantics `model.py` states that JSON Schema cannot. Nothing
in here grants approval: a clean result means the document is a well-formed *candidate* under
the pinned release, and every record this module returns carries `conformance_claim: NONE`.
"""
from __future__ import annotations

from typing import Any, Mapping

from engineering.integration.oaif import authority as auth
from engineering.integration.oaif.model import interface_findings, profile_registry
from engineering.integration.oaif.validate import ValidationError, validate

SURFACE_SCHEMA = "zarc.oaif-surface/2"

#: Document kinds with a vendored schema, keyed by the `model.py` kind name.
SCHEMAS = dict(auth.SCHEMA_ARTIFACTS)

#: The format token each kind declares at this release, measured from the vendored schemas and
#: examples rather than asserted: `interface.schema.json` carries
#: `x-oaif-grammar-identity = oaif/3.0.0`, the sibling documents carry `/4.0.0` tokens. A
#: document whose token maps to no kind is refused, never defaulted to "interface".
FORMAT_KINDS = {
    "oaif/3.0.0": "interface",
    "oaif.value/4.0.0": "value",
    "oaif.binding/4.0.0": "binding",
    "oaif.binding-catalog/4.0.0": "binding_catalog",
    "oaif.composition/4.0.0": "composition",
    "oaif.review-payload/4.0.0": "review_payload",
}


class SurfaceError(ValueError):
    """The pinned surface is unreadable, or a caller asked it for something it does not hold."""


def kind_of(document: Any) -> str:
    """The document kind a `format` token names, refusing an unmapped token."""
    if not isinstance(document, Mapping):
        raise SurfaceError("document must be an object to be classified")
    token = document.get("format")
    kind = FORMAT_KINDS.get(str(token))
    if kind is None:
        raise SurfaceError(f"unmapped format token {token!r}; the pinned release declares "
                           f"{', '.join(sorted(FORMAT_KINDS))}")
    return kind


def schema(kind: str) -> dict[str, Any]:
    """The vendored schema for a document kind, by `model.py` kind name."""
    if kind not in SCHEMAS:
        raise SurfaceError(f"no pinned schema is declared for document kind {kind!r}")
    return auth.schemas()[kind]


def example(relative: str) -> dict[str, Any]:
    """One vendored example document, parsed through the package's own read dialect."""
    if not relative.startswith("examples/"):
        raise SurfaceError(f"{relative} is not an example path in the pinned corpus")
    return auth.document(relative)


def load_surface(*, verify: bool = True) -> dict[str, Any]:
    """A digest-bound view of the pinned release: identity, paths, gates, authorization.

    `verify` re-hashes every vendored path. It defaults to on because a surface report that
    trusts the record without reading the bytes would describe an intent, not a build.
    """
    record = auth.authority()
    corpus = auth.verify_corpus(auth=record) if verify else None
    gates = auth.gate_comparison(auth=record)
    unresolved = list((corpus or {}).get("unresolved") or [])
    # `status`/`contracts` are the shape the negotiation facade consumes: a per-contract
    # schema digest is what an endpoint declares, so each document kind is pinned to the
    # vendored schema that defines it. The digest is read from the authority row and
    # re-hashed by `verify_corpus`, never quoted from the record alone.
    contracts = {
        kind: {"schema": {"exists": True, "path": f"contract/{relative}",
                          "sha256": record.row(relative).sha256}}
        for kind, relative in SCHEMAS.items() if relative in record.files}
    available = not unresolved and not record.findings
    return {
        "schema": SURFACE_SCHEMA,
        "status": "AVAILABLE" if available else "UNRESOLVED",
        "reason": None if available else f"pinned corpus unresolved: {', '.join(unresolved[:6])}",
        "contracts": contracts,
        "source": {"repository": record.repository, "commit": record.commit, "tree": record.tree},
        "release": record.release,
        "interface_format": record.interface_format,
        "profile": {"id": record.profile, "version": record.profile_version,
                    "rules": list(record.canonicalization_rules)},
        "limits": dict(record.limits),
        # `record_status` is the upstream/ZARC disposition axis from the record; `status` above is
        # whether this build can see verified content. Collapsing them would let a record that says
        # CANDIDATE_INTEGRATION read as an unavailable surface, or the reverse.
        "record_status": record.status,
        "scope": record.scope,
        "authorization": dict(record.authorization),
        "upstream_status": gates["upstream_status"],
        "upstream_gates": gates["upstream"],
        "gate_divergence": gates["divergent"],
        "counts": {"pinned": len(record.files), "executed": len(record.executed_paths),
                   "documented": len(record.documented_paths)},
        "schemas": sorted(SCHEMAS),
        "examples": [p for p in sorted(record.paths("examples/")) if p.endswith((".json", ".yaml", ".yml"))],
        "vectors": sorted(record.paths("conformance/vectors/")),
        "verification": None if corpus is None else {
            "status": corpus["status"], "verified": corpus["counts"]["verified"],
            "unresolved": corpus["unresolved"]},
        "findings": list(record.findings),
        "conformance_claim": "NONE",
    }


def surface_findings(surface: Mapping[str, Any]) -> list[str]:
    """Every reason this surface report should not be acted on as a verified answer."""
    findings = list(surface.get("findings") or [])
    verification = surface.get("verification")
    if verification is None:
        findings.append("surface was built without re-hashing the vendored corpus")
    elif verification.get("status") != "PASS":
        findings.append("vendored corpus does not verify: "
                        + ", ".join(verification.get("unresolved") or []))
    if surface.get("gate_divergence"):
        findings.append("authorization block diverges from the pinned upstream gate table: "
                        + ", ".join(surface["gate_divergence"]))
    return findings


def validate_declaration(document: Any, *, kind: str | None = None,
                         profiles: Mapping[str, Any] | None = None,
                         allow_unadmitted: bool = False) -> dict[str, Any]:
    """Admit one declaration under the pinned release, structurally then semantically.

    Returns a disposition rather than raising, so a caller can report the whole finding set.
    Only the interface grammar has semantics this package restates; the other kinds are checked
    structurally and say so, because advertising a semantic pass the code does not run is the
    failure this module exists to avoid.
    """
    try:
        resolved = kind or kind_of(document)
    except SurfaceError as exc:
        return {"status": "REFUSED", "reason": str(exc), "errors": [str(exc)], "findings": [],
                "kind": None, "conformance_claim": "NONE", "partial_conformance": False}
    try:
        errors = list(validate(document, schema(resolved), location="$"))
    except ValidationError as exc:
        errors = list(exc.errors)
    except Exception as exc:
        return {"status": "REFUSED", "kind": resolved, "errors": [f"{type(exc).__name__}: {exc}"],
                "findings": [], "conformance_claim": "NONE", "partial_conformance": False}
    if errors:
        return {"status": "INVALID", "kind": resolved, "errors": errors, "findings": [],
                "conformance_claim": "NONE", "partial_conformance": False}
    if resolved != "interface":
        return {"status": "VALID_CANDIDATE", "kind": resolved, "errors": [], "findings": [],
                "semantic_rules": "STRUCTURAL_ONLY", "conformance_claim": "NONE",
                "partial_conformance": False}
    try:
        table = profile_registry(auth.profiles() if profiles is None else profiles)
        findings = interface_findings(document, table, allow_unadmitted=allow_unadmitted)
    except Exception as exc:
        return {"status": "REFUSED", "kind": resolved, "errors": [f"{type(exc).__name__}: {exc}"],
                "findings": [], "conformance_claim": "NONE", "partial_conformance": False}
    return {"status": "VALID_CANDIDATE" if not findings else "SEMANTIC_FINDINGS",
            "kind": resolved, "errors": [], "findings": list(findings),
            "semantic_rules": "oaif/contract.py interface obligations",
            "conformance_claim": "NONE", "partial_conformance": False}


def candidate_comparison(surface: Mapping[str, Any], other: Mapping[str, Any]) -> dict[str, Any]:
    """Compare this build's surface against another report of the same shape.

    Answers "does the consumer on the other side see the same release", so the comparison is
    over the edition axes and authorization, not over file lists that can differ for reasons the
    release does not care about. A differing release or interface format is an incompatibility;
    so is a differing profile version, because that changes what a digest means.
    """
    axes = ("release", "interface_format")
    mismatched = [axis for axis in axes
                  if surface.get(axis) is not None and other.get(axis) is not None
                  and surface.get(axis) != other.get(axis)]
    left = (surface.get("profile") or {}).get("version")
    right = (other.get("profile") or {}).get("version")
    return {
        "compatible": not mismatched and left == right,
        "mismatched_axes": mismatched,
        "profile_version": {"left": left, "right": right},
        "left": {"release": surface.get("release"),
                 "commit": (surface.get("source") or {}).get("commit")},
        "right": {"release": other.get("release"),
                  "commit": (other.get("source") or {}).get("commit")},
        "authorization": {
            axis: {"left": (surface.get("authorization") or {}).get(axis),
                   "right": (other.get("authorization") or {}).get(axis)}
            for axis in sorted(set(surface.get("authorization") or {})
                               | set(other.get("authorization") or {}))},
        "conformance_claim": "NONE",
    }


def supported_members(document: Any) -> list[str]:
    """Member names a declaration advertises; empty for anything without a members map."""
    members = document.get("members") if isinstance(document, Mapping) else None
    return sorted(members) if isinstance(members, Mapping) else []


def pin_authority() -> dict[str, Any]:
    """The identity fields a consumer needs to state which release it resolved against."""
    record = auth.authority()
    return {"repository": record.repository, "commit": record.commit, "tree": record.tree,
            "release": record.release, "interface_format": record.interface_format,
            "profile": record.profile, "profile_version": record.profile_version,
            "status": record.status, "record": str(record.path)}


__all__ = ["FORMAT_KINDS", "SCHEMAS", "SURFACE_SCHEMA", "SurfaceError", "candidate_comparison",
           "example", "kind_of", "load_surface", "pin_authority", "schema",
           "surface_findings", "supported_members", "validate_declaration"]
