# SPDX-License-Identifier: Apache-2.0
"""Independent recomputation over the pinned OAIF 6.0.0 contract release.

The release publishes schemas, examples and a conformance corpus. This module refuses to take
any of that on trust and re-derives what it can with ZARC's own restricted reader:

1. **bytes** -- every path in ``authority.json`` is re-hashed from the vendored corpus, so a
   silent edit to a schema or a vector is a finding here rather than a changed build.
2. **structure** -- each vendored example is classified by its own ``format`` token and
   validated against the vendored schema for that kind, so "the examples satisfy the schemas
   they ship with" is measured, not inherited from upstream's CI.
3. **semantics** -- each interface example is re-run through `model.py`'s obligations, which are
   the parts of `specification/core.md` JSON Schema cannot state.
4. **authorization** -- the consumer-side dispositions are compared against the pinned upstream
   gate text, and any affirmative-authorisation word trips a finding.

The report is per-path, and the status is nonzero-equivalent on any divergence, refusal or
unresolved artifact: a crosscheck that could not read the content has verified nothing, and it
says so instead of degrading to a pass. Nothing here asserts conformance, admission, approval or
release eligibility; the corpus and the authority record both disclaim more than this can claim.
"""
from __future__ import annotations

import hashlib
from typing import Any

import engineering.integration.oaif.authority as auth
import engineering.integration.oaif.contracts as surface
from engineering.integration.oaif.canonical import (
    digest, load_document, load_edition6_payload, load_schema_carrier,
)

REPORT_SCHEMA = "zarc.oaif.crosscheck/2"
PASS = "PASS"
DIVERGENT = "DIVERGENT"
UNRESOLVED = "UNRESOLVED"


def _pin_sha256(record: auth.Authority) -> str | None:
    try:
        return hashlib.sha256(record.path.read_bytes()).hexdigest()
    except OSError:
        return None


def authority_report(*, record: auth.Authority | None = None) -> dict[str, Any]:
    """Pin identity, per-artifact resolution state and gate agreement.

    Answers "is the pinned authority reachable and self-consistent" without re-validating any
    document, which is the check a packaging gate wants and the one that used to be the only
    reason a sibling checkout had to exist.
    """
    try:
        loaded = record or auth.authority()
    except auth.AuthorityError as exc:
        return {"schema": REPORT_SCHEMA, "status": UNRESOLVED, "reason": str(exc),
                "record": {"path": str(auth.AUTHORITY_PATH), "sha256": None},
                "upstream": {"repository": auth.UPSTREAM_REPOSITORY, "commit": None,
                             "status": None},
                "artifacts": {"checked": 0, "verified": 0}, "paths": {},
                "unresolved": [str(auth.AUTHORITY_PATH)], "authorization": {}, "gates": {}}
    corpus = auth.verify_corpus(auth=loaded)
    gates = auth.gate_comparison(auth=loaded)
    unresolved = sorted(corpus["unresolved"])
    # The precedence is the report's, not a cosmetic ordering. An executed path that did not
    # verify leaves `corpus["status"]` unresolved, and `crosscheck` short-circuits on that: the
    # bytes downstream legs would re-validate are not the bytes the record pins, so the honest
    # answer is UNRESOLVED rather than a divergence claim computed over them. What must not read
    # as PASS is an unresolved path on the *other* leg -- a documented prose path whose bytes
    # disagree with the record -- because `crosscheck` reports that same measurement as DIVERGENT
    # from `base["unresolved"]`, and one corpus cannot be a pass in one published report and a
    # divergence in another.
    if gates["divergent"] or loaded.findings:
        status = DIVERGENT
    elif corpus["status"] != PASS:
        status = UNRESOLVED
    elif unresolved:
        status = DIVERGENT
    else:
        status = PASS
    return {
        "schema": REPORT_SCHEMA,
        "status": status,
        "record": {"path": str(loaded.path), "sha256": _pin_sha256(loaded)},
        "upstream": {"repository": loaded.repository, "commit": loaded.commit,
                     "tree": loaded.tree, "status": gates["upstream_status"],
                     "release": loaded.release, "interface_format": loaded.interface_format,
                     "profile": loaded.profile, "profile_version": loaded.profile_version},
        "limits": dict(loaded.limits),
        "findings": list(loaded.findings),
        "artifacts": corpus["counts"],
        "paths": corpus["paths"],
        "unresolved": corpus["unresolved"],
        "gates": gates,
        "authorization": dict(loaded.authorization),
        "scope": loaded.scope,
    }


def crosscheck(*, record: auth.Authority | None = None) -> dict[str, Any]:
    """Re-hash the pinned corpus, re-validate every example, re-run the interface semantics."""
    loaded = record or auth.authority()
    base = authority_report(record=loaded)
    if base["status"] == UNRESOLVED:
        return {**base,
                "digests": {"checked": 0, "computed": {}, "refused": {}, "not_documents": {},
                            "carriers": {}, "payloads": {},
                            "published_expectation": "NOT_REACHED"},
                "structural": {"checked": 0, "invalid": {}},
                "semantic": {"checked": 0, "findings": {}, "scope": "not reached"}}

    # Every executable contract document is canonicalised from its own bytes and the result
    # recorded, so a report names what was measured rather than restating an expectation it never
    # compared. Two classes of executed path are not contract documents and are reported as
    # themselves instead: a README beside a corpus directory, and a published case list whose
    # top level is a JSON array (`bindings/projections.json`, `conformance/semantic-cases.json`,
    # `conformance/evolution-cases.json`), which the read dialect refuses as a document.
    #
    # A declared JSON Schema carrier is read by the document route first, exactly like any other
    # path, and only a carrier that the document route actually refuses is re-read through the
    # narrow carrier route. So the exemption is per-file and evidence-driven, never a class the
    # report quietly spares: every carrier that canonicalises keeps its digest, and the one that
    # states a numeric bound as a JSON number -- which an instance document may not do -- is
    # recorded with the refusal it overrode.
    #
    # The Edition 6 example documents get the same per-file treatment on a different evidence
    # base: the exemption set is derived from the `example` fields of the vendored
    # `edition6/cases.json` (digest-pinned bytes, not a hand-typed list), the document route
    # still runs first, and only a refusal whose token the Edition 6 read law in
    # `edition6/LANGUAGE.md` explicitly allows as payload data -- finite float64 numbers -- is
    # re-read on the payload route. Five of the seven examples never reach it; the two that do
    # are recorded with the refusal they overrode and, like carriers, hold no canonical digest:
    # the instance-document rule of `specification/core.md` section 2 forbids float tokens in
    # canonical form, so an example whose payload carries them canonicalises to nothing honest.
    computed: dict[str, str] = {}
    refused: dict[str, str] = {}
    not_documents: dict[str, str] = {}
    carriers: dict[str, str] = {}
    payloads: dict[str, str] = {}
    carrier_paths = set(auth.schema_carriers(auth=loaded))
    payload_paths = set(auth.edition6_case_examples(auth=loaded))
    for relative in loaded.executed_paths:
        if not relative.endswith((".json", ".yaml", ".yml")):
            not_documents[relative] = "not a document extension"
            continue
        data: bytes | None = None
        try:
            data = auth.artifact_bytes(relative, auth=loaded)
            value = load_document(data, relative)
        except Exception as exc:
            detail = f"{type(exc).__name__}: {exc}"[:200]
            if "top-level document must be an object" in detail:
                not_documents[relative] = "JSON array at the top level; a case list, not a document"
                continue
            if data is None:
                refused[relative] = detail
                continue
            if relative in carrier_paths:
                try:
                    load_schema_carrier(data, relative)
                except Exception as carrier_exc:
                    refused[relative] = (f"{type(carrier_exc).__name__}: {carrier_exc}"
                                         f" (document route: {detail})")[:200]
                else:
                    carriers[relative] = f"read as a schema carrier after: {detail}"[:200]
                continue
            if relative in payload_paths:
                try:
                    load_edition6_payload(data, relative)
                except Exception as payload_exc:
                    refused[relative] = (f"{type(payload_exc).__name__}: {payload_exc}"
                                         f" (document route: {detail})")[:200]
                else:
                    payloads[relative] = f"read on the edition-6 payload route after: {detail}"[:200]
                continue
            refused[relative] = detail
            continue
        computed[relative] = digest(value)

    structural: dict[str, list[str]] = {}
    semantic: dict[str, list[str]] = {}
    checked = 0
    for relative in loaded.paths("examples/"):
        if not relative.endswith((".json", ".yaml", ".yml")):
            continue
        try:
            document = auth.document(relative, auth=loaded)
        except Exception as exc:
            structural[relative] = [f"unreadable: {type(exc).__name__}: {exc}"[:180]]
            continue
        checked += 1
        admission = surface.validate_declaration(document)
        if admission["status"] == "REFUSED":
            structural[relative] = admission["errors"]
        elif admission["status"] == "INVALID":
            structural[relative] = admission["errors"]
        elif admission["findings"]:
            semantic[relative] = admission["findings"]

    divergent = sorted(base["unresolved"])
    status = PASS if not divergent and not structural and not semantic and not refused \
        else DIVERGENT
    return {
        "schema": REPORT_SCHEMA,
        "status": status,
        "record": base["record"],
        "upstream": base["upstream"],
        "limits": base["limits"],
        "findings": base["findings"],
        "artifacts": base["artifacts"],
        "digests": {"checked": len(computed), "refused": refused, "computed": computed,
                    "not_documents": not_documents,
                    "carriers": carriers,
                    "payloads": payloads,
                    # The release publishes canonical digests for the 35 conformance vectors, which
                    # `conformance.py` scores, and no per-file canonical digest map for the rest of
                    # the corpus. So these values are reported as measured, not scored against a
                    # published expectation that does not exist.
                    "published_expectation": "NOT_PUBLISHED_FOR_CORPUS_FILES"},
        "structural": {"checked": checked, "invalid": structural},
        "semantic": {"checked": checked, "findings": semantic,
                     "scope": "interface documents only; other kinds are structural"},
        "gates": base["gates"],
        "authorization": base["authorization"],
        "unresolved": divergent,
        "diverged": [path for path in divergent],
        "conformance_claim": "NONE",
    }


def render_authority(report: dict[str, Any]) -> str:
    """Human-readable form of an :func:`authority_report`, which has no document legs.

    Separate from :func:`render` on purpose: an authority report says nothing about structural or
    semantic validity, and sharing a renderer is how a bytes-only pass starts being read as a
    contract pass.
    """
    if "upstream" not in report:
        return "\n".join([f"OAIF authority: {report['status']}",
                          f"  record       {report['record']['path']}",
                          f"  reason       {report.get('reason', 'the record is unreadable')}",
                          f"  unresolved   {', '.join(report['unresolved']) or 'none'}"])
    upstream = report["upstream"]
    counts = report["artifacts"]
    lines = [
        f"OAIF authority: {report['status']}",
        f"  record       {report['record']['path']}",
        f"  upstream     {upstream['repository']}@{upstream['commit']}",
        f"  tree         {upstream['tree']}",
        f"  release      {upstream['release']} (interface {upstream['interface_format']}, "
        f"profile {upstream['profile']}@{upstream['profile_version']})",
        f"  upstream     {upstream['status']}",
        f"  limits       source_bytes={report['limits']['source_bytes']} "
        f"json_depth={report['limits']['json_depth']} "
        f"json_nodes={report['limits']['json_nodes']}",
        f"  artifacts    {counts.get('verified')}/{counts.get('pinned')} verified, "
        f"{counts.get('not_shipped', 0)} not shipped, {len(report['unresolved'])} unresolved",
        f"  cutover      {report['authorization'].get('consumer_cutover')}",
        f"  admission    {report['authorization'].get('normative_admission')}",
        f"  rights       {report['authorization'].get('rights_clearance')}",
        f"  review       {report['authorization'].get('independent_review')}",
        f"  scope        {report['scope']}",
    ]
    for path in report["unresolved"]:
        lines.append(f"  UNRESOLVED   {path}")
    for finding in report["findings"]:
        lines.append(f"  NOTE         {finding}")
    return "\n".join(lines)


def render(report: dict[str, Any]) -> str:
    if "artifacts" not in report:
        return "\n".join([
            f"OAIF {report['schema']} crosscheck: {report['status']}",
            f"  record          {report['record']['path']}",
            f"  reason          {report.get('reason', 'the authority record is unreadable')}",
            f"  unresolved      {', '.join(report['unresolved']) or 'none'}"])
    upstream = report["upstream"]
    lines = [
        f"OAIF crosscheck: {report['status']}",
        f"  record          {report['record']['path']}",
        f"  upstream        {upstream['repository']}@{upstream['commit']}",
        f"  release         {upstream['release']} (interface {upstream['interface_format']}, "
        f"profile {upstream['profile']}@{upstream['profile_version']})",
        f"  upstream status {upstream['status']}",
        f"  artifacts       {report['artifacts'].get('verified')}/"
        f"{report['artifacts'].get('pinned')} verified",
        f"  canonicalised   {len(report['digests']['computed'])} document(s), "
        f"{len(report['digests']['refused'])} refused, "
        f"{len(report['digests'].get('not_documents') or {})} non-documents, "
        f"{len(report['digests'].get('carriers') or {})} schema carrier(s) read, "
        f"{len(report['digests'].get('payloads') or {})} edition-6 payload route document(s)",
        f"  structural      {report['structural']['checked'] - len(report['structural']['invalid'])}"
        f"/{report['structural']['checked']} valid",
        f"  semantic        {report['semantic']['checked'] - len(report['semantic']['findings'])}"
        f"/{report['semantic']['checked']} clean",
        f"  consumer        cutover={report['authorization'].get('consumer_cutover')} "
        f"admission={report['authorization'].get('normative_admission')} "
        f"rights={report['authorization'].get('rights_clearance')}",
    ]
    for path, error in sorted(report["digests"]["refused"].items()):
        lines.append(f"  REFUSED       {path}: {error}")
    for path, errors in sorted(report["structural"]["invalid"].items()):
        lines.append(f"  INVALID       {path}: {errors[0]}")
    for path, findings in sorted(report["semantic"]["findings"].items()):
        lines.append(f"  SEMANTIC      {path}: {findings[0]}")
    for path in report["unresolved"]:
        lines.append(f"  UNRESOLVED    {path}")
    for finding in report["findings"]:
        lines.append(f"  NOTE          {finding}")
    return "\n".join(lines)


__all__ = ["DIVERGENT", "PASS", "REPORT_SCHEMA", "UNRESOLVED", "authority_report", "crosscheck",
           "render", "render_authority"]
