# SPDX-License-Identifier: Apache-2.0
"""ZARC's independent reading of the pinned OAIF 2.0.0 candidate bytes.

Additive and non-authoritative. This package exists so that ZARC can reproduce
OAIF's declared canonical representation from ZARC code against ZARC's own
committed copy of the frozen candidate, instead of trusting an upstream checkout
that may be at another revision. It changes no authority:
``governance/release-gates.json`` at the pinned revision reads
``normative_admission NOT_APPROVED`` and ``consumer_cutover NOT_AUTHORIZED``, and
the authorized OAIF authority stays the existing ``REVIEW_ONLY`` pin in
``docs/oaif-review-pin.json``. Nothing here supersedes it.

Modules landed so far:

* ``source`` - bounded, strict reading of contract sources (OAIF2-004),
* ``representation`` - the OAIF-declared canonical representation, re-exported
  from ZARC's single canonicalization implementation.

READ-DIALECT AUTHORITY, designated 2026-12-19. ``source`` is the one ZARC
implementation of the ``specification/core.md:24`` read dialect: consumers import
``load_source`` / ``read_json_source`` / ``read_yaml_source`` from here, and
``engineering.tooling.verification.oaif_candidate_authority.loads`` now delegates to it
instead of holding a second copy of the rules. That designation is about the *dialect*,
not about the candidate's standing: it does not make this package normative, and it does
not change anything said above about ``NOT_APPROVED`` and ``NOT_AUTHORIZED``.
``tests/test_oaif200_read_dialect_differential.py`` gates the designation.

The bytes a verification reads are ``docs/upstream/oaif-2.0.0/``, committed by
``verification oaif-vendor`` and policed by ``tests/test_oaif_vendor_subset.py``.
No test in this path requires an OAIF checkout: a checkout is mutable, is often at
another revision, and does not exist in ZARC's CI at all.

Every status this package can emit is a review status. It asserts no conformance,
certification, qualification, approval or product acceptance; acceptance is NOT RUN.
"""
from engineering.integration.oaif_candidate.representation import (
    CANONICALIZATION_PROFILE,
    DIGEST_FORM,
    canonical_bytes,
    canonical_digest,
    canonical_length,
)
from engineering.integration.oaif_candidate.source import (
    READ_DIALECT_AUTHORITY,
    READ_DIALECT_CLAUSE,
    SourceError,
    check_tree,
    load_source,
    parse_json,
    parse_yaml,
    read_json_source,
    read_yaml_source,
)

__all__ = [
    "CANONICALIZATION_PROFILE",
    "DIGEST_FORM",
    "READ_DIALECT_AUTHORITY",
    "READ_DIALECT_CLAUSE",
    "SourceError",
    "canonical_bytes",
    "canonical_digest",
    "canonical_length",
    "check_tree",
    "load_source",
    "parse_json",
    "parse_yaml",
    "read_json_source",
    "read_yaml_source",
]
