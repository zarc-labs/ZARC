"""Compile and execute the fixed whole-vehicle fixture as host-native processes."""
# SPDX-License-Identifier: Apache-2.0
from hashlib import sha256
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile

from .reference_graph_campaign import run_reference_graph
from .reference_topology import fingerprint
from .reference_vehicle_demo import build_demo, run_demo
from engineering.output_policy import checkout_root

SOURCE = checkout_root(__file__) / "simulation/vehicle/reference_host_model.c"
# Explicit fixed input order; state prefix only for stateful fixture roles.
STATE = {"motor": ("speed",), "bms": ("soc",)}

# Declared domain reference packs against the one shared core (ZARC-ADOPT-074).
# Product algorithms stay separate: each pack declares its own compiled role
# functions and domain dependencies, and every pack carries the same scope
# exclusions. Nothing here builds a common runtime, claims calibration or
# asserts safety assumptions.
DOMAIN_PACKS = ("body", "sensor", "thermal_supervision")
PACK_SCOPE_EXCLUSIONS = {"calibration": "NOT DECLARED", "safety_assumptions": "NOT ASSERTED",
                         "common_runtime_build": "NOT RUN", "independent_verification": "NOT RUN",
                         "physical_execution": "NOT RUN"}
PACK_ROLE_ALLOCATION = {"body": ("body", "zone_fl", "zone_fr", "zone_rl", "zone_rr"),
                        "sensor": ("adas", "sensor"),
                        "thermal_supervision": ("bms", "charger", "thermal")}
PACK_DEPENDENCIES = {"body": ("zone frame state inputs", "body fixture state inputs"),
                     "sensor": ("sensor validity inputs", "adas decision inputs"),
                     "thermal_supervision": ("battery state-of-charge inputs",
                                             "charger connection inputs")}


def compiled_role_inventory():
    """The role identities the fixed host fixture core actually compiles."""
    text = SOURCE.read_text(encoding="utf-8")
    return sorted(set(re.findall(r'ROLE\("([a-z_]+)"', text)))


def declare_reference_packs():
    """Declare the benign body, sensor and thermal-supervision packs.

    All packs resolve against the same fixture core digest; roles the packs
    do not allocate are declared unallocated rather than silently dropped.
    """
    roles = compiled_role_inventory()
    covered = {role for pack_roles in PACK_ROLE_ALLOCATION.values() for role in pack_roles}
    return {"schema": "zarc.domain-reference-packs/1",
            "core": {"model": "simulation/vehicle/reference_host_model.c",
                     "source_sha256": sha256(SOURCE.read_bytes()).hexdigest(),
                     "shared_by_all_packs": True},
            "framework": "reusable graph adapter and host fixture core",
            "packs": [{"pack": pack, "domain": pack, "roles": sorted(PACK_ROLE_ALLOCATION[pack]),
                       "domain_dependencies": list(PACK_DEPENDENCIES[pack]),
                       "product_algorithms": "compiled-role-functions",
                       "scope_exclusions": dict(PACK_SCOPE_EXCLUSIONS)}
                      for pack in DOMAIN_PACKS],
            "unallocated_roles": sorted(set(roles) - covered),
            "acceptance": "NOT RUN"}


def validate_reference_packs(document):
    """Refuse packs that leave the shared core, the compiled inventory or exclusions.

    A pack may not name a role the fixed core does not compile, allocate one
    role to two packs, declare a different core identity, or overclaim a scope
    exclusion (any disposition other than the declared NOT DECLARED /
    NOT ASSERTED / NOT RUN value is refused).
    """
    if not isinstance(document, dict) or document.get("schema") != "zarc.domain-reference-packs/1":
        raise ValueError("invalid reference pack document")
    roles = compiled_role_inventory()
    core = document.get("core")
    if not isinstance(core, dict) or set(core) != {"model", "source_sha256", "shared_by_all_packs"}:
        raise ValueError("invalid shared core declaration")
    if core["model"] != "simulation/vehicle/reference_host_model.c" or core["shared_by_all_packs"] is not True:
        raise ValueError("packs must share the one reference core")
    if core["source_sha256"] != sha256(SOURCE.read_bytes()).hexdigest():
        raise ValueError("core identity does not match the fixed fixture source")
    packs = document.get("packs")
    if not isinstance(packs, list) or not 1 <= len(packs) <= len(DOMAIN_PACKS):
        raise ValueError("invalid pack inventory")
    seen, covered = set(), set()
    for pack in packs:
        if not isinstance(pack, dict) or set(pack) != {"pack", "domain", "roles", "domain_dependencies",
                                                       "product_algorithms", "scope_exclusions"}:
            raise ValueError("invalid reference pack")
        if pack["pack"] not in DOMAIN_PACKS or pack["pack"] in seen:
            raise ValueError("unknown or duplicate pack")
        seen.add(pack["pack"])
        exclusions = pack["scope_exclusions"]
        if not isinstance(exclusions, dict) or set(exclusions) != set(PACK_SCOPE_EXCLUSIONS):
            raise ValueError("pack scope exclusions incomplete")
        for name, value in exclusions.items():
            if value != PACK_SCOPE_EXCLUSIONS[name]:
                raise ValueError("scope exclusion overclaim: " + name)
        for role in pack["roles"]:
            if role not in roles:
                raise ValueError("pack role not compiled by the shared core")
            if role in covered:
                raise ValueError("role allocated to two packs")
            covered.add(role)
    unallocated = document.get("unallocated_roles")
    if not isinstance(unallocated, list) or sorted(set(unallocated)) != sorted(set(roles) - covered):
        raise ValueError("unallocated role inventory mismatch")
    return {"schema": "zarc.domain-reference-packs-validation/1", "validation": "VALID",
            "packs": len(packs), "roles": len(roles), "unallocated_roles": len(unallocated),
            "common_runtime_build": "NOT RUN", "independent_verification": "NOT RUN",
            "acceptance": "NOT RUN"}


class HostModel:
    def __init__(self, binary, digest, role, inputs, outputs, initial):
        self.binary, self.digest, self.role = binary, digest, role
        self.inputs, self.outputs, self.initial = tuple(inputs), tuple(outputs), dict(initial)

    def reset(self):
        self.value = dict(self.initial)
        return dict(self.value)

    def step(self, time_ms, step_ms, inputs):
        if set(inputs) != set(self.inputs):
            raise ValueError("host fixture input mismatch")
        args = [self.value[k] for k in STATE.get(self.role, ())] + [inputs[k] for k in self.inputs]
        if any(type(v) is not int or not -1000000 <= v <= 1000000 for v in args):
            raise ValueError("host fixture integer domain exceeded")
        if sha256(self.binary.read_bytes()).hexdigest() != self.digest:
            raise ValueError("host executable changed")
        raw = subprocess.check_output([str(self.binary), self.role, *map(str, args)],
                                      timeout=5, stderr=subprocess.DEVNULL)
        if len(raw) > 256 or not re.fullmatch(rb"-?\d+( -?\d+)*\n", raw):
            raise ValueError("invalid host fixture output")
        vals = [int(x) for x in raw.split()]
        if len(vals) != len(self.outputs) or any(abs(v) > 1000000 for v in vals):
            raise ValueError("host fixture output inventory mismatch")
        self.value = dict(zip(self.outputs, vals))
        return dict(self.value)


def run_host_campaign(*, observer=None, transport=None):
    """Use a provisioned local C compiler, no download or simulator fallback."""
    cc = shutil.which("cc")
    if cc is None:
        raise RuntimeError("host C compiler unavailable")
    cc = Path(cc).resolve()
    compiler_sha = sha256(cc.read_bytes()).hexdigest()
    version = subprocess.check_output([str(cc), "--version"], timeout=10).decode().splitlines()[0]
    source = SOURCE.read_bytes()
    with tempfile.TemporaryDirectory(prefix="zarc-host-") as folder:
        root = Path(folder)
        copied = root / "fixture.c"
        copied.write_bytes(source)
        binary = root / "fixture"
        subprocess.run([str(cc), "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
                        str(copied), "-o", str(binary)], check=True, timeout=30)
        artifact = binary.read_bytes()
        digest = sha256(artifact).hexdigest()
        topology, catalog, campaign, _, functional = build_demo()
        for p in catalog["profiles"]:
            p.update(provider="host-c-fixture", processor=platform.machine() or "unknown", os="host",
                     firmware_sha256=digest)
        topology["id"] = "whole-vehicle-host-c-fixture"
        topology["catalog_sha256"] = fingerprint(catalog)
        campaign["topology_sha256"] = fingerprint(topology)
        models = {role: HostModel(binary, digest, role, comp["inputs"], comp["outputs"], functional[role].initial)
                  for role, comp in campaign["graph"]["components"].items()}
        run = run_reference_graph(topology, catalog, campaign, {p["id"]: artifact for p in catalog["profiles"]},
                                  models, expected_topology_sha256=fingerprint(topology),
                                  expected_catalog_sha256=fingerprint(catalog), expected_campaign_sha256=fingerprint(campaign), observer=observer, transport=transport)
        if sha256(binary.read_bytes()).hexdigest() != digest or sha256(cc.read_bytes()).hexdigest() != compiler_sha:
            raise ValueError("host executable or compiler changed during campaign")
    reference = run_demo()
    actual = run["record"]["graph_run"]["record"]["frames"]
    expected = reference["record"]["graph_run"]["record"]["frames"]
    if actual != expected:
        raise ValueError("host C and Python logical frames disagree")
    record = {"schema": "zarc.reference-host-campaign/1", "source_sha256": sha256(source).hexdigest(),
              "compiler_sha256": compiler_sha, "compiler_version": version, "binary_sha256": digest,
              "host_machine": platform.machine(), "host_execution": "COMPLETED", "comparison": "MATCH",
              "compared_frames": len(actual), "executed_role_steps": sum(len(f["outputs"]) for f in actual),
              "reference_sha256": reference["record_sha256"], "host_graph": run,
              "target_emulator_execution": "NOT RUN", "wire_execution": "NOT RUN",
              "physical_correlation": "NOT RUN", "acceptance": "NOT RUN", "conformance": "C0"}
    return {"record": record, "record_sha256": fingerprint(record)}


if __name__ == "__main__":
    import json
    print(json.dumps(run_host_campaign(), indent=2, sort_keys=True))
