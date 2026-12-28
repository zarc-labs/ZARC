# SPDX-License-Identifier: Apache-2.0
"""Score the two published legs that the declaration path cannot reach.

`contracts.validate_declaration` is the admission route for a *contract declaration*: an
interface, value, binding, binding-catalog, composition or review-payload document. The OAIF 5.0.0
corpus also carries a release-gate record under the format token
``oaif.contract-release/1``, and its own binding scenarios turn on whether the contract a binding
pins is the contract that was reviewed. Neither question is a declaration-kind question, so neither
can be answered by adding a line to ``FORMAT_KINDS``: mapping a governance record into the
declaration table would run interface semantics over bytes that carry no members, and would make
"six document kinds with a model.py dataclass" true of a seventh kind that has none.

This module keeps the two legs separate and named.

``release_gate_findings`` compares a gate record against ``schemas/release-gates.schema.json``,
which the authority record pins. That schema states the admitted gate map as a ``const``, so the
comparison is a read of what upstream froze, not a rule invented here: a record whose
``design_baseline_freeze`` is anything other than ``FROZEN`` is refused by the pinned bytes.

``binding_review`` composes ``model.binding_disposition`` with the pin-resolution leg that function
cannot see. ``binding_disposition`` classifies member mappings from the binding alone and is right
to; a binding that pins a digest nobody reviewed is not a review record at all, so its status is
replaced rather than blended. An unresolved pin outranks a blocked mapping because the mapping was
graded against a contract this build cannot identify.

Nothing here authorizes anything. Both results carry an explicit no-effect field, and the ZARC-side
authorization stays whatever ``authority.json`` says it is.
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping

import engineering.integration.oaif.authority as auth
from engineering.integration.oaif.model import binding_disposition
from engineering.integration.oaif.validate import ValidationError, validate

#: The format token of upstream's own release-gate record, and the schema path that declares it.
#: Read from the vendored bytes: the schema pins this token as a ``const`` and the record carries it.
RELEASE_GATES_FORMAT = "oaif.contract-release/1"
RELEASE_GATES_SCHEMA = "schemas/release-gates.schema.json"


def release_gate_findings(document: Any, *, schema_doc: Mapping[str, Any] | None = None) -> list[str]:
    """Structural findings against the pinned release-gate schema, empty when the record matches."""
    schema_doc = auth.document(RELEASE_GATES_SCHEMA) if schema_doc is None else schema_doc
    try:
        errors = list(validate(document, schema_doc, location="$"))
    except ValidationError as exc:
        errors = list(exc.errors)
    return [str(error) for error in errors]


def release_gate_review(document: Any, *, auth_record: auth.Authority | None = None) -> dict[str, Any]:
    """Read one release-gate record: what it claims froze, and what ZARC may act on because of it.

    The two sides stay apart on purpose. Upstream's record can state that its design baseline is
    frozen while every ZARC gate remains withheld; a name present on both sides is reported as
    agreement about *different* records, never as a grant. ``authority.gate_comparison`` is the
    vendored-bytes leg of that same question and is not called here, because this function grades a
    document a caller is holding.
    """
    findings = release_gate_findings(document)
    record = auth_record or auth.authority()
    gates = document.get("gates") if isinstance(document, Mapping) else None
    gates = dict(gates) if isinstance(gates, Mapping) else {}
    return {
        "schema": "zarc.oaif5-release-gate-review/1",
        "format": document.get("format") if isinstance(document, Mapping) else None,
        "record_status": document.get("status") if isinstance(document, Mapping) else None,
        "design_baseline_freeze": gates.get("design_baseline_freeze"),
        "gates": gates,
        "status": "GATE_RECORD_CONSISTENT" if not findings else "GATE_RECORD_REFUSED",
        "findings": findings,
        # Measured, not assumed: the two vocabularies share no name, which is the structural reason a
        # `FROZEN` on the upstream side cannot be read across as a state on this one.
        "overlapping_gate_names": sorted(set(gates) & set(record.authorization)),
        "zarc_authorization": {name: record.authorization[name]
                               for name in sorted(record.authorization)},
        "zarc_effect": "NONE",
        "conformance_claim": "NONE",
    }


def binding_review(interface: Mapping[str, Any], binding: Mapping[str, Any], *,
                   resolved_digests: Iterable[str]) -> dict[str, Any]:
    """``model.binding_disposition`` plus the contract-pin leg the published pair turns on.

    `resolved_digests` is the digest set the caller actually holds -- for the corpus that is every
    document the pinned release publishes. It is a required argument because a default would decide
    the pin question by assumption, which is the failure this function exists to prevent.
    """
    pin = (binding.get("contract") or {}).get("sha256")
    known = set(resolved_digests)
    out = dict(binding_disposition(interface, binding))
    out["contract_pin"] = {"sha256": pin, "resolved": pin in known}
    if pin not in known:
        out["status"] = "CONTRACT_PIN_UNRESOLVED"
        out["blocked_required_members"] = []
        out["degraded_optional_members"] = []
        out["reason"] = ("the binding pins a contract this build cannot identify, so its member "
                         "mapping has nothing to be graded against")
    return out


__all__ = ["RELEASE_GATES_FORMAT", "RELEASE_GATES_SCHEMA", "binding_review", "release_gate_findings",
           "release_gate_review"]
