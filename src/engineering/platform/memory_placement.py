"""Bounded memory-placement admission for a declared target profile.

No hardware discovery, address dereference, protection programming or physical
verification. Inventory and linker-map identities are caller-supplied references.
"""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import re

SCHEMA = "zarc.memory-placement/1"
LIMIT = 64
U64 = (1 << 64) - 1
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}")
DIGEST = re.compile(r"[a-f0-9]{64}")
KINDS = {"flash", "ram", "tcm", "external"}
PROTECTIONS = {"none", "mpu", "mmu"}
CAPABILITIES = {"privilege", "mpu", "mmu", "dma"}
FLAGS = {"cacheable", "executable", "writable", "dma_protected", "integrity"}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def fields(value, names, context):
    require(type(value) is dict and set(value) == names, context + ": invalid fields")


def token(value):
    return type(value) is str and TOKEN.fullmatch(value) is not None


def number(value, lower=0):
    return type(value) is int and lower <= value <= U64


def flag_map(value, names, context):
    fields(value, names, context)
    require(all(type(v) is bool for v in value.values()), context + ": boolean flags required")


def extent(row, context):
    address, length = row["address"], row["bytes"]
    require(number(address) and number(length, 1) and length <= U64 - address,
            context + ": invalid address extent")
    return address, address + length


def disjoint(ranges, start, end, context):
    require(all(end <= a or b <= start for a, b in ranges), context + ": overlapping extent")
    ranges.append((start, end))


def check_memory_placement(plan, *, expected_target, expected_profile, expected_image):
    """Admit one exact declared configuration or refuse it without mutation.

    The selected target has one non-aliasing address space. External startup
    dependencies are declarations, not proof of completed initialization.
    All bandwidth/endurance values are declared limits, not measurements.
    """
    fields(plan, {"schema", "target", "profile", "image", "inventory_sha256",
                  "linker_map_sha256", "capabilities", "startup_dependencies",
                  "banks", "placements"}, "plan")
    require(plan["schema"] == SCHEMA, "unsupported memory placement schema")
    require(all(token(plan[k]) for k in ("target", "profile", "image")),
            "invalid configuration identity")
    require((plan["target"], plan["profile"], plan["image"]) ==
            (expected_target, expected_profile, expected_image), "configuration identity mismatch")
    for key in ("inventory_sha256", "linker_map_sha256"):
        require(type(plan[key]) is str and DIGEST.fullmatch(plan[key]) is not None,
                "invalid evidence reference: " + key)
    caps = plan["capabilities"]
    flag_map(caps, CAPABILITIES, "target capabilities")
    deps = plan["startup_dependencies"]
    require(type(deps) is list and len(deps) <= LIMIT and all(token(d) for d in deps)
            and len(set(deps)) == len(deps), "invalid startup dependency inventory")
    for key in ("banks", "placements"):
        require(type(plan[key]) is list and 1 <= len(plan[key]) <= LIMIT,
                "invalid " + key + " inventory")
    banks, ranges = {}, []
    for bank in plan["banks"]:
        fields(bank, {"id", "kind", "address", "bytes", "flags", "protection",
                      "available", "startup_dependency", "bandwidth_bps",
                      "endurance_writes"}, "bank")
        name = bank["id"]
        require(token(name) and name not in banks, "invalid or duplicate bank identity")
        require(type(bank["kind"]) is str and bank["kind"] in KINDS, "unknown bank kind")
        flag_map(bank["flags"], FLAGS, name)
        require(type(bank["available"]) is bool, name + ": availability must be declared")
        protection = bank["protection"]
        require(type(protection) is str and protection in PROTECTIONS,
                name + ": invalid protection kind")
        require(protection == "none" or caps[protection], name + ": unavailable protection")
        require(not bank["flags"]["dma_protected"] or caps["dma"],
                name + ": unavailable DMA protection")
        dependency = bank["startup_dependency"]
        require(dependency is None or token(dependency), name + ": invalid startup dependency")
        require(bank["kind"] != "external" or dependency is not None,
                name + ": external memory requires a startup dependency")
        require(number(bank["bandwidth_bps"]) and
                (bank["endurance_writes"] is None or number(bank["endurance_writes"])),
                name + ": invalid declared performance limit")
        start, end = extent(bank, name)
        disjoint(ranges, start, end, name)
        banks[name] = (bank, start, end)
    used, identities, admitted = [], set(), []
    for region in plan["placements"]:
        fields(region, {"id", "bank", "address", "bytes", "kind", "flags",
                        "protection", "privilege", "min_bandwidth_bps",
                        "min_endurance_writes"}, "placement")
        name, bank_id = region["id"], region["bank"]
        require(token(name) and name not in identities, "invalid or duplicate placement identity")
        identities.add(name)
        require(token(bank_id) and bank_id in banks, name + ": unknown memory bank")
        bank, bank_start, bank_end = banks[bank_id]
        require(type(region["kind"]) is str and region["kind"] in KINDS and
                region["kind"] == bank["kind"], name + ": memory kind mismatch")
        start, end = extent(region, name)
        require(bank_start <= start and end <= bank_end, name + ": outside bank")
        disjoint(used, start, end, name)
        require(bank["available"], name + ": bank unavailable")
        require(bank["startup_dependency"] is None or bank["startup_dependency"] in deps,
                name + ": startup dependency not declared")
        flag_map(region["flags"], FLAGS, name)
        require(region["flags"]["cacheable"] == bank["flags"]["cacheable"],
                name + ": cacheability mismatch")
        for flag in sorted(FLAGS - {"cacheable"}):
            require(not region["flags"][flag] or bank["flags"][flag],
                    name + ": unavailable " + flag)
        protection = region["protection"]
        require(type(protection) is str and protection in PROTECTIONS,
                name + ": invalid protection kind")
        require(protection == "none" or protection == bank["protection"],
                name + ": required protection unavailable")
        require(type(region["privilege"]) is bool, name + ": privilege must be declared")
        require(not region["privilege"] or
                (caps["privilege"] and protection != "none"), name + ": privilege separation unavailable")
        require(number(region["min_bandwidth_bps"]) and number(region["min_endurance_writes"]),
                name + ": invalid placement limits")
        require(region["min_bandwidth_bps"] <= bank["bandwidth_bps"],
                name + ": bandwidth below required declaration")
        required = region["min_endurance_writes"]
        require(not required or (bank["endurance_writes"] is not None and
                                 required <= bank["endurance_writes"]),
                name + ": endurance below required declaration")
        admitted.append(deepcopy(region))
    return {"schema": SCHEMA, "target": plan["target"], "profile": plan["profile"],
            "image": plan["image"], "inventory_sha256": plan["inventory_sha256"],
            "linker_map_sha256": plan["linker_map_sha256"], "placements": admitted,
            "declaration_admission": "PASS_SCOPED", "physical_verification": "NOT RUN",
            "acceptance": "NOT RUN"}
