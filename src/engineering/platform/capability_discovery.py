# SPDX-License-Identifier: Apache-2.0
"""Capability discovery and enumeration from platform manifests (ZARC-PL-007, PL-010).

Discovers what capabilities a target declares, distinguishes available from
unavailable, and produces a discovery report suitable for support-matrix
generation and admission decisions. This module does not authenticate
capability claims or qualify hardware.
"""
import hashlib
import json
import re
from copy import deepcopy

from .platform_manifest import validate_manifest, manifest_sha256

SCHEMA = "zarc.capability-discovery/1"
MAX_TARGETS = 256


def _identity(value, field):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}", value):
        raise ValueError(f"invalid {field}")
    return value


def discover_capabilities(manifest, *, filter_capabilities=None):
    """Discover capabilities declared by a single platform manifest.

    Returns a discovery record listing available, unavailable and all
    declared capabilities with their status. If filter_capabilities is
    provided, only those capabilities are reported in the filtered view.
    """
    validate_manifest(manifest)
    caps = manifest["capabilities"]
    available = sorted(k for k, v in caps.items() if v is True)
    unavailable = sorted(k for k, v in caps.items() if v is not True)
    filtered = None
    if filter_capabilities is not None:
        if not isinstance(filter_capabilities, list) or not filter_capabilities:
            raise ValueError("filter_capabilities must be a non-empty list")
        for cap in filter_capabilities:
            _identity(cap, "filter capability")
        filtered = {
            "requested": sorted(filter_capabilities),
            "available": sorted(c for c in filter_capabilities if caps.get(c) is True),
            "unavailable": sorted(c for c in filter_capabilities if caps.get(c) is not True),
            "undeclared": sorted(c for c in filter_capabilities if c not in caps),
        }
    return {
        "schema": SCHEMA,
        "target_id": manifest["target_id"],
        "manifest_sha256": manifest_sha256(manifest),
        "isa": manifest["isa"],
        "board": manifest["board"],
        "execution_mode": manifest["execution_mode"],
        "total_declared": len(caps),
        "available": available,
        "unavailable": unavailable,
        "filtered": filtered,
        "scope": "discovery only; no qualification or authentication implied",
    }


def discover_fleet(manifests, *, filter_capabilities=None):
    """Discover capabilities across a fleet of platform manifests.

    Returns a fleet-level discovery summary with per-target records and
    an aggregate capability matrix.
    """
    if not isinstance(manifests, list) or not 1 <= len(manifests) <= MAX_TARGETS:
        raise ValueError("invalid fleet size")
    seen = set()
    records = []
    all_caps = set()
    for manifest in manifests:
        record = discover_capabilities(manifest, filter_capabilities=filter_capabilities)
        tid = record["target_id"]
        if tid in seen:
            raise ValueError(f"duplicate target in fleet: {tid}")
        seen.add(tid)
        all_caps.update(record["available"])
        all_caps.update(record["unavailable"])
        records.append(record)
    # Build aggregate matrix: for each capability, which targets have it available
    matrix = {}
    for cap in sorted(all_caps):
        available_on = []
        for record in records:
            if cap in record["available"]:
                available_on.append(record["target_id"])
        matrix[cap] = available_on
    return {
        "schema": "zarc.capability-discovery-fleet/1",
        "target_count": len(records),
        "capability_count": len(all_caps),
        "targets": [r["target_id"] for r in records],
        "per_target": records,
        "availability_matrix": matrix,
        "fleet_sha256": hashlib.sha256(json.dumps(
            [manifest_sha256(m) for m in manifests], sort_keys=True
        ).encode("ascii")).hexdigest(),
        "scope": "fleet discovery; no qualification or authentication implied",
    }


def generate_support_matrix(fleet_discovery, *, required_capabilities):
    """Generate a support matrix from fleet capability discovery.

    For each required capability, reports which targets support it.
    Targets missing any required capability are marked unsupportable.
    """
    if not isinstance(required_capabilities, list) or not required_capabilities:
        raise ValueError("required_capabilities must be a non-empty list")
    for cap in required_capabilities:
        _identity(cap, "required capability")
    matrix = fleet_discovery.get("availability_matrix", {})
    target_support = {}
    for tid in fleet_discovery.get("targets", []):
        supported = []
        for cap in required_capabilities:
            if tid in matrix.get(cap, []):
                supported.append(cap)
        missing = [c for c in required_capabilities if c not in supported]
        target_support[tid] = {
            "supported": sorted(supported),
            "missing": sorted(missing),
            "fully_supports": len(missing) == 0,
        }
    return {
        "schema": "zarc.support-matrix/1",
        "required_capabilities": sorted(required_capabilities),
        "target_support": target_support,
        "fully_supported_targets": sorted(
            tid for tid, info in target_support.items() if info["fully_supports"]
        ),
        "partially_supported_targets": sorted(
            tid for tid, info in target_support.items() if not info["fully_supports"]
        ),
        "scope": "derived from discovery; no qualification authority",
    }