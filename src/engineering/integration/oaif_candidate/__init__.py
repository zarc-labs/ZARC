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
    SourceError,
    check_tree,
    load_source,
    parse_json,
    parse_yaml,
)

__all__ = [
    "CANONICALIZATION_PROFILE",
    "DIGEST_FORM",
    "SourceError",
    "canonical_bytes",
    "canonical_digest",
    "canonical_length",
    "check_tree",
    "load_source",
    "parse_json",
    "parse_yaml",
]
