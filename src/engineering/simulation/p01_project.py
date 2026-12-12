"""Revision-bound selected native vehicle project, no arbitrary provider commands."""
# SPDX-License-Identifier: MIT
from copy import deepcopy
import json
from pathlib import Path
import re
import runpy

SCHEMA = "zarc.studio-native-vehicle-project/1"
NODES = [
    {"role": role, "provider": "renode", "board": "nucleo_h743zi",
     "firmware": f"build/p01-network/{role}/zephyr/zephyr.elf"}
    for role in ("front", "rear", "body", "power")
] + [{"role": "hpc", "provider": "qemu", "board": "arm64-virt",
      "firmware": "build/p01-hpc/buildroot/images/Image",
      "rootfs": "build/p01-hpc/buildroot/images/rootfs.ext4"}]
NETWORKS = [
    {"id": "frontbus", "protocol": "CAN FD", "members": ["front", "body"]},
    {"id": "rearbus", "protocol": "CAN FD", "members": ["rear", "power"]},
    {"id": "p01switch", "protocol": "Ethernet", "members": ["front", "rear", "hpc"]},
]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def model(source):
    return runpy.run_path(str(Path(source) / "simulation/virtual-lab/models/vehicle-plant/p01_thermal.py"))


def validate(value, source, revision):
    require(type(value) is dict and set(value) == {
        "schema", "name", "source_commit", "nodes", "networks", "scenario"},
        "invalid native vehicle project fields")
    require(value["schema"] == SCHEMA and type(revision) is str
            and re.fullmatch(r"[a-f0-9]{40}", revision)
            and value["source_commit"] == revision, "native project revision mismatch")
    require(type(value["name"]) is str and re.fullmatch(r"[ -~]{1,80}", value["name"])
            and value["name"].strip(), "invalid native project name")
    # Only topology actually provisioned by the selected native runner is
    # admitted. Do not silently execute a different topology from the project.
    require(value["nodes"] == NODES and value["networks"] == NETWORKS,
            "unsupported native vehicle allocation")
    scenario = value["scenario"]
    if scenario is not None:
        scenario = model(source)["validate_scenario"](scenario)
    result = deepcopy(value)
    result["scenario"] = scenario
    return result


def create(source, revision, name, scenario_path=None):
    scenario = model(source)["read_scenario"](scenario_path) if scenario_path else None
    return validate({"schema": SCHEMA, "name": name, "source_commit": revision,
                     "nodes": deepcopy(NODES), "networks": deepcopy(NETWORKS),
                     "scenario": scenario}, source, revision)


def read(path, source, revision):
    path = Path(path)
    require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= 256 * 1024 + 32768,
            "invalid native project file")
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, "duplicate native project key")
            result[key] = value
        return result
    raw = path.read_bytes()
    require(len(raw) <= 256 * 1024 + 32768, "native project exceeds bound")
    value = validate(json.loads(raw, object_pairs_hook=unique), source, revision)
    if (value["scenario"] or {}).get("schema") != "zarc.p01-sustained-demand/1":
        require(len(raw) <= 32768, "short native project exceeds bound")
    return value
