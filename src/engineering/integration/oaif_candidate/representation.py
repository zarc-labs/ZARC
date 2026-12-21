# SPDX-License-Identifier: Apache-2.0
"""OAIF-declared canonical representation built on ZARC's single implementation.

OAIF 2.0.0 declares its digest profile in ``specification/core.md`` and
``oaif/contract.py`` as ``json.dumps(sort_keys=True, separators=(",", ":"),
ensure_ascii=False, allow_nan=False)`` encoded UTF-8, with the digest being the
SHA-256 of exactly those bytes and no trailing newline. That is byte-identical
to the canonicalization ZARC already maintains in
``engineering.local_exchange.serialization``, so this module re-exports it
rather than creating a second implementation. The committed layering model
admits the ``integration`` -> ``local_exchange`` edge as a downward dependency,
which is what makes the reuse legal here; the note to the contrary that once
sat in ``oaif_consumer.contracts.sha256_object`` predates that admission and
has since been replaced by the same re-export.

The profile is a declared OAIF profile. It is not RFC 8785 and no RFC 8785
conformance is claimed.
"""
from __future__ import annotations

from engineering.local_exchange.serialization import (
    CanonicalError,
    canonical_bytes,
    git_blob_sha1,
    sha256_input_set,
    git_blob_sha1_file,
    sha256_bytes,
    sha256_file,
)

CANONICALIZATION_PROFILE = (
    "oaif/2.0.0 declared profile: sorted keys, compact separators, "
    "ensure_ascii=False, allow_nan=False, UTF-8, sha256 of the exact bytes "
    "with no trailing newline; not RFC 8785"
)
DIGEST_FORM = "bare 64-character lowercase hexadecimal, unprefixed"


def canonical_digest(document) -> str:
    """Return OAIF's contract digest for a parsed document."""
    return sha256_bytes(canonical_bytes(document))


def canonical_length(document) -> int:
    return len(canonical_bytes(document))


__all__ = [
    "CANONICALIZATION_PROFILE",
    "DIGEST_FORM",
    "CanonicalError",
    "canonical_bytes",
    "canonical_digest",
    "canonical_length",
    "git_blob_sha1",
    "git_blob_sha1_file",
    "sha256_input_set",
    "sha256_bytes",
    "sha256_file",
]
