# SPDX-License-Identifier: Apache-2.0
"""Project finite diagnostic collections without claiming portable clock ordering."""
from copy import deepcopy
from hashlib import sha256

from engineering.local_exchange.serialization import sha256_object
from engineering.simulation.diagnostic_collection import collect_evidence, MAX_CAPTURE_BYTES
# This module carries no revision literal of its own: the OAIF identity it
# projects comes from engineering.simulation.oaif_review, a historical
# attestation of that review base and not the current authority. The single
# authority record a future re-pin lands on is named by
# src/engineering/tooling/verification/oaif_revision_authority.py.
from engineering.simulation.oaif_review import project_diagnostic_review


def capture_inventory(captures):
    """Bind capture bytes and declared loss, including unknown loss."""
    if type(captures) is not dict or len(captures) > 256:
        raise ValueError("invalid review capture inventory")
    inventory = {}
    total = 0
    for name, capture in captures.items():
        if (type(name) is not str or type(capture) is not dict
                or set(capture) != {"data", "lost"}
                or type(capture["data"]) is not bytes
                or (capture["lost"] is not None and
                    (type(capture["lost"]) is not int or not 0 <= capture["lost"] < 2**63))):
            raise ValueError("invalid review capture")
        total += len(capture["data"])
        if total > MAX_CAPTURE_BYTES:
            raise ValueError("aggregate capture budget exceeded")
        inventory[name] = {"sha256": sha256(capture["data"]).hexdigest(),
                           "lost": capture["lost"]}
    return inventory


def project_collection_review(captures, allocation, clocks, clock_domains, *,
                              expected_capture_inventory_sha256,
                              expected_allocation_sha256, expected_clocks_sha256,
                              expected_clock_domains_sha256):
    """Use existing collection and metadata admission, preserve both results.

    The declared local domains identify portable timestamps. Reference
    calibration, capture loss and interval precedence remain source evidence,
    not fields or guarantees of the portable diagnostic profile.
    """
    captures, allocation, clocks, clock_domains = deepcopy(
        (captures, allocation, clocks, clock_domains))
    inventory = capture_inventory(captures)
    if sha256_object(inventory) != expected_capture_inventory_sha256:
        raise ValueError("capture inventory digest mismatch")
    # Narrow the local allocation to the portable profile before collection.
    if (type(allocation) is not dict or not 1 <= len(allocation) <= 256
            or any(type(p) is not list or not 1 <= len(p) <= 32
                   for p in allocation.values())):
        raise ValueError("collection exceeds review allocation limit")
    evidence = collect_evidence(
        captures, allocation, allocation_sha256=expected_allocation_sha256,
        clocks=clocks, clocks_sha256=expected_clocks_sha256)
    source = evidence["record"]
    if source["capture_sources"] != inventory:
        raise ValueError("capture inventory changed")
    rows = [r for g in source["collection"]["correlations"] for r in g["records"]]
    if len(rows) > 4096:
        raise ValueError("portable diagnostic record limit")
    # Collection already checked source order. Its grouped output is sorted by
    # correlation; restore monotonic source/epoch order for the projection.
    # This is not a cross-source temporal ordering.
    rows.sort(key=lambda r: (r["source"], r["epoch"], r["monotonic_timestamp_ms"],
                             r["correlation_id"]))
    projected = project_diagnostic_review(
        rows, allocation, clock_domains,
        expected_records_sha256=sha256_object(rows),
        expected_allocation_sha256=expected_allocation_sha256,
        expected_clock_domains_sha256=expected_clock_domains_sha256)
    report = projected["record"]
    report["provenance"].update(
        capture_inventory_sha256=expected_capture_inventory_sha256,
        clocks_sha256=expected_clocks_sha256,
        collection_record_sha256=evidence["record_sha256"])
    report["source_summary"]["collection_evidence"] = source
    report["source_summary"]["portable_clock_order"] = "NOT ESTABLISHED"
    return {"record": report, "record_sha256": sha256_object(report)}
