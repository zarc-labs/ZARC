# SPDX-License-Identifier: Apache-2.0
"""Bounded network-protection policy allocation reference (ZARC-NET-011).

Explicitly allocates, for each selected in-vehicle network protection path, the
protection standard reference, key lifecycle (rotation, expiry, revocation),
latency budget and unavailable-state failure policy. The reference is synthetic:
it negotiates nothing, measures no latency and validates no approved standard.
Independent conformance peer validation, timing assessment and approved
provider selection remain external obligations, reported NOT VERIFIED /
NOT MEASURED here; no allocation grants authority.
"""
import re

from engineering.local_exchange.serialization import sha256_object

STANDARD_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
EXPIRY_ACTIONS = ("refuse", "re-negotiate")
REVOCATION_HANDLING = ("check-crl", "check-ocsp", "owner-manual")
FAILURE_POLICIES = ("fail-closed", "degraded-declared", "owner-hold")
KEY_LIFECYCLE_FIELDS = ("rotation_ms", "expiry_action", "revocation_handling")
ALLOCATION_FIELDS = ("path_id", "standard", "key_lifecycle",
                     "latency_budget_ms", "failure_policy")
MAX_PATHS = 64
MAX_BUDGET_MS = 10000


class ProtectionAllocationRejection(ValueError):
    """Refusal tied to the declared allocation constraint, not product authority."""


def _identifier(value):
    return type(value) is str and STANDARD_PATTERN.fullmatch(value) is not None


def _exact(obj, keys):
    if type(obj) is not dict or set(obj) != set(keys):
        raise ProtectionAllocationRejection("unknown or missing allocation keys")


class NetworkProtectionAllocation:
    """Owner-declared per-path protection allocation with honest open states."""

    def __init__(self, *, owner):
        if not _identifier(owner):
            raise ProtectionAllocationRejection("owner must be a valid identifier")
        self._owner = owner
        self._allocations = {}
        self._refused = 0

    def _refuse(self, reason):
        self._refused += 1
        raise ProtectionAllocationRejection(reason)

    def allocate(self, allocation, *, actor):
        if actor != self._owner:
            self._refuse("allocation requires the declared owner")
        _exact(allocation, ALLOCATION_FIELDS)
        path_id = allocation["path_id"]
        if not _identifier(path_id):
            self._refuse("path identity must be valid")
        if path_id in self._allocations:
            self._refuse("path already allocated")
        standard = allocation["standard"]
        if not _identifier(standard):
            self._refuse("standard reference must be a declared identifier")
        lifecycle = allocation["key_lifecycle"]
        _exact(lifecycle, KEY_LIFECYCLE_FIELDS)
        rotation = lifecycle["rotation_ms"]
        if type(rotation) is not int or not 0 < rotation <= MAX_BUDGET_MS:
            self._refuse("rotation_ms must be a bounded positive integer")
        if lifecycle["expiry_action"] not in EXPIRY_ACTIONS:
            self._refuse("unknown expiry action")
        if lifecycle["revocation_handling"] not in REVOCATION_HANDLING:
            self._refuse("unknown revocation handling")
        budget = allocation["latency_budget_ms"]
        if type(budget) is not int or not 0 < budget <= MAX_BUDGET_MS:
            self._refuse("latency_budget_ms must be a bounded positive integer")
        if allocation["failure_policy"] not in FAILURE_POLICIES:
            self._refuse("unknown failure policy")
        if len(self._allocations) >= MAX_PATHS:
            self._refuse("allocation inventory is bounded")
        record = {"path_id": path_id, "standard": standard,
                  "key_lifecycle": dict(lifecycle),
                  "latency_budget_ms": budget,
                  "failure_policy": allocation["failure_policy"]}
        self._allocations[path_id] = record
        return {"schema": "zarc.network-protection-allocation/1",
                "allocation_sha256": sha256_object(record),
                "paths": len(self._allocations),
                "conformance": "NOT VERIFIED", "latency": "NOT MEASURED",
                "authority_granted": False, "acceptance": "NOT RUN"}

    def claim_conformance(self, path_id):
        self._refuse("independent conformance peer validation is an external obligation")

    def claim_measured_latency(self, path_id):
        self._refuse("timing assessment is an external obligation")

    def report(self):
        return {"schema": "zarc.network-protection-report/1", "owner": self._owner,
                "paths": len(self._allocations),
                "conformance": "NOT VERIFIED", "latency": "NOT MEASURED",
                "refused_count": self._refused, "authority_granted": False,
                "acceptance": "NOT RUN"}
