# SPDX-License-Identifier: Apache-2.0
"""OAIF 2.0.0 semantic core: the contract grammar ZARC can verify for itself.

This package reimplements the interoperability rules of the OAIF 2.0.0 review
candidate from its own specification, so ZARC can recompute contract digests
rather than trust a producer's claim. Everything is standard-library only by
deliberation: the parser admits the restricted YAML subset OAIF declares and
refuses the rest, because a permissive parser would accept documents the
contract format rejects and silently certify them.

The authority pin under ``docs/governance`` is the only source of expected
digests; ``authority.py`` refuses to resolve a path whose bytes do not match it
and reports an explicit unresolved state instead of degrading. Nothing here
asserts approval, release eligibility or consumer cutover: the candidate is
``CANDIDATE_NOT_AUTHORIZED`` and this package is reading infrastructure only.
"""
from engineering.oaif2.authority import (
    DigestMismatch,
    Pin,
    Unresolved,
    load_pin,
    resolve,
)
from engineering.oaif2.canonical import canonical, canonical_file, digest, load_document
from engineering.oaif2.crosscheck import authority_report, crosscheck, render
from engineering.oaif2.model import (
    Binding,
    Composition,
    Interface,
    ReviewPayload,
    ValueDocument,
    interface_findings,
    profile_registry,
)
from engineering.oaif2.validate import ValidationError, validate, validate_document
from engineering.oaif2.yaml_subset import InvalidContract, parse_yaml

__all__ = [
    "Binding",
    "Composition",
    "DigestMismatch",
    "Interface",
    "InvalidContract",
    "Pin",
    "ReviewPayload",
    "Unresolved",
    "ValidationError",
    "ValueDocument",
    "authority_report",
    "canonical",
    "canonical_file",
    "crosscheck",
    "digest",
    "interface_findings",
    "load_document",
    "load_pin",
    "parse_yaml",
    "profile_registry",
    "render",
    "resolve",
    "validate",
    "validate_document",
]
