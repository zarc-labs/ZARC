"""Measure static load ranges of each verified virtual ECU image, not runtime budgets."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import struct
import subprocess

from engineering.local_exchange.serialization import load_json, sha256_object, write_json

# Every external process this gate starts is bounded [PRD-333]; see the same note in
# ecu_coverage.py for why engineering.tooling.run_bounded cannot be imported here.
GIT_TIMEOUT_SECONDS = 60


def git_output(arguments, root):
    """Bounded `git` read returning stripped stdout; a stall raises subprocess.TimeoutExpired."""
    return subprocess.run(arguments, cwd=root, text=True, capture_output=True,
                          check=True, timeout=GIT_TIMEOUT_SECONDS).stdout.strip()

MAX_ELF = 16 * 1024 * 1024
HEADER = struct.Struct("<16sHHIIIIIHHHHHH")
PROGRAM = struct.Struct("<IIIIIIII")
ADDRESS_LIMIT = 1 << 32


def union_size(ranges):
    """Count distinct bytes even when program segments overlap."""
    total, end = 0, 0
    for start, stop in sorted(ranges):
        if not 0 <= start <= stop <= ADDRESS_LIMIT:
            raise ValueError("invalid address range")
        total += max(0, stop - max(start, end))
        end = max(end, stop)
    return total


def measure_elf(data):
    """Admitted subset: little-endian 32-bit ARM executable program headers."""
    if not isinstance(data, bytes) or not HEADER.size <= len(data) <= MAX_ELF:
        raise ValueError("ELF outside input bounds")
    fields = HEADER.unpack_from(data)
    ident, kind, machine, version = fields[:4]
    phoff, ehsize, phentsize, phnum = fields[5], fields[8], fields[9], fields[10]
    if (ident[:7] != b"\x7fELF\x01\x01\x01" or kind != 2 or machine != 40
            or version != 1 or ehsize != HEADER.size or phentsize != PROGRAM.size
            or not 1 <= phnum <= 128 or phoff < HEADER.size
            or phoff + phnum * phentsize > len(data)):
        raise ValueError("unsupported or malformed ARM ELF header")
    segments = []
    for index in range(phnum):
        kind, offset, virtual, physical, file_size, memory_size, flags, alignment = PROGRAM.unpack_from(
            data, phoff + index * phentsize)
        if kind != 1:
            continue
        # Zero-file-byte PT_LOAD ranges (e.g. Zephyr NOBITS) have no file
        # mapping whose offset needs to be congruent with the virtual address.
        # Retain alignment validity and all bounds checks for every segment.
        if (file_size > memory_size or offset + file_size > len(data)
                or virtual + memory_size > ADDRESS_LIMIT or physical + file_size > ADDRESS_LIMIT
                or (alignment > 1 and (alignment & (alignment - 1) or
                    (file_size > 0 and (virtual - offset) % alignment)))):
            raise ValueError("invalid load segment")
        if memory_size:
            segments.append({"index": index, "file_offset": offset, "virtual_address": virtual,
                             "physical_address": physical, "file_bytes": file_size,
                             "memory_bytes": memory_size, "flags": flags, "alignment": alignment})
    if not segments:
        raise ValueError("no nonempty load segments")
    return {"elf_sha256": hashlib.sha256(data).hexdigest(),
            "elf_file_bytes": len(data), "load_segments": segments,
            "unique_file_backed_load_address_bytes": union_size(
                (s["physical_address"], s["physical_address"] + s["file_bytes"]) for s in segments),
            "unique_virtual_load_memory_bytes": union_size(
                (s["virtual_address"], s["virtual_address"] + s["memory_bytes"]) for s in segments),
            "unique_zero_fill_virtual_range_bytes": union_size(
                (s["virtual_address"] + s["file_bytes"], s["virtual_address"] + s["memory_bytes"])
                for s in segments),
            "runtime_high_water": "NOT MEASURED", "approved_memory_budget": "NOT SUPPLIED"}


def measure_bundle(bundle, expected_digest, source_commit):
    """Revalidate the envelope and independently check each measured image pin."""
    from .provider import ROLES, VARIANTS
    from .verification_package import verify
    from engineering.local_exchange.serialization import sha256_file

    bundle = Path(bundle)
    verify(bundle, expected_digest)
    manifest_path = bundle / "manifest.json"
    manifest = load_json(manifest_path)
    rows = []
    for variant in VARIANTS:
        record = manifest["provenance"][variant]
        if record["source_commit"] != source_commit or set(record["elfs"]) != set(ROLES):
            raise ValueError("image source or role inventory mismatch")
        for role in ROLES:
            path = bundle / variant / "elfs" / f"{role}.elf"
            if path.is_symlink() or not path.is_file():
                raise ValueError("image unavailable")
            with path.open("rb") as handle:
                measured = measure_elf(handle.read(MAX_ELF + 1))
            if measured["elf_sha256"] != record["elfs"][role]:
                raise ValueError("image differs from verified pin")
            rows.append({"variant": variant, "ecu_role": role, **measured})
    if sha256_file(manifest_path) != expected_digest:
        raise ValueError("manifest changed during measurement")
    verify(bundle, expected_digest)
    report = {"schema": "zarc.static-ecu-resource-observations/1", "source_commit": source_commit,
              "manifest_sha256": expected_digest, "rows": rows,
              "scope": "ELF32_ARM_STATIC_LOAD_RANGES_ONLY", "acceptance": "NOT RUN",
              "conformance": "C0", "headroom": "NOT ESTABLISHED",
              "limitations": ["Load address ranges are not approved flash or RAM region budgets.",
                              "Zero-fill ranges may overlap other segments; metrics are not additive.",
                              "No runtime stack, heap, DMA, cache, timing or physical measurements."]}
    return {"record": report, "record_sha256": sha256_object(report)}



def assess_headroom(measured, allocation):
    """Compute candidate allocation headroom using disjoint address budgets.

    All addresses are half-open intervals. Additional linker allocations may
    overlap PT_LOAD ranges; union counting prevents double-counting. This is
    an accounting result, not evidence that the supplied allocation is approved.
    """
    if type(allocation) is not dict or set(allocation) != {
            "elf_sha256", "regions", "reserved", "stack", "pool", "linker_map_sha256"}:
        raise ValueError("invalid allocation fields")
    if allocation["elf_sha256"] != measured["elf_sha256"]:
        raise ValueError("allocation image mismatch")
    pin = allocation["linker_map_sha256"]
    if type(pin) is not str or len(pin) != 64 or any(c not in "0123456789abcdef" for c in pin):
        raise ValueError("invalid linker map identity")

    def interval(pair):
        if (type(pair) is not list or len(pair) != 2 or
                any(type(x) is not int for x in pair) or
                not 0 <= pair[0] < pair[1] <= ADDRESS_LIMIT):
            raise ValueError("invalid allocation interval")
        return tuple(pair)

    regions = allocation["regions"]
    if type(regions) is not dict or set(regions) != {"flash", "ram"}:
        raise ValueError("flash and RAM regions required")
    banks = []
    for kind, ranges in regions.items():
        if type(ranges) is not list or not 1 <= len(ranges) <= 128:
            raise ValueError("invalid memory region inventory")
        banks.extend((start, end, kind) for start, end in map(interval, ranges))
    banks.sort()
    if any(a[1] > b[0] for a, b in zip(banks, banks[1:])):
        raise ValueError("overlapping memory regions")

    used = {"flash": [], "ram": []}
    def charge(start, stop, ram_only=False):
        if start == stop:
            return
        matches = [kind for lo, hi, kind in banks if lo <= start < stop <= hi]
        if len(matches) != 1 or (ram_only and matches[0] != "ram"):
            raise ValueError("load or allocation outside declared region")
        used[matches[0]].append((start, stop))

    for segment in measured["load_segments"]:
        p, v = segment["physical_address"], segment["virtual_address"]
        charge(p, p + segment["file_bytes"])
        charge(v, v + segment["memory_bytes"])
    for category in ("reserved", "stack", "pool"):
        ranges = allocation[category]
        if type(ranges) is not list or len(ranges) > 256:
            raise ValueError("invalid additional allocation inventory")
        for start, stop in map(interval, ranges):
            charge(start, stop, ram_only=category != "reserved")

    results = {}
    for kind in ("flash", "ram"):
        budget = sum(hi - lo for lo, hi, label in banks if label == kind)
        occupied = union_size(used[kind])
        remaining = budget - occupied
        results[kind] = {"budget_bytes": budget, "used_bytes": occupied,
                         "remaining_bytes": remaining,
                         "headroom_basis_points": 10000 * remaining // budget,
                         "meets_20_percent": 5 * remaining >= budget}
    return {"regions": results, "allocation_sha256": sha256_object(allocation),
            "linker_map_sha256": pin, "runtime_high_water": "NOT MEASURED",
            "scope": "DECLARED_ALLOCATION_ACCOUNTING", "acceptance": "NOT RUN"}


def apply_allocations(report, allocations, expected_sha256):
    """Bind the complete allocation inventory to an existing verified report."""
    if (type(allocations) is not dict or set(allocations) != {
            "schema", "source_commit", "manifest_sha256", "rows"} or
            allocations["schema"] != "zarc.virtual-memory-allocations/1" or
            sha256_object(allocations) != expected_sha256):
        raise ValueError("allocation identity mismatch")
    record = report["record"]
    if (allocations["source_commit"] != record["source_commit"] or
            allocations["manifest_sha256"] != record["manifest_sha256"]):
        raise ValueError("allocation source or manifest mismatch")
    if type(allocations["rows"]) is not list or len(allocations["rows"]) != len(record["rows"]):
        raise ValueError("allocation inventory mismatch")
    index = {}
    for row in allocations["rows"]:
        if type(row) is not dict or set(row) != {"variant", "ecu_role", "allocation"}:
            raise ValueError("invalid allocation row")
        if type(row["variant"]) is not str or type(row["ecu_role"]) is not str:
            raise ValueError("invalid allocation row identity")
        key = (row["variant"], row["ecu_role"])
        if key in index:
            raise ValueError("duplicate allocation row")
        index[key] = row["allocation"]
    if set(index) != {(r["variant"], r["ecu_role"]) for r in record["rows"]}:
        raise ValueError("allocation role or variant mismatch")
    rows = [{**r, "allocation_accounting": assess_headroom(
        r, index[(r["variant"], r["ecu_role"])])} for r in record["rows"]]
    result = {**record, "rows": rows, "allocation_manifest_sha256": expected_sha256,
              "headroom": "DECLARED ALLOCATION ONLY",
              "limitations": [*record["limitations"],
                              "Allocation inputs and linker-map identities are supplied, not independently approved.",
                              "Physical and runtime headroom acceptance remains NOT RUN."]}
    return {"record": result, "record_sha256": sha256_object(result)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--expected-digest", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--allocation", type=Path)
    parser.add_argument("--allocation-sha256")
    args = parser.parse_args()
    root = Path.cwd().resolve()
    try:
        if (args.output.exists() or not args.output.resolve().is_relative_to(root / "build")
                or args.output.resolve().is_relative_to(args.bundle.resolve())):
            raise ValueError("output must be a new build record outside the bundle")
        if git_output(["git", "status", "--porcelain", "--untracked-files=no"], root):
            raise ValueError("tracked checkout changes")
        commit = git_output(["git", "rev-parse", "HEAD"], root)
        report = measure_bundle(args.bundle, args.expected_digest, commit)
        if (args.allocation is None) != (args.allocation_sha256 is None):
            raise ValueError("allocation and expected fingerprint must be supplied together")
        if args.allocation is not None:
            if (args.allocation.is_symlink() or not args.allocation.is_file() or
                    args.allocation.stat().st_size > 1024 * 1024):
                raise ValueError("allocation file outside input bounds")
            report = apply_allocations(report, load_json(args.allocation), args.allocation_sha256)
        if (git_output(["git", "rev-parse", "HEAD"], root) != commit
                or git_output(["git", "status", "--porcelain", "--untracked-files=no"], root)):
            raise ValueError("checkout changed during measurement")
        write_json(args.output, report)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"static resource measurement refused: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
