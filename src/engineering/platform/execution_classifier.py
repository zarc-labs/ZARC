# SPDX-License-Identifier: Apache-2.0
"""Execution classification and unsupported-capability admission gate (ZARC-PL-007).

ZARC shall state unsupported target capabilities and classify admitted execution
as native, isolated integrated or external interoperability; never advertise
unsupported native ports. This module enforces that classification at the
manifest boundary and blocks admission when required capabilities are absent.
"""
import re
from copy import deepcopy

from .platform_manifest import validate_manifest, manifest_sha256, EXECUTION_MODES

SCHEMA = "zarc.execution-classification/1"
CLASSIFICATIONS = frozenset({"NATIVE", "ISOLATED_INTEGRATED", "EXTERNAL_INTEROP"})
MODE_TO_CLASS = {
    "native": "NATIVE",
    "isolated-integrated": "ISOLATED_INTEGRATED",
    "external-interop": "EXTERNAL_INTEROP",
}
MAX_ADMISSIONS = 512


def _identity(value, field):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}", value):
        raise ValueError(f"invalid {field}")
    return value


def classify_execution(manifest, *, required_capabilities=None):
    """Classify a platform manifest's execution mode and check capability availability.

    Returns a classification record. Raises ValueError when:
    - The manifest is structurally invalid.
    - The required-capability declaration is malformed.
    - The execution mode is unsupported.

    Missing or unavailable required capabilities produce a blocked result.
    None and an empty list both explicitly mean no required capabilities.
    This never promotes a classification to an admission claim; it reports
    what the manifest declares and whether required capabilities are met.
    """
    validate_manifest(manifest)
    mode = manifest["execution_mode"]
    if mode not in MODE_TO_CLASS:
        raise ValueError(f"unsupported execution mode: {mode}")
    classification = MODE_TO_CLASS[mode]
    caps = manifest["capabilities"]
    unavailable = []
    if required_capabilities is not None:
        if not isinstance(required_capabilities, list):
            raise ValueError("required_capabilities must be a list")
        for cap in required_capabilities:
            _identity(cap, "required capability")
            if cap not in caps or caps[cap] is not True:
                unavailable.append(cap)
    result = {
        "schema": SCHEMA,
        "target_id": manifest["target_id"],
        "manifest_sha256": manifest_sha256(manifest),
        "execution_mode": mode,
        "classification": classification,
        "declared_capabilities": sorted(caps.keys()),
        "available_capabilities": sorted(k for k, v in caps.items() if v),
        "unavailable_capabilities": sorted(k for k, v in caps.items() if not v),
        "admission_blocked": bool(unavailable),
        "missing_required": sorted(unavailable),
        "scope": "manifest declaration only; not an admission authority",
    }
    return result


def admit_or_block(manifest, *, required_capabilities=None):
    """Classify execution and return admission verdict.

    Returns {"schema": "zarc.admission-verdict/1", "admitted": bool, ...}.
    Admission is blocked when any required capability is unavailable.
    This is a programmatic gate, not a safety certification.
    """
    classification = classify_execution(manifest, required_capabilities=required_capabilities)
    blocked = classification["admission_blocked"]
    return {
        "schema": "zarc.admission-verdict/1",
        "target_id": classification["target_id"],
        "manifest_sha256": classification["manifest_sha256"],
        "classification": classification["classification"],
        "admitted": not blocked,
        "blocking_reason": "REQUIRED_CAPABILITY_UNAVAILABLE" if blocked else None,
        "missing_capabilities": classification["missing_required"],
        "scope": "programmatic gate; no physical or safety authority",
    }


def batch_classify(manifests, *, required_capabilities=None):
    """Classify a batch of platform manifests.

    Returns a list of classification records. Raises ValueError if the batch
    exceeds MAX_ADMISSIONS or contains duplicate target IDs.
    """
    if not isinstance(manifests, list) or not 1 <= len(manifests) <= MAX_ADMISSIONS:
        raise ValueError("invalid batch size")
    seen = set()
    results = []
    for manifest in manifests:
        classification = classify_execution(manifest, required_capabilities=required_capabilities)
        tid = classification["target_id"]
        if tid in seen:
            raise ValueError(f"duplicate target in batch: {tid}")
        seen.add(tid)
        results.append(classification)
    return results