"""Reconcile reviewed memory declarations with selected GNU linker map sections."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import re

from .memory_placement import LIMIT, check_memory_placement, require

SCHEMA = "zarc.memory-linker-review/1"
INVENTORY_SCHEMA = "zarc.memory-target-inventory/1"
MAX_MAP_BYTES = 16 * 1024 * 1024
MAX_INVENTORY_BYTES = 256 * 1024
SECTION = re.compile(r"\.[A-Za-z0-9_.$-]{1,95}")
DIGEST = re.compile(r"[a-f0-9]{64}")
INLINE = re.compile(r"^(\.[^\s]+)[ \t]+(0x[0-9a-fA-F]+)[ \t]+(0x[0-9a-fA-F]+)(?:[ \t].*)?$")
CONTINUATION = re.compile(r"^[ \t]+(0x[0-9a-fA-F]+)[ \t]+(0x[0-9a-fA-F]+)(?:[ \t].*)?$")
MARKER = "Linker script and memory map"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def review_digest(review):
    return digest(json.dumps(review, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=False, allow_nan=False).encode("utf-8"))


def unique_fields(pairs):
    value = {}
    for key, item in pairs:
        require(key not in value, "duplicate inventory field")
        value[key] = item
    return value


def selected_sections(raw, names):
    """Only top-level GNU ld output section rows after its map marker.

    Indented input section rows and symbols are not output sections. Long
    names may be followed by one address/size continuation line. No heuristic
    fallback to other linker dialects or substring matches is permitted.
    """
    require(type(raw) is bytes and 0 < len(raw) <= MAX_MAP_BYTES, "linker map outside input bounds")
    lines = raw.decode("utf-8").splitlines()
    markers = [i for i, line in enumerate(lines) if line.strip() == MARKER]
    require(len(markers) == 1, "unsupported or ambiguous GNU linker map marker")
    found = {}
    for index in range(markers[0] + 1, len(lines)):
        line = lines[index]
        if not line.startswith("."):
            continue
        name = line.split(maxsplit=1)[0]
        if name not in names:
            continue
        require(name not in found, "duplicate output section: " + name)
        inline = INLINE.fullmatch(line)
        if inline:
            address, length = inline.groups()[1:]
        else:
            continuation = CONTINUATION.fullmatch(lines[index + 1]) if index + 1 < len(lines) else None
            require(line.rstrip() == name and continuation is not None, "malformed output section: " + name)
            address, length = continuation.groups()
        require(len(address) <= 18 and len(length) <= 18, "output section extent exceeds 64-bit bound")
        found[name] = (int(address, 16), int(length, 16))
    require(set(found) == names, "selected output section missing")
    return found


def reconcile_memory_linker(review, *, expected_review_sha256, inventory_bytes, linker_map_bytes,
                            expected_target, expected_profile, expected_image):
    """Bind every declared placement to one independently reviewed output section.

    The expected review digest must be obtained separately from the evidence.
    This checks retained bytes and a selected linker dialect, not build origin,
    actual loaded addresses, hardware protection or completeness of all sections.
    """
    require(type(review) is dict and set(review) == {"schema", "plan", "section_bindings"}
            and review["schema"] == SCHEMA, "invalid memory linker review")
    require(type(expected_review_sha256) is str and DIGEST.fullmatch(expected_review_sha256)
            and review_digest(review) == expected_review_sha256, "reviewed memory plan identity mismatch")
    plan = review["plan"]
    result = check_memory_placement(plan, expected_target=expected_target,
                                    expected_profile=expected_profile, expected_image=expected_image)
    require(type(inventory_bytes) is bytes and 0 < len(inventory_bytes) <= MAX_INVENTORY_BYTES,
            "target inventory outside input bounds")
    require(digest(inventory_bytes) == plan["inventory_sha256"], "target inventory digest mismatch")
    inventory = json.loads(inventory_bytes.decode("utf-8"), object_pairs_hook=unique_fields)
    expected_inventory = {"schema": INVENTORY_SCHEMA, **{key: plan[key] for key in (
        "target", "profile", "image", "capabilities", "startup_dependencies", "banks")}}
    require(review_digest(inventory) == review_digest(expected_inventory), "target inventory differs from reviewed declarations")
    require(type(linker_map_bytes) is bytes and 0 < len(linker_map_bytes) <= MAX_MAP_BYTES,
            "linker map outside input bounds")
    require(digest(linker_map_bytes) == plan["linker_map_sha256"], "linker map digest mismatch")
    bindings = review["section_bindings"]
    placements = {row["id"]: row for row in result["placements"]}
    require(type(bindings) is dict and 1 <= len(bindings) <= LIMIT and set(bindings) == set(placements)
            and all(type(name) is str and SECTION.fullmatch(name) for name in bindings.values())
            and len(set(bindings.values())) == len(bindings), "invalid or incomplete section bindings")
    found = selected_sections(linker_map_bytes, set(bindings.values()))
    rows = []
    for ident in sorted(bindings):
        name, placement = bindings[ident], placements[ident]
        address, length = found[name]
        require((address, length) == (placement["address"], placement["bytes"]),
                "linker section extent differs: " + name)
        rows.append({"placement": ident, "section": name, "address": address, "bytes": length})
    return {**result, "review_sha256": expected_review_sha256, "section_matches": rows,
            "linker_evidence": "MATCH_SCOPED", "build_origin": "NOT VERIFIED",
            "all_output_sections_accounted": False}
