# SPDX-License-Identifier: Apache-2.0
"""Immutable target composition manifest validation (ZARC-PL-001).

Each target carries an immutable manifest containing ISA, core/revision,
execution mode, memory map, board, configuration, toolchain, capabilities,
allocated resources, exact resolved component identities and evidence.
This module validates and reconciles such manifests without authorizing
deployment or claiming physical evidence.
"""
import hashlib
import json
import re
from copy import deepcopy

SCHEMA = "zarc.platform-manifest/1"
MAX_RESOURCES = 256
MAX_COMPONENTS = 256
MAX_CAPABILITIES = 128
MAX_MEMORY_REGIONS = 64
MAX_VALUE = (1 << 63) - 1

IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}")
DIGEST = re.compile(r"[0-9a-f]{64}")
ISA_VALUES = frozenset({
    "armv7-m", "armv7-r", "armv7-a", "armv8-m", "armv8-r", "armv8-a",
    "riscv32", "riscv64", "x86-64", "x86", "aarch64",
})
EXECUTION_MODES = frozenset({"native", "isolated-integrated", "external-interop"})
BOARD_STATES = frozenset({"ADMITTED", "PROVISIONAL", "UNADMITTED"})
TOOLCHAIN_CLASSES = frozenset({"gcc", "clang", "iar", "tasking", "greenhills"})


def _identity(value, field="identity"):
    if not isinstance(value, str) or not IDENTITY.fullmatch(value):
        raise ValueError(f"invalid {field}")
    return value


def _digest(value, field="digest"):
    if not isinstance(value, str) or not DIGEST.fullmatch(value):
        raise ValueError(f"invalid {field}")
    return value


def _bounded_int(value, field="value", maximum=MAX_VALUE):
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError(f"invalid {field}")
    return value


def _fields(obj, keys, source="manifest"):
    if not isinstance(obj, dict) or set(obj) != set(keys):
        raise ValueError(f"{source}: unexpected fields, expected {sorted(keys)}")


def validate_memory_region(region, index):
    """Validate one memory map region."""
    _fields(region, ("name", "base", "size", "access", "cacheable", "executable"),
           f"memory[{index}]")
    _identity(region["name"], "memory.name")
    _bounded_int(region["base"], "memory.base")
    _bounded_int(region["size"], "memory.size")
    if not isinstance(region["access"], str) or region["access"] not in ("rw", "ro", "wo"):
        raise ValueError(f"memory[{index}]: invalid access")
    if type(region["cacheable"]) is not bool:
        raise ValueError(f"memory[{index}]: cacheable must be bool")
    if type(region["executable"]) is not bool:
        raise ValueError(f"memory[{index}]: executable must be bool")
    if region["base"] + region["size"] > MAX_VALUE:
        raise ValueError(f"memory[{index}]: address space overflow")


def validate_resource(resource, index):
    """Validate one allocated resource entry."""
    _fields(resource, ("kind", "id", "owner", "budget"), f"resource[{index}]")
    _identity(resource["kind"], "resource.kind")
    _identity(resource["id"], "resource.id")
    _identity(resource["owner"], "resource.owner")
    budget = resource["budget"]
    if not isinstance(budget, dict) or not budget:
        raise ValueError(f"resource[{index}]: invalid budget")
    for key, value in budget.items():
        _identity(key, "resource.budget.key")
        _bounded_int(value, f"resource.budget.{key}")


def validate_component(component, index):
    """Validate one resolved component identity."""
    _fields(component, ("id", "version", "source_commit", "image_sha256", "license"),
           f"component[{index}]")
    _identity(component["id"], "component.id")
    _identity(component["version"], "component.version")
    if not isinstance(component["source_commit"], str) or not re.fullmatch(r"[0-9a-f]{40}", component["source_commit"]):
        raise ValueError(f"component[{index}]: invalid source commit")
    _digest(component["image_sha256"], "component.image_sha256")
    _identity(component["license"], "component.license")


def validate_manifest(manifest):
    """Validate a complete platform composition manifest.

    Returns the manifest unchanged if valid; raises ValueError on any
    structural or semantic violation. This does not authenticate provenance,
    authorize deployment or claim physical evidence.
    """
    _fields(manifest, ("schema", "target_id", "isa", "core", "core_revision",
                        "execution_mode", "board", "board_state", "board_revision",
                        "configuration_sha256", "toolchain", "toolchain_version",
                        "capabilities", "resources", "memory_map", "components",
                        "evidence_refs"), "manifest")
    if manifest["schema"] != SCHEMA:
        raise ValueError("unsupported platform manifest schema")
    _identity(manifest["target_id"], "target_id")
    if manifest["isa"] not in ISA_VALUES:
        raise ValueError(f"unsupported ISA: {manifest['isa']}")
    _identity(manifest["core"], "core")
    _identity(manifest["core_revision"], "core_revision")
    if manifest["execution_mode"] not in EXECUTION_MODES:
        raise ValueError(f"unsupported execution mode: {manifest['execution_mode']}")
    _identity(manifest["board"], "board")
    if manifest["board_state"] not in BOARD_STATES:
        raise ValueError(f"invalid board state: {manifest['board_state']}")
    _identity(manifest["board_revision"], "board_revision")
    _digest(manifest["configuration_sha256"], "configuration_sha256")
    if manifest["toolchain"] not in TOOLCHAIN_CLASSES:
        raise ValueError(f"unsupported toolchain: {manifest['toolchain']}")
    _identity(manifest["toolchain_version"], "toolchain_version")

    caps = manifest["capabilities"]
    if not isinstance(caps, dict) or not caps or len(caps) > MAX_CAPABILITIES:
        raise ValueError("invalid capabilities")
    for key, value in caps.items():
        _identity(key, "capability.key")
        if type(value) is not bool:
            raise ValueError(f"capability {key}: value must be bool")

    resources = manifest["resources"]
    if not isinstance(resources, list) or not 1 <= len(resources) <= MAX_RESOURCES:
        raise ValueError("invalid resources inventory")
    seen_resources = set()
    for i, res in enumerate(resources):
        validate_resource(res, i)
        rid = res["id"]
        if rid in seen_resources:
            raise ValueError(f"resource[{i}]: duplicate resource id")
        seen_resources.add(rid)

    memory = manifest["memory_map"]
    if not isinstance(memory, list) or not 1 <= len(memory) <= MAX_MEMORY_REGIONS:
        raise ValueError("invalid memory map")
    seen_names = set()
    for i, region in enumerate(memory):
        validate_memory_region(region, i)
        if region["name"] in seen_names:
            raise ValueError(f"memory[{i}]: duplicate region name")
        seen_names.add(region["name"])

    components = manifest["components"]
    if not isinstance(components, list) or not 1 <= len(components) <= MAX_COMPONENTS:
        raise ValueError("invalid components inventory")
    seen_components = set()
    for i, comp in enumerate(components):
        validate_component(comp, i)
        if comp["id"] in seen_components:
            raise ValueError(f"component[{i}]: duplicate component id")
        seen_components.add(comp["id"])

    evidence = manifest["evidence_refs"]
    if not isinstance(evidence, dict) or not evidence:
        raise ValueError("invalid evidence references")
    for key, value in evidence.items():
        _identity(key, "evidence.key")
        if not isinstance(value, str) or not DIGEST.fullmatch(value):
            raise ValueError(f"evidence[{key}]: must be a digest")

    return manifest


def manifest_sha256(manifest):
    """Compute deterministic SHA-256 of a validated manifest."""
    encoded = json.dumps(manifest, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=True, allow_nan=False)
    return hashlib.sha256(encoded.encode("ascii")).hexdigest()


def reconcile_manifests(primary, secondary, *, expected_match=True):
    """Compare two platform manifests for identity consistency.

    Returns a reconciliation record. If expected_match is True, raises
    ValueError when manifests differ in any field beyond evidence_refs.
    """
    validate_manifest(primary)
    validate_manifest(secondary)
    if primary["target_id"] != secondary["target_id"]:
        raise ValueError("target identity mismatch between manifests")
    differences = []
    for key in ("isa", "core", "core_revision", "execution_mode", "board",
                "board_revision", "configuration_sha256", "toolchain",
                "toolchain_version"):
        if primary[key] != secondary[key]:
            differences.append(key)
    if differences:
        if expected_match:
            raise ValueError(f"manifest fields differ: {differences}")
        return {"schema": "zarc.manifest-reconciliation/1",
                "target_id": primary["target_id"],
                "match": False, "differences": differences}
    return {"schema": "zarc.manifest-reconciliation/1",
            "target_id": primary["target_id"],
            "match": True, "differences": []}