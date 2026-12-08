"""Construct scoped third-party component outcome records for ENG-020."""
# SPDX-License-Identifier: MIT
from engineering.local_exchange.serialization import sha256_object

MAX_RECORDS = 1024
STATUSES = ("ADMITTED", "FAILED", "WITHDRAWN", "UNREVIEWED")


def _identifier(value):
    if (type(value) is not str or not 1 <= len(value) <= 120
            or any(not c.isascii() or not (c.isalnum() or c in "-_.") for c in value)):
        raise ValueError("invalid record identifier")
    return value


def _digest(value):
    if (type(value) is not str or len(value) != 64
            or any(c not in "0123456789abcdef" for c in value)):
        raise ValueError("invalid record fingerprint")
    return value


def _fields(value, expected):
    if type(value) is not dict or set(value) != set(expected):
        raise ValueError("unexpected record fields")


def build_component_outcome_register(inventory, *, expected_inventory_sha256):
    """Project supplied outcomes without endorsing or qualifying a product.

    The expected fingerprint must be supplied from outside the inventory.
    Integrity is not authentication; this function grants no admission or
    publication authority and does not verify the cited evidence contents.
    """
    _fields(inventory, ("schema", "edition", "records"))
    if inventory["schema"] != "zarc.component-outcome-input/1":
        raise ValueError("unsupported record schema")
    edition = _identifier(inventory["edition"])
    _digest(expected_inventory_sha256)
    if type(inventory["records"]) is not list or len(inventory["records"]) > MAX_RECORDS:
        raise ValueError("invalid component record inventory")

    rows = {}
    for item in inventory["records"]:
        _fields(item, ("component_id", "component_version", "artifact_sha256",
                       "profile", "profile_version", "scope_id", "fixture_version",
                       "limitations", "outcome", "evidence_sha256"))
        names = ("component_id", "component_version", "profile", "profile_version",
                 "scope_id", "fixture_version")
        for field in names:
            _identifier(item[field])
        _digest(item["artifact_sha256"])
        state = item["outcome"]
        if state not in STATUSES:
            raise ValueError("unsupported outcome")
        evidence = item["evidence_sha256"]
        if state == "UNREVIEWED":
            if evidence is not None:
                raise ValueError("unreviewed outcome cannot cite verdict evidence")
        else:
            _digest(evidence)
        limits = item["limitations"]
        if type(limits) is not list or not 1 <= len(limits) <= 32:
            raise ValueError("explicit scope limitations required")
        for limit in limits:
            _identifier(limit)
        if len(set(limits)) != len(limits):
            raise ValueError("duplicate scope limitation")
        key = tuple(item[field] for field in names)
        if key in rows:
            raise ValueError("duplicate exact component scope")
        rows[key] = {**{field: item[field] for field in names},
                     "artifact_sha256": item["artifact_sha256"],
                     "reported_outcome": state, "evidence_sha256": evidence,
                     "limitations": sorted(limits),
                     "evidence_verification": "NOT PERFORMED",
                     "project_endorsement": "NOT ASSERTED",
                     "commercial_endorsement": "NOT ASSERTED",
                     "product_qualification": "NOT ASSERTED",
                     "certification": "NOT ASSERTED",
                     "acceptance": "NOT RUN"}
    if sha256_object(inventory) != expected_inventory_sha256:
        raise ValueError("inventory fingerprint mismatch")
    record = {"schema": "zarc.component-outcome-register/1",
              "edition": edition, "inventory_sha256": expected_inventory_sha256,
              "records": [rows[key] for key in sorted(rows)],
              "authority": "CANDIDATE_PROJECTION_ONLY",
              "publication_authority": False, "admission_authority": False,
              "acceptance": "NOT RUN"}
    return {"record": record, "record_sha256": sha256_object(record)}
