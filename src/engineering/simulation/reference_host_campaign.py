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

SOURCE = Path(__file__).resolve().parents[3] / "simulation/vehicle/reference_host_model.c"
# Explicit fixed input order; state prefix only for stateful fixture roles.
STATE = {"motor": ("speed",), "bms": ("soc",)}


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
