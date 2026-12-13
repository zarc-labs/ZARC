"""Bind retained selected memory watermarks to a reviewed ARM image."""
# SPDX-License-Identifier: MIT
import json

from .memory_image_evidence import reconcile_memory_image
from .memory_linker_evidence import DIGEST, digest, review_digest, unique_fields
from .memory_placement import LIMIT, disjoint, extent, fields, number, require, token
from engineering.simulation.ecu_resources import union_size

SCHEMA = "zarc.memory-runtime-review/1"
CAPTURE_SCHEMA = "zarc.memory-watermark-capture/1"
MAX_CAPTURE_BYTES = 2 * 1024 * 1024
MAX_SAMPLES = 4096


def reconcile_memory_runtime(review, *, expected_review_sha256, expected_source_commit,
                             inventory_bytes, linker_map_bytes, elf_bytes, capture_bytes,
                             expected_target, expected_profile, expected_image):
    """Reconcile selected reservations and observed samples, not capture authenticity.

    The externally pinned review names every selected reservation, the capture
    digest and its run identity. An in-image reservation must be wholly covered
    by writable virtual load ranges. An additional reservation must be disjoint
    from all static load ranges. Peaks are derived from retained samples, never
    from reserved space. Missing samples cannot establish a watermark.
    """
    fields(review, {"schema", "image_review", "run_id", "capture_sha256", "reservations"}, "runtime review")
    require(review["schema"] == SCHEMA and token(review["run_id"]), "invalid runtime review identity")
    require(type(expected_review_sha256) is str and DIGEST.fullmatch(expected_review_sha256)
            and review_digest(review) == expected_review_sha256, "runtime review digest mismatch")
    image_review = review["image_review"]
    image = reconcile_memory_image(
        image_review, expected_review_sha256=review_digest(image_review),
        expected_source_commit=expected_source_commit, inventory_bytes=inventory_bytes,
        linker_map_bytes=linker_map_bytes, elf_bytes=elf_bytes,
        expected_target=expected_target, expected_profile=expected_profile, expected_image=expected_image)
    plan = image_review["linker_review"]["plan"]
    banks = {bank["id"]: bank for bank in plan["banks"]}
    occupied = {name: [] for name in banks}
    writable = {name: [] for name in banks}
    for segment in image["load_segments"]:
        vbank = segment["virtual_bank"]
        if vbank is not None:
            start = segment["virtual_address"]
            interval = (start, start + segment["memory_bytes"])
            occupied[vbank].append(interval)
            if segment["flags"] & 2:
                writable[vbank].append(interval)
        if segment["load_bank"] is not None:
            start = segment["physical_address"]
            occupied[segment["load_bank"]].append((start, start + segment["file_bytes"]))
    def coverage(ranges, start, end):
        return union_size((max(a, start), min(b, end)) for a, b in ranges
                          if max(a, start) < min(b, end))

    reservations = review["reservations"]
    require(type(reservations) is list and 1 <= len(reservations) <= LIMIT, "invalid reservation inventory")
    by_id, ranges = {}, []
    for row in reservations:
        fields(row, {"id", "bank", "kind", "address", "bytes", "allocation"}, "reservation")
        name, bank_id = row["id"], row["bank"]
        require(token(name) and name not in by_id and token(bank_id) and bank_id in banks,
                "invalid or duplicate reservation identity")
        require(row["kind"] in ("stack", "heap", "pool") and row["allocation"] in ("in-image", "additional"),
                "unsupported reservation kind or allocation")
        bank = banks[bank_id]
        require(bank["available"] and bank["kind"] != "flash" and bank["flags"]["writable"] and
                (bank["startup_dependency"] is None or bank["startup_dependency"] in plan["startup_dependencies"]),
                "reservation bank unavailable or not writable")
        start, end = extent(row, name)
        require(bank["address"] <= start < end <= bank["address"] + bank["bytes"], "reservation outside bank")
        disjoint(ranges, start, end, "runtime reservation")
        if row["allocation"] == "in-image":
            require(coverage(writable[bank_id], start, end) == row["bytes"],
                    "in-image reservation not fully covered by writable VMA")
        else:
            require(coverage(occupied[bank_id], start, end) == 0,
                    "additional reservation overlaps static image")
            occupied[bank_id].append((start, end))
        by_id[name] = row

    pin = review["capture_sha256"]
    require(type(pin) is str and DIGEST.fullmatch(pin) and type(capture_bytes) is bytes
            and 0 < len(capture_bytes) <= MAX_CAPTURE_BYTES and digest(capture_bytes) == pin,
            "runtime capture digest or size mismatch")
    capture = json.loads(capture_bytes.decode("utf-8"), object_pairs_hook=unique_fields)
    fields(capture, {"schema", "source_commit", "elf_sha256", "target", "profile", "image",
                     "run_id", "reservations_sha256", "regions"}, "runtime capture")
    require(capture["schema"] == CAPTURE_SCHEMA and capture["source_commit"] == expected_source_commit
            and capture["elf_sha256"] == image["elf_sha256"] and capture["run_id"] == review["run_id"]
            and (capture["target"], capture["profile"], capture["image"]) ==
                (expected_target, expected_profile, expected_image)
            and capture["reservations_sha256"] == review_digest(reservations),
            "runtime capture identity mismatch")
    rows = capture["regions"]
    require(type(rows) is list and len(rows) <= len(reservations), "invalid capture inventory")
    observed = {}
    for row in rows:
        fields(row, {"region", "reserved_bytes", "used_bytes_samples"}, "watermark")
        name = row["region"]
        require(token(name) and name in by_id and name not in observed, "unknown or duplicate watermark region")
        require(number(row["reserved_bytes"], 1) and row["reserved_bytes"] == by_id[name]["bytes"],
                "watermark reservation mismatch")
        samples = row["used_bytes_samples"]
        require(type(samples) is list and 1 <= len(samples) <= MAX_SAMPLES
                and all(number(sample) for sample in samples), "invalid watermark samples")
        peak = max(samples)
        observed[name] = {"sample_count": len(samples), "observed_peak_bytes": peak,
                          "exceeds_reservation": peak > row["reserved_bytes"]}
    region_report = []
    for name, row in sorted(by_id.items()):
        region_report.append({**row, **observed.get(name, {
            "sample_count": 0, "observed_peak_bytes": None, "exceeds_reservation": None})})
    bank_report = []
    for row in image["bank_accounting"]:
        name = row["bank"]
        total = union_size(occupied[name])
        capacity = row["declared_available_bytes"]
        bank_report.append({**row, "selected_occupied_bytes": total,
                            "additional_reserved_bytes": total - row["static_load_bytes"],
                            "remaining_after_selected_reservations": capacity - total,
                            "selected_twenty_percent_headroom": (capacity - total) * 5 >= capacity
                            if row["available"] else None})
    complete = len(observed) == len(by_id)
    within = all(not v["exceeds_reservation"] for v in observed.values())
    headroom = all(b["selected_twenty_percent_headroom"] is not False for b in bank_report)
    return {"schema": SCHEMA, "source_commit": expected_source_commit,
            "review_sha256": expected_review_sha256, "capture_sha256": pin, "run_id": review["run_id"],
            "elf_sha256": image["elf_sha256"], "static_image_reconciliation": image,
            "bank_accounting": bank_report, "selected_regions": region_report,
            "selected_watermark_inventory_complete": complete,
            "selected_watermark_bounds": "EXCEEDED" if not within else "MATCH_SCOPED" if complete else "INCOMPLETE",
            "selected_budget_check": "MATCH_SCOPED" if complete and within and headroom else "NOT ESTABLISHED",
            "capture_authentication": "NOT VERIFIED", "all_runtime_allocations_accounted": False,
            "approved_headroom": "NOT ESTABLISHED", "physical_verification": "NOT RUN", "acceptance": "NOT RUN"}


TIMED_SCHEMA = "zarc.timed-memory-runtime-review/1"


def reconcile_timed_memory_runtime(review, *, expected_review_sha256, expected_source_commit,
                                   inventory_bytes, linker_map_bytes, elf_bytes, capture_bytes,
                                   sampling_plan, observations, expected_target,
                                   expected_profile, expected_image):
    """Join independently pinned sampled windows to the same selected reservations.

    Only stack and pool reservations are admitted by the existing timed
    observation contract. The untimed capture and timestamped observations
    must contain the same per-region sample sequences. This is a scoped
    accounting check, not verification of the collector or clock.
    """
    from engineering.simulation.runtime_memory import summarize_runtime_memory

    fields(review, {"schema", "runtime_review", "sampling_plan_sha256",
                    "observations_sha256"}, "timed runtime review")
    require(review["schema"] == TIMED_SCHEMA and type(expected_review_sha256) is str
            and DIGEST.fullmatch(expected_review_sha256)
            and review_digest(review) == expected_review_sha256,
            "timed runtime review identity mismatch")
    runtime_review = review["runtime_review"]
    runtime = reconcile_memory_runtime(
        runtime_review, expected_review_sha256=review_digest(runtime_review),
        expected_source_commit=expected_source_commit, inventory_bytes=inventory_bytes,
        linker_map_bytes=linker_map_bytes, elf_bytes=elf_bytes, capture_bytes=capture_bytes,
        expected_target=expected_target, expected_profile=expected_profile,
        expected_image=expected_image)
    timed = summarize_runtime_memory(
        sampling_plan, observations,
        expected_plan_sha256=review["sampling_plan_sha256"],
        expected_observations_sha256=review["observations_sha256"])
    reservations = runtime_review["reservations"]
    summary = timed["record"]
    require(summary["source_commit"] == expected_source_commit
            and summary["image_sha256"] == runtime["elf_sha256"]
            and summary["allocation_sha256"] == review_digest(reservations),
            "timed observations differ from reviewed image or allocations")
    expected = {r["id"]: (r["kind"], r["bytes"]) for r in reservations}
    actual = {r["region_id"]: (r["kind"], r["allocated_bytes"]) for r in summary["rows"]}
    require(expected == actual, "timed observation reservation inventory mismatch")
    capture = json.loads(capture_bytes.decode("utf-8"), object_pairs_hook=unique_fields)
    supplied = {row["region"]: row["used_bytes_samples"] for row in capture["regions"]}
    samples = {}
    for sample in observations["samples"]:
        samples.setdefault(sample["region_id"], []).append(sample["used_bytes"])
    require(samples == supplied, "timed and untimed sample sequences differ")
    return {"schema": TIMED_SCHEMA, "review_sha256": expected_review_sha256,
            "runtime_reconciliation": runtime, "sampling_summary": timed,
            "selected_timed_budget_check": "MATCH_SCOPED"
            if runtime["selected_budget_check"] == "MATCH_SCOPED"
            and summary["result"] == "OBSERVED_WITHIN_BUDGET" else "NOT ESTABLISHED",
            "collector_authentication": "NOT VERIFIED", "clock_correlation": "NOT VERIFIED",
            "approved_headroom": "NOT ESTABLISHED", "physical_verification": "NOT RUN",
            "acceptance": "NOT RUN"}
