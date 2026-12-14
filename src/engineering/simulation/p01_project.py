"""Revision-bound selected native vehicle project, no arbitrary provider commands."""
# SPDX-License-Identifier: MIT
from copy import deepcopy
import json
from pathlib import Path
import re
import runpy

from .lockstep_native_campaign import hash_file

SCHEMA = "zarc.studio-native-vehicle-project/1"
ROLES = ("front", "rear", "body", "power")
NODES = [
    {"role": role, "provider": "renode", "board": "nucleo_h743zi",
     "firmware": f"build/p01-network/{role}/zephyr/zephyr.elf"}
    for role in ROLES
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
    with path.open("rb") as stream:
        raw = stream.read(256 * 1024 + 32768 + 1)
    return parse_bytes(raw, source, revision)


def parse_bytes(raw, source, revision):
    """Validate the exact bounded project bytes supplied by the caller."""
    require(type(raw) is bytes and 0 < len(raw) <= 256 * 1024 + 32768,
            "native project exceeds bound")
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, "duplicate native project key")
            result[key] = value
        return result
    value = validate(json.loads(raw, object_pairs_hook=unique), source, revision)
    if (value["scenario"] or {}).get("schema") != "zarc.p01-sustained-demand/1":
        require(len(raw) <= 32768, "short native project exceeds bound")
    return value


def build_inventory():
    """Exact fixture build inventory, including required role variants."""
    return {
        "p01-network-evidence": {f"build/p01-network/{role}/zephyr/zephyr.{ext}"
                                 for role in (*ROLES, "front-variant", "front-supply", "front-position")
                                 for ext in ("elf", "bin", "hex")},
        "p01-hpc-evidence": {"build/p01-hpc/overlay/p01-hpc",
                             "build/p01-hpc/buildroot/images/Image",
                             "build/p01-hpc/buildroot/images/rootfs.ext4"},
    }


def verify_build_inventory(source, commit):
    """Check provisioned build bytes; no compiler or simulator execution."""
    identities = {}
    for folder, expected in build_inventory().items():
        directory = source / "build" / folder
        identity = directory / "source-commit.txt"
        manifest = directory / "images.sha256"
        require(identity.is_file() and identity.stat().st_size <= 128
                and identity.read_text().strip() == commit, "build source identity mismatch")
        require(manifest.is_file() and 0 < manifest.stat().st_size <= 65536,
                "missing build manifest")
        seen = set()
        for line in manifest.read_text().splitlines():
            parts = line.split(maxsplit=1)
            require(len(parts) == 2, "invalid image manifest row")
            sha, relative = parts[0], parts[1].lstrip("*")
            require(relative in expected and relative not in seen, "unexpected image identity")
            require(hash_file(source / relative) == sha, "native image digest mismatch")
            identities[relative] = sha
            seen.add(relative)
        require(seen == expected, "incomplete native image inventory")
        identities[str(manifest.relative_to(source))] = hash_file(manifest)
    return identities


def inspect_build(value, source, revision):
    """Bind the admitted project topology to the existing native build inventory.

    Read-only build preparation/admission, not compilation or evidence
    that the supplied image was produced by a particular compiler invocation.
    """
    from .lockstep_native_campaign import canonical, check_source, digest
    source = Path(source).resolve()
    check_source(source, revision)
    selected = validate(value, source, revision)
    identities = verify_build_inventory(source, revision)
    inventory = {folder: sorted(paths) for folder, paths in build_inventory().items()}
    nodes = []
    for node in selected["nodes"]:
        artifacts = {field: {"path": node[field], "sha256": identities[node[field]]}
                     for field in ("firmware", "rootfs") if field in node}
        nodes.append({"role": node["role"], "provider": node["provider"], "board": node["board"], "artifacts": artifacts})
    check_source(source, revision)
    return {"schema": "zarc.p01-project-build/1", "source_commit": revision,
            "project_sha256": digest(canonical(selected) + b"\n"), "nodes": nodes,
            "required_inventory": inventory, "artifact_sha256": identities,
            "build_inventory": "MATCH_SCOPED", "build_origin": "NOT VERIFIED",
            "native_execution": "NOT RUN", "acceptance": "NOT RUN"}


def main(argv=None):
    import argparse
    import sys
    import subprocess
    parser = argparse.ArgumentParser(description="Inspect an exact native P01 project and its provisioned build inventory")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--project", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        value = read(args.project, args.source, args.commit)
        print(json.dumps(inspect_build(value, args.source, args.commit), sort_keys=True, indent=2))
        return 0
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        print("P01 build inspection refused: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
