# SPDX-License-Identifier: Apache-2.0
"""Candidate compatibility admission using two independently pinned VSS exports."""
from dataclasses import replace
import hashlib
import json

from .vss import VSS_5_MAPPING, admit_schema, verify_catalog_mapping

# Actual upstream release pair, not a declaration of approved compatibility.
RELEASE_PAIRS = {("4.2", "5.0"): (
    "https://github.com/COVESA/vehicle_signal_specification/releases/tag/v4.2",
    "https://github.com/COVESA/vehicle_signal_specification/releases/tag/v5.0",
)}


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("ambiguous catalog key")
        result[key] = value
    return result


def _catalog(raw, pin):
    if (type(raw) is not bytes or not 1 <= len(raw) <= 32*1024*1024
            or hashlib.sha256(raw).hexdigest() != pin):
        raise ValueError("catalog fingerprint mismatch")
    def invalid_constant(value):
        raise ValueError("invalid catalog numeric constant")
    try:
        result = json.loads(raw, object_pairs_hook=_unique, parse_constant=invalid_constant)
    except (UnicodeError, RecursionError, ValueError) as exc:
        raise ValueError("invalid catalog JSON") from exc
    if not isinstance(result, dict):
        raise ValueError("invalid catalog root")
    return result


def assess_release_pair(previous, candidate, *, versions, previous_sha256,
                        candidate_sha256):
    """Check selected mapping semantics against caller-pinned export bytes.

    The caller must independently verify artifact provenance. This function
    checks bytes and semantics; it grants neither profile approval nor
    physical signal authority.
    """
    if type(versions) is not tuple or versions not in RELEASE_PAIRS:
        raise ValueError("unsupported release pair")
    old = _catalog(previous, previous_sha256)
    new = _catalog(candidate, candidate_sha256)
    if previous_sha256 == candidate_sha256:
        raise ValueError("distinct release artifacts required")
    old_mapping = replace(VSS_5_MAPPING, catalog_version=versions[0])
    new_mapping = VSS_5_MAPPING
    verify_catalog_mapping(old_mapping, old)
    verify_catalog_mapping(new_mapping, new)
    report = admit_schema((old_mapping,), (new_mapping,))
    report.update(previous_sha256=previous_sha256,
                  candidate_sha256=candidate_sha256,
                  upstream_release_urls=RELEASE_PAIRS[versions],
                  artifact_provenance="NOT VERIFIED",
                  profile_approval="NOT RUN",
                  physical_signal_verification="NOT RUN",
                  scope="selected read-only low-beam command mapping")
    return report
