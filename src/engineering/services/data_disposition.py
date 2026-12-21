# SPDX-License-Identifier: Apache-2.0
"""Bounded data-disposition reference (ZARC-ASR-027).

Models the approved disposition of retained product data, credentials and
identity bindings during selected replacement or decommissioning workflows. The
reference is synthetic: it holds no real data or keys and performs no physical
secure-erase. A disposition that requires an unavailable hardware method is
recorded OPEN with an explicit reason, never as completed. No result grants
authority; physical erasure and traceable production disposition remain external
obligations.
"""
from engineering.services.composition import is_valid_identifier, validate_exact_fields


class DispositionRejection(ValueError):
    """Refusal tied to the declared disposition constraint, not product authority."""


ITEM_FIELDS = ("item_id", "item_kind", "classification", "region")
ITEM_KINDS = ("retained_data", "credential", "identity_binding")
CLASSIFICATIONS = ("PUBLIC", "RESTRICTED", "SECRET")
MAX_DISPOSITIONS = 256


def _bounded(value):
    return type(value) is str and 0 < len(value) <= 80


class DataDisposition:
    """Policy-defined disposition with counted refusals and traceable records."""

    def __init__(self, *, owner, methods, hardware_methods, regions):
        if not is_valid_identifier(owner):
            raise DispositionRejection("owner must be a valid identifier")
        if type(methods) is not tuple or not methods or not all(type(m) is str for m in methods):
            raise DispositionRejection("methods must be declared approved disposition methods")
        hardware = tuple(hardware_methods)
        if not all(type(h) is str and h in methods for h in hardware):
            raise DispositionRejection("hardware methods must be declared disposition methods")
        if type(regions) is not tuple or not regions or not all(_bounded(r) for r in regions):
            raise DispositionRejection("regions must be declared regional identifiers")
        self._owner = owner
        self._methods = tuple(methods)
        self._hardware = frozenset(hardware)
        self._regions = tuple(regions)
        self._records = []
        self._refused = 0

    def _refuse(self, item_id, actor, reason):
        self._refused += 1
        raise DispositionRejection(reason)

    def dispose(self, item, *, method, actor, policy_ref, hardware_available=True):
        try:
            validate_exact_fields(item, ITEM_FIELDS, source="disposition-item")
        except ValueError as rejection:
            self._refuse(item.get("item_id") if type(item) is dict else None, actor, str(rejection))
        if not _bounded(item["item_id"]) or not _bounded(item["item_kind"]):
            self._refuse(item["item_id"], actor, "item identity must be recorded")
        if item["item_kind"] not in ITEM_KINDS:
            self._refuse(item["item_id"], actor, "unknown item kind")
        if item["classification"] not in CLASSIFICATIONS:
            self._refuse(item["item_id"], actor, "unknown classification")
        if item["region"] not in self._regions:
            self._refuse(item["item_id"], actor, "region is outside the declared regional policy")
        if method not in self._methods:
            self._refuse(item["item_id"], actor, "disposition method is not approved")
        if not _bounded(policy_ref):
            self._refuse(item["item_id"], actor, "a policy reference must be recorded")
        if not is_valid_identifier(actor):
            self._refuse(item["item_id"], actor, "actor must be a valid identifier")
        if item["classification"] == "SECRET" and actor != self._owner:
            self._refuse(item["item_id"], actor, "secret disposition requires the accountable owner")
        if len(self._records) >= MAX_DISPOSITIONS:
            self._refuse(item["item_id"], actor, "disposition capacity exceeded")
        if method in self._hardware and hardware_available is not True:
            state, reason = "OPEN", "HARDWARE_METHOD_UNAVAILABLE"
        else:
            state, reason = "COMPLETED", ""
        record = {"item_id": item["item_id"], "item_kind": item["item_kind"],
                  "classification": item["classification"], "method": method,
                  "policy_ref": policy_ref, "actor": actor, "state": state, "reason": reason}
        self._records.append(record)
        return {**record, "authority_granted": False, "hardware_effect": "NOT RUN",
                "acceptance": "NOT RUN"}

    def report(self):
        completed = sum(r["state"] == "COMPLETED" for r in self._records)
        opened = sum(r["state"] == "OPEN" for r in self._records)
        return {"schema": "zarc.data-disposition/1", "owner": self._owner,
                "dispositions": len(self._records), "completed": completed, "open": opened,
                "refused_count": self._refused, "authority_granted": False,
                "hardware_effect": "NOT RUN", "acceptance": "NOT RUN"}
