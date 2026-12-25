"""Measure the admitted ELF32-ARM program-header subset of a static image.

These primitives parse a binary image and bound its load ranges; they import nothing from
`engineering.simulation`. They sit with the platform memory-evidence family that consumes them
because that direction is the one the package census can state without reciprocity: retiring the
`platform` -> `simulation` edge (row Z1-001, docs/architecture/package-layering.md) moved them here
and left :mod:`engineering.simulation.ecu_resources` re-exporting them, so every existing import
path keeps resolving to the same objects.
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import hashlib
import struct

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
