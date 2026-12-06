"""Measure static load ranges of each verified virtual ECU image, not runtime budgets."""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import struct
import subprocess

from engineering.local_exchange.serialization import load_json, sha256_object, write_json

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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--expected-digest", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    try:
        if (args.output.exists() or not args.output.resolve().is_relative_to(root / "build")
                or args.output.resolve().is_relative_to(args.bundle.resolve())):
            raise ValueError("output must be a new build record outside the bundle")
        if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"],
                                   cwd=root, text=True):
            raise ValueError("tracked checkout changes")
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        report = measure_bundle(args.bundle, args.expected_digest, commit)
        if (subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip() != commit
                or subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"],
                                           cwd=root, text=True)):
            raise ValueError("checkout changed during measurement")
        write_json(args.output, report)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"static resource measurement refused: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
