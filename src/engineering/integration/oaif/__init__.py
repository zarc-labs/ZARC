# SPDX-License-Identifier: Apache-2.0
"""The single OAIF 6.0.0 contract consumer in this repository.

One package, one pinned release, one authority. It replaces four era-named surfaces that
previously read the same external contract family through separate hierarchies
(`engineering.oaif2`, `integration.oaif_consumer`, `integration.oaif_candidate` and
`integration.oaif4`), each carrying its own revision pin. There is no compatibility shim here
and no second pin to fall back on: `authority.json` is the only statement of what is consumed,
and `oaif6_vendor.py --check` is the only way it changes.

The edition identities are deliberately distinct and must not be unified: release `6.0.0`,
interface format `oaif/3.0.0`, canonicalisation profile `oaif-canonical-json/1` at profile
version `4.0.0`, and upstream's own release-gates `candidate_version` `5.0.0`. Only the release
moved at `8db91c4f0`, and the re-key to `154a75858` moves no identity axis either -- measured, that
window differs on 14 upstream paths, eight of which this package pins, and it leaves `conformance/`,
`schemas/`, `grammar/`, `bindings/` and `extensions/` alone; `specification/core.md` still declares
the interface format literally as `oaif/3.0.0`, and the `edition6/` bundle carries its own separate
`oaif/6.0.0` format token.

What this package does, in one line each:

* `authority` -- reads `authority.json`, hash-verifies the vendored corpus behind it, and is the
  only place a digest of upstream content is stated.
* `canonical` / `yaml_subset` -- the read dialect and canonicaliser the profile defines.
* `validate` / `model` -- structural admission against the vendored schemas, then the semantics
  JSON Schema cannot state.
* `crosscheck` -- re-derives bytes, structure and semantics instead of trusting upstream's CI.
* `conformance` -- scores the 35 published vectors from installed package data.
* `contracts` / `consumer` / `capabilities` / `negotiation` / `observation` / `lifecycle` /
  `report` -- the live consumer surface over that pinned release.

Scope of what is offered, stated because the absence of the rest is the point: this package
validates declarations, canonicalises documents and scores the published corpus offline. OAIF
6.0.0 is a contract review candidate whose own governance records place runtimes, SDKs and
product qualification out of scope, so nothing here claims a transport, a runtime, a cutover,
a rights clearance or a release.
"""
from __future__ import annotations

# Two names are deliberately absent from this facade: `authority` and `crosscheck`/
# `validate`. Re-exporting a function under a submodule's own name shadows that
# submodule for every `from engineering.integration.oaif import <name>` inside the
# package, which is how the retired `engineering.oaif2` facade behaved. A package
# attribute named `authority` would shadow the submodule of the same name for every
# `from engineering.integration.oaif import authority` inside the package, which is how the
# retired `engineering.oaif2` facade worked. Callers who want the cached loader use
# `engineering.integration.oaif.authority.authority()`.
from engineering.integration.oaif.authority import (
    AUTHORITY_PATH,
    Authority,
    AuthorityError,
    CONTRACT,
    DigestMismatch,
    UnknownArtifact,
    artifact_bytes,
    document,
    gate_comparison,
    load,
    profiles,
    resolve,
    schemas,
    verify_corpus,
)
from engineering.integration.oaif.canonical import (
    InvalidContract,
    canonical,
    canonical_file,
    digest,
    load_document,
)
from engineering.integration.oaif.capabilities import advertise, member_availability
from engineering.integration.oaif.conformance import (
    NORMALIZATION_RULES,
    PROFILE,
    CorpusError,
    load_corpus,
    read_source,
    run_corpus,
    score_vector,
)
from engineering.integration.oaif.consumer import OaifConsumer
from engineering.integration.oaif.contracts import (
    SurfaceError,
    candidate_comparison,
    load_surface,
    validate_declaration,
)
from engineering.integration.oaif.crosscheck import authority_report, render
from engineering.integration.oaif.model import interface_findings, profile_registry
from engineering.integration.oaif.validate import ValidationError
from engineering.integration.oaif.yaml_subset import parse_yaml

__all__ = [
    "AUTHORITY_PATH",
    "Authority",
    "AuthorityError",
    "CONTRACT",
    "CorpusError",
    "DigestMismatch",
    "InvalidContract",
    "NORMALIZATION_RULES",
    "OaifConsumer",
    "PROFILE",
    "SurfaceError",
    "UnknownArtifact",
    "ValidationError",
    "advertise",
    "artifact_bytes",
    "authority_report",
    "candidate_comparison",
    "canonical",
    "canonical_file",
    "digest",
    "document",
    "gate_comparison",
    "interface_findings",
    "load",
    "load_corpus",
    "load_document",
    "load_surface",
    "member_availability",
    "parse_yaml",
    "profile_registry",
    "profiles",
    "read_source",
    "render",
    "resolve",
    "run_corpus",
    "score_vector",
    "schemas",
    "validate_declaration",
    "verify_corpus",
]
