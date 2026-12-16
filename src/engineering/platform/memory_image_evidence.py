"""Join pinned memory declarations, selected linker sections and ARM ELF load ranges."""
# SPDX-License-Identifier: Apache-2.0
from .memory_linker_evidence import DIGEST, review_digest, reconcile_memory_linker
from .memory_placement import require
from engineering.simulation.ecu_resources import ADDRESS_LIMIT, measure_elf, union_size

SCHEMA = "zarc.memory-image-review/1"


def reconcile_memory_image(review, *, expected_review_sha256, expected_source_commit,
                           inventory_bytes, linker_map_bytes, elf_bytes,
                           expected_target, expected_profile, expected_image):
    """Account the retained selected ARM image, not its execution or authenticity.

    This scope admits one non-aliasing address space and loadable selected
    placements. Non-load sections or separate address spaces need other profiles.
    No runtime watermark is inferred from reserved or zero-filled bytes.
    """
    require(type(review) is dict and set(review) == {
        "schema", "source_commit", "elf_sha256", "linker_review"}
        and review["schema"] == SCHEMA, "invalid memory image review")
    require(type(expected_review_sha256) is str and DIGEST.fullmatch(expected_review_sha256)
            and review_digest(review) == expected_review_sha256, "memory image review identity mismatch")
    commit = review["source_commit"]
    require(type(commit) is str and len(commit) == 40 and all(c in "0123456789abcdef" for c in commit)
            and commit == expected_source_commit, "memory image source revision mismatch")
    pin = review["elf_sha256"]
    require(type(pin) is str and DIGEST.fullmatch(pin), "invalid reviewed ELF digest")
    measured = measure_elf(elf_bytes)
    require(measured["elf_sha256"] == pin, "reviewed ELF digest mismatch")
    linker = review["linker_review"]
    matched = reconcile_memory_linker(linker, expected_review_sha256=review_digest(linker),
                                     inventory_bytes=inventory_bytes, linker_map_bytes=linker_map_bytes,
                                     expected_target=expected_target, expected_profile=expected_profile,
                                     expected_image=expected_image)
    plan = linker["plan"]
    banks = {bank["id"]: bank for bank in plan["banks"]}
    require(all(bank["address"] + bank["bytes"] <= ADDRESS_LIMIT for bank in banks.values()),
            "bank outside selected ELF32 address space")
    used = {name: [] for name in banks}
    virtual_ranges = {name: [] for name in banks}

    def available_in_profile(bank):
        # Eligibility is a declaration check, not proof of completed startup.
        dependency = bank["startup_dependency"]
        return bank["available"] and (dependency is None or dependency in plan["startup_dependencies"])

    def charge(start, length, *, flags=None):
        if not length:
            return None
        stop = start + length
        matches = [bank for bank in banks.values()
                   if bank["address"] <= start < stop <= bank["address"] + bank["bytes"]]
        require(len(matches) == 1, "ELF load range outside a single declared bank")
        bank = matches[0]
        require(available_in_profile(bank), "ELF load bank unavailable")
        if flags is not None:
            require(not (flags & 1) or bank["flags"]["executable"], "ELF executable capability unavailable")
            require(not (flags & 2) or bank["flags"]["writable"], "ELF writable capability unavailable")
            virtual_ranges[bank["id"]].append((start, stop, flags))
        used[bank["id"]].append((start, stop))
        return bank["id"]

    segments = []
    for segment in measured["load_segments"]:
        vbank = charge(segment["virtual_address"], segment["memory_bytes"], flags=segment["flags"])
        lbank = charge(segment["physical_address"], segment["file_bytes"])
        segments.append({**segment, "virtual_bank": vbank, "load_bank": lbank})
    # Each selected VMA must be fully covered. Required writable/executable
    # capabilities also need full coverage by segments declaring those flags.
    # This is static ELF evidence, not proof of runtime memory permissions.
    for placement in matched["placements"]:
        start, stop = placement["address"], placement["address"] + placement["bytes"]
        ranges = virtual_ranges[placement["bank"]]
        intersections = [(max(a, start), min(b, stop)) for a, b, _ in ranges
                         if max(a, start) < min(b, stop)]
        require(union_size(intersections) == placement["bytes"],
                "selected linker placement not fully covered by ELF VMA: " + placement["id"])
        for capability, flag in (("writable", 2), ("executable", 1)):
            if not placement["flags"][capability]:
                continue
            covered = [(max(a, start), min(b, stop)) for a, b, flags in ranges
                       if flags & flag and max(a, start) < min(b, stop)]
            require(union_size(covered) == placement["bytes"],
                    "selected linker placement lacks ELF " + capability + " coverage: " + placement["id"])
    accounting = []
    for name, bank in sorted(banks.items()):
        occupied = union_size(used[name])
        available = available_in_profile(bank)
        capacity = bank["bytes"] if available else 0
        remaining = capacity - occupied
        accounting.append({"bank": name, "kind": bank["kind"], "available": available,
                           "declared_available_bytes": capacity, "static_load_bytes": occupied,
                           "remaining_before_other_allocations": remaining})
    return {"schema": SCHEMA, "source_commit": commit, "review_sha256": expected_review_sha256,
            "elf_sha256": pin, "linker_reconciliation": matched, "load_segments": segments,
            "bank_accounting": accounting, "all_load_segments_accounted": True,
            "selected_placement_vma_coverage": "MATCH_SCOPED", "all_output_sections_accounted": False,
            "additional_allocations": "NOT ACCOUNTED", "runtime_high_water": "NOT MEASURED",
            "approved_headroom": "NOT ESTABLISHED", "build_origin": "NOT VERIFIED",
            "physical_verification": "NOT RUN", "acceptance": "NOT RUN"}
