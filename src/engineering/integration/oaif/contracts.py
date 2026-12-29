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

import engineering.integration.oaif.authority as auth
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


def schema_registry(*, kinds: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Alias-to-document map for the cross-file `$ref`s the vendored corpus actually uses.

    `review-payload.schema.json` references `value.schema.json` whole; that reference is only
    honest if it resolves to the digest-pinned bytes the authority record holds, so every alias
    here comes from a carrier read through `authority.schema_carrier`. Nothing is fetched and no
    path outside the pinned set is offered, which is what keeps a document-level reference from
    becoming a way to validate against unverified bytes.
    """
    registry: dict[str, Any] = {}
    record = auth.authority()
    for relative in (kinds or SCHEMAS).values():
        if relative not in record.files:
            # The same filter `load_surface` applies: a kind the pinned record does not carry
            # has no bytes to reference. A path that IS carried still runs the digest check, so
            # a corrupt carrier stays loud instead of being dropped from the registry here.
            continue
        document = auth.schema_carrier(relative, auth=record)
        if not isinstance(document, dict):
            continue
        for alias in filter(None, (relative, relative.rsplit("/", 1)[-1], document.get("$id"))):
            registry.setdefault(str(alias), document)
    return registry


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

    Every return states the same key set, including `semantic_rules`: the paired Studio reader
    (`studio/oaif5-admission-pair.mjs`, `DISPOSITION_KEYS`) reports an adverse verdict against
    those keys, and a disposition that stops early has to say which rule layer it stopped at
    (`NOT_REACHED`) rather than leave the reader to infer a meaning for an absent key.
    """
    try:
        resolved = kind or kind_of(document)
    except SurfaceError as exc:
        return {"status": "REFUSED", "reason": str(exc), "errors": [str(exc)], "findings": [],
                "kind": None, "semantic_rules": "NOT_REACHED", "conformance_claim": "NONE",
                "partial_conformance": False}
    try:
        errors = list(validate(document, schema(resolved), location="$",
                               registry=schema_registry()))
    except ValidationError as exc:
        errors = list(exc.errors)
    except Exception as exc:
        return {"status": "REFUSED", "kind": resolved, "errors": [f"{type(exc).__name__}: {exc}"],
                "findings": [], "semantic_rules": "NOT_REACHED", "conformance_claim": "NONE",
                "partial_conformance": False}
    if errors:
        return {"status": "INVALID", "kind": resolved, "errors": errors, "findings": [],
                "semantic_rules": "NOT_REACHED", "conformance_claim": "NONE",
                "partial_conformance": False}
    if resolved != "interface":
        return {"status": "VALID_CANDIDATE", "kind": resolved, "errors": [], "findings": [],
                "semantic_rules": "STRUCTURAL_ONLY", "conformance_claim": "NONE",
                "partial_conformance": False}
    try:
        table = profile_registry(auth.profiles() if profiles is None else profiles)
        findings = interface_findings(document, table, allow_unadmitted=allow_unadmitted)
    except Exception as exc:
        return {"status": "REFUSED", "kind": resolved, "errors": [f"{type(exc).__name__}: {exc}"],
                "findings": [], "semantic_rules": "NOT_REACHED", "conformance_claim": "NONE",
                "partial_conformance": False}
    return {"status": "VALID_CANDIDATE" if not findings else "SEMANTIC_FINDINGS",
            "kind": resolved, "errors": [], "findings": list(findings),
            "semantic_rules": "oaif/contract.py interface obligations",
            "conformance_claim": "NONE", "partial_conformance": False}


_ADMISSION_SCHEMA = "zarc-admission/1"
#: Digest-field sentinel: a document whose canonical bytes cannot be produced (non-finite float,
#: non-JSON-serializable object, ...) records this instead of a 64-hex digest. It is deliberately
#: not a hex string, so a reader can tell "no digest" from "a digest that happens to look odd".
_UNCANONICAL = "UNCANONICAL"
#: The characters a validate.py/model.py instance path may hold: `$`-rooted pointers plus the
#: dotted/indexed paths the semantic rules use (`members.<name>.<key>`, `connections[0]`).
_LOCATION_CHARS = frozenset("._[]<>")


def _looks_like_path(head: str) -> bool:
    """Whether the leading run of a refusal string is an instance path rather than prose."""
    if head.startswith("$"):
        return True
    if not head or not head[0].islower():
        return False
    return all(ch.isalnum() or ch in _LOCATION_CHARS for ch in head)


def _parse_location(detail: str) -> str:
    """The instance path a refusal string leads with, when it has one.

    ZARC carries no `jsonschema` dependency: `validate.py` emits every structural finding as the
    string `"<location>: <keyword>: <message>"` and `model.py` emits semantic objections as
    `"<path>: <rule>: <text>"`. So the location is the run of characters before the first `": "`,
    accepted only when it actually looks like a path (`$`-rooted, or a lowercase dotted/indexed
    name with no whitespace) -- a caller-supplied exception like ``"TypeError: ..."`` or a
    kind_of ``SurfaceError`` message carries no such path and yields ``""`` rather than a bogus one.
    """
    head = detail.split(": ", 1)[0]
    if head == detail or " " in head:  # no ": " separator, or a prose run -- not a path
        return head if head.startswith("$") else ""
    return head if _looks_like_path(head) else ""


def _digest_field(document: Any) -> str:
    """The 64-hex canonical SHA-256 of a document, or the refusal sentinel if it cannot canonicalise.

    Uses this package's own OAIF canonicaliser (`engineering.integration.oaif.canonical`, which is
    the same `core.md` section-2 profile `model.Interface.digest` and the contract pins already
    emit). It is byte-identical to `engineering.local_exchange.serialization.sha256_object` for any
    structurally valid declaration, so the companion Studio product computes the same value under
    either name -- and it stays inside the `integration` package, so it adds no cross-package import
    edge to the package-layering census. Never raises: a malformed subject is reported, not thrown.
    """
    from engineering.integration.oaif.canonical import digest
    try:
        return digest(document)
    except Exception:
        return _UNCANONICAL


def _leaf_differs(base: Any, edited: Any) -> bool:
    """Whether two non-container leaves have different canonical bytes.

    Comparing the canonical encoding is exactly the brief's "canonical value differs": it separates
    the Python-equal-but-distinct-JSON cases (``1`` vs ``True``, ``1`` vs ``1.0``) that a bare ``==``
    would miss. If a leaf cannot be canonicalised, fall back to type-aware equality so the diff
    still terminates on arbitrary input.
    """
    from engineering.integration.oaif.canonical import canonical
    try:
        return canonical(base) != canonical(edited)
    except Exception:
        if isinstance(base, bool) != isinstance(edited, bool):
            return True
        return base != edited


def _changed_paths(base: Any, edited: Any, prefix: str = "", depth: int = 0) -> list[str]:
    MAX_DEPTH = 512
    if depth > MAX_DEPTH:
        return [prefix]
    if isinstance(base, Mapping) and isinstance(edited, Mapping):
        out: list[str] = []
        for key in set(base) | set(edited):
            child = f"{prefix}.{key}" if prefix else str(key)
            if key in base and key in edited:
                out.extend(_changed_paths(base[key], edited[key], child, depth + 1))
            else:  # a document added or removed at this path counts as a change here
                out.append(child)
        return out
    if isinstance(base, list) and isinstance(edited, list):
        out = []
        for index in range(max(len(base), len(edited))):
            child = f"{prefix}.{index}" if prefix else str(index)
            if index < len(base) and index < len(edited):
                out.extend(_changed_paths(base[index], edited[index], child, depth + 1))
            else:
                out.append(child)
        return out
    if base is edited:
        return []
    return [prefix] if _leaf_differs(base, edited) else []


def _coerce_paths(values: Any) -> list[str]:
    """Sorted, de-duplicated list of string paths from a caller-supplied iterable."""
    if isinstance(values, (str, bytes)):
        return sorted({str(values)})
    try:
        return sorted({str(value) for value in values})
    except TypeError:
        return []


def _iter_findings(container: Any) -> list[str]:
    if isinstance(container, (list, tuple)):
        return [str(item) for item in container]
    if container in (None, ""):
        return []
    return [str(container)]


def _refusals_for(document: str, disposition: Any) -> list[dict[str, str]]:
    """Every refusal carried by one disposition, as status/error/finding provenance records."""
    out: list[dict[str, str]] = []
    if not isinstance(disposition, Mapping):
        return out
    errors = _iter_findings(disposition.get("errors"))
    findings = _iter_findings(disposition.get("findings"))
    if disposition.get("status") == "REFUSED":
        reason = disposition.get("reason")
        detail = str(reason) if reason else (errors[0] if errors else "the declaration was refused")
        out.append({"document": document, "origin": "status", "detail": detail,
                    "location": _parse_location(detail)})
    for error in errors:
        out.append({"document": document, "origin": "error", "detail": error,
                    "location": _parse_location(error)})
    for finding in findings:
        out.append({"document": document, "origin": "finding", "detail": finding,
                    "location": _parse_location(finding)})
    return out


def admission_envelope(base: Any, edited: Any, *, intended: Any = (), kind: str | None = None,
                       profiles: Mapping[str, Any] | None = None,
                       allow_unadmitted: bool = False) -> dict[str, Any]:
    """Wrap a base/edited declaration pair in a versioned, digest-bound admission envelope.

    This is the connective act WP13 row b measures as missing: Studio authors an interface
    declaration, ZARC admits it, and Studio reads the disposition back. `validate_declaration`
    already answers *whether* one document is a well-formed candidate; it carries no envelope
    identity, no subject digest, and no way to say "this edit touched only what it should". This
    function adds exactly those on top of the same admission route -- it calls `validate_declaration`
    for each document with the caller's `kind`/`profiles`/`allow_unadmitted` and returns the two
    disposition dicts verbatim under `dispositions`.

    The returned dict has a PINNED key set (a companion Studio reader is coded against it):
    ``schema``, ``base_digest``, ``edited_digest``, ``changed_paths``, ``intended_changes``,
    ``unintended_changes``, ``stable_unrelated``, ``dispositions``, ``refusals``,
    ``conformance_claim``, ``production_default_changed``, ``release``. `changed_paths` are dotted
    member paths (list index decimal, e.g. ``members.0.name``) whose canonical value differs; a
    top-level type change reports the root path ``""``. A digest field is ``"UNCANONICAL"`` when a
    document cannot be canonicalised. Nothing here grants approval: `conformance_claim` is
    ``"NONE"`` and `production_default_changed` is ``False`` regardless of how clean the result.

    **Never raises.** Like `validate_declaration`, a malformed / non-dict / unhashable / arbitrary
    input returns an envelope whose dispositions carry the refusal -- it does not throw. (The
    Studio-authored variant of this envelope, produced from a declaration authored by Studio's own
    code, arrives via the paired WP13 job; this module builds the base document from the
    ZARC-pinned corpus and derives the edited one by explicit single-member mutation.)
    """
    try:
        disposition_base = validate_declaration(base, kind=kind, profiles=profiles,
                                                allow_unadmitted=allow_unadmitted)
    except Exception as exc:  # defensive: validate_declaration is already non-raising
        disposition_base = {"status": "REFUSED", "kind": None, "errors": [f"{type(exc).__name__}: {exc}"],
                            "findings": [], "conformance_claim": "NONE", "partial_conformance": False}
    try:
        disposition_edited = validate_declaration(edited, kind=kind, profiles=profiles,
                                                  allow_unadmitted=allow_unadmitted)
    except Exception as exc:
        disposition_edited = {"status": "REFUSED", "kind": None, "errors": [f"{type(exc).__name__}: {exc}"],
                              "findings": [], "conformance_claim": "NONE", "partial_conformance": False}

    intended_changes = _coerce_paths(intended)
    try:
        changed_paths = sorted(set(_changed_paths(base, edited)))
    except Exception:
        changed_paths = [""]  # unknown structure: fail closed as "not stable", never pass falsely
    intended_set = set(intended_changes)
    unintended_changes = [path for path in changed_paths if path not in intended_set]

    return {
        "schema": _ADMISSION_SCHEMA,
        "base_digest": _digest_field(base),
        "edited_digest": _digest_field(edited),
        "changed_paths": changed_paths,
        "intended_changes": intended_changes,
        "unintended_changes": unintended_changes,
        "stable_unrelated": not unintended_changes,
        "dispositions": {"base": disposition_base, "edited": disposition_edited},
        "refusals": _refusals_for("base", disposition_base) + _refusals_for("edited", disposition_edited),
        "conformance_claim": "NONE",
        "production_default_changed": False,
        "release": getattr(auth, "RELEASE", None),
    }


def candidate_comparison(surface: Mapping[str, Any], other: Mapping[str, Any]) -> dict[str, Any]:
    """Compare this build's surface against another report of the same shape.

    Answers "does the consumer on the other side see the same release", so the comparison is
    over the edition axes and authorization, not over file lists that can differ for reasons the
    release does not care about. A differing release or interface format is an incompatibility;
    so is a differing profile version, because that changes what a digest means.

    An axis either side leaves out is not an agreement. Two reports that both omit everything used
    to compare `compatible: True` -- the comparison passed vacuously on empty input, which is the
    one result a negotiation facade must never print. A missing axis is named in `missing_axes`
    and makes the pair incompatible, so the reader can tell "both say 6.0.0" from "neither said".
    """
    axes = ("release", "interface_format")
    missing = [axis for axis in axes
               if surface.get(axis) is None or other.get(axis) is None]
    mismatched = [axis for axis in axes
                  if axis not in missing and surface.get(axis) != other.get(axis)]
    left = (surface.get("profile") or {}).get("version")
    right = (other.get("profile") or {}).get("version")
    missing_axes = missing + ([] if left is not None and right is not None else ["profile.version"])
    return {
        "compatible": not mismatched and not missing_axes and left == right,
        "mismatched_axes": mismatched,
        "missing_axes": missing_axes,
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


__all__ = ["FORMAT_KINDS", "SCHEMAS", "SURFACE_SCHEMA", "SurfaceError", "admission_envelope",
           "candidate_comparison", "example", "kind_of", "load_surface", "pin_authority", "schema",
           "schema_registry", "surface_findings", "supported_members", "validate_declaration"]
