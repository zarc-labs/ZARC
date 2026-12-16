# SPDX-License-Identifier: Apache-2.0
"""Offline delivery capacity planning; never uploads, bills or authorizes release."""

MAX_FILES = 10000
MAX_INT = (1 << 63) - 1


def quantity(value):
    if type(value) is not int or not 0 <= value <= MAX_INT:
        raise ValueError("invalid capacity quantity")
    return value


def plan(assets, *, limits, existing_storage_bytes, existing_delivery_bytes):
    """Use explicit local caps and pessimistic full downloads, including retries.

    Null limits/usage are unknown, never unlimited or zero. Each row represents
    one distinct retained file and its forecast full monthly retrieval count.
    Caller must independently review rights, provider terms and actual usage.
    """
    fields = {"asset_bytes", "storage_bytes", "monthly_delivery_bytes"}
    if type(limits) is not dict or set(limits) != fields:
        raise ValueError("invalid limit inventory")
    if type(assets) is not list or not 1 <= len(assets) <= MAX_FILES:
        raise ValueError("invalid asset inventory")
    for value in (*limits.values(), existing_storage_bytes, existing_delivery_bytes):
        if value is not None:
            quantity(value)
    names = set()
    storage = delivery = largest = 0
    for row in assets:
        if type(row) is not dict or set(row) != {"id", "bytes", "retrievals", "public_approved"}:
            raise ValueError("invalid asset record")
        name = row["id"]
        if type(name) is not str or not 1 <= len(name) <= 128 or name in names:
            raise ValueError("invalid or duplicate asset identity")
        names.add(name)
        size, count = quantity(row["bytes"]), quantity(row["retrievals"])
        if not size or type(row["public_approved"]) is not bool:
            raise ValueError("invalid asset size or disclosure state")
        storage += size
        delivery += size * count
        largest = max(largest, size)
    reasons = []
    if any(not row["public_approved"] for row in assets):
        reasons.append("UNAPPROVED_DISCLOSURE")
    values = {"asset_bytes": largest,
              "storage_bytes": None if existing_storage_bytes is None else storage + existing_storage_bytes,
              "monthly_delivery_bytes": None if existing_delivery_bytes is None else delivery + existing_delivery_bytes}
    for key in sorted(fields):
        if values[key] is None or limits[key] is None:
            reasons.append("UNKNOWN_" + key.upper())
        elif values[key] > limits[key]:
            reasons.append("EXCEEDS_" + key.upper())
    return {"schema": "zarc.hosting-capacity-plan/1", "new_storage_bytes": storage,
            "forecast_new_delivery_bytes": delivery, "projected": values,
            "limits": dict(limits), "reasons": reasons,
            "capacity_result": "HOLD" if reasons else "WITHIN_DECLARED_CAPS",
            "provider_terms": "NOT VERIFIED", "billing_authority": False,
            "publication_authority": False, "acceptance": "NOT RUN"}
