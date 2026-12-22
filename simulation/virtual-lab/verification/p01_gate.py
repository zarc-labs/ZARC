# SPDX-License-Identifier: Apache-2.0
"""P01 selected-scope evidence gate. Never promotes full VHL or physical acceptance."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET
from p01_metrics import verify as verify_metrics
from p01_replay import verify as verify_replay
from p01_images import verify as verify_images

ROLES=("front","rear","body","power")


def suite_results(node):
    """Suite results only, so the <statistics> block cannot be read as one."""
    for child in node:
        if child.tag=="suite":
            yield child
            yield from suite_results(child)

EXPECTED={
    "p01-results": {"Native P01 Controller Drives Physical Pin Mapping Through Runtime"},
    "p01-network-results": {
        "Two Actual Runtime Applications Communicate Over CAN FD",
        "Four Actual Runtime Applications On Independent CAN FD Segments",
        "Four Native ECUs Close Thermal Feedback Through ADC And PWM",
        "Native Maintenance Hold Requires Fresh Zero Demand Before Recovery",
        "Native CAN Loss Requires Fresh Zero Demand Before Recovery",
        "Native Configuration Variant Changes PWM Without Changing Domain Source",
        "Native Supply Voltage Feedback Inhibits And Recovers Selected Load",
        "Native Position Feedback Closes Spring Return Actuator Loop"},
    "p01-replay-results": {"Four Native ECUs Close Thermal Feedback Through ADC And PWM"},
    "p01-hpc-results": {"Four Native ECUs And Linux HPC Exchange Actual Ethernet Telemetry"},
    "p01-plant-hpc-results": {"Five Node Thermal Plant With Native HPC Logical Grant Barrier"},
}
MANIFESTS={
    "p01-evidence": {f"build/p01/zephyr/zephyr.{ext}" for ext in ("elf","bin","hex")},
    "p01-network-evidence": {f"build/p01-network/{role}/zephyr/zephyr.{ext}"
                            for role in (*ROLES,"front-variant","front-supply","front-position") for ext in ("elf","bin","hex")},
    "p01-hpc-evidence": {"build/p01-hpc/overlay/p01-hpc",
                          "build/p01-hpc/buildroot/images/Image",
                          "build/p01-hpc/buildroot/images/rootfs.ext4"},
}
BLOCKERS=[
    "Full P01 hardware BOM and virtual model admission not established",
    "Exact heterogeneous CPU/kernel/peripheral clock synchronization not established",
    "Native communication-loss injection, reset reconciliation, persistent diagnostics and update/rollback not established",
    "Full applicable SRS 3.0.0 criterion-level trace review and independent acceptance not established",
    "Physical board identity, independent measurements and physical correlation not established",
]
def digest(p):
    sha = hashlib.sha256()
    with p.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()
def bounded(p, limit):
    if not p.is_file() or p.stat().st_size==0 or p.stat().st_size>limit:
        raise ValueError(f"missing, empty or oversized evidence: {p}")
    return p.read_text(encoding="utf-8")
def verify_manifest(root, directory, expected, commit):
    folder=root/"build"/directory
    if bounded(folder/"source-commit.txt",128).strip()!=commit:
        raise ValueError(f"{directory}: wrong source revision")
    actual={}
    for line in bounded(folder/"images.sha256",65536).splitlines():
        m=re.fullmatch(r"([0-9a-f]{64}) [ *](.+)",line)
        if not m or m[2] not in expected or m[2] in actual:
            raise ValueError(f"{directory}: malformed, unexpected or duplicate artifact")
        artifact=root/m[2]
        if not artifact.is_file() or artifact.stat().st_size==0 or digest(artifact)!=m[1]:
            raise ValueError(f"{directory}: missing or changed artifact: {m[2]}")
        actual[m[2]]=m[1]
    if set(actual)!=expected: raise ValueError(f"{directory}: incomplete artifact inventory")
    return actual

def verify_robot(folder, expected):
    paths=[folder/"robot_output.xml"]
    if not paths[0].is_file(): raise ValueError(f"{folder}: missing designated Robot result")
    seen=set()
    for path in paths:
        raw=bounded(path,32*1024*1024)
        if "<!DOCTYPE" in raw or "<!ENTITY" in raw: raise ValueError("unexpected XML declaration")
        root=ET.fromstring(raw)
        if root.tag!="robot": raise ValueError("not a Robot result")
        # A suite-level setup or teardown failure is a contradiction even when
        # every recorded test status passed. Only suite results count: the
        # <statistics> block also contains an element named "suite" with no status.
        for suite in suite_results(root):
            status=suite.find("status")
            if status is None or status.get("status")!="PASS":
                raise ValueError(f"suite-level status is not passing: {suite.get('name') or path}")
        # A failure raised outside any <test> body, such as a suite teardown
        # error, is recorded only in the Robot <errors> block. Any FAIL or ERROR
        # message contradicts the retained report, including one inside a
        # keyword tree whose own status was recorded as passing.
        for message in root.iter("msg"):
            if (message.get("level") or "").upper() in ("FAIL","ERROR"):
                raise ValueError(f"{folder}: recorded failure message")
        for t in root.iter("test"):
            name=t.get("name")
            status=t.find("status")
            if name in seen or name not in expected or status is None or status.get("status")!="PASS":
                raise ValueError(f"unexpected, duplicate or non-passing test: {name}")
            seen.add(name)
    if seen!=expected: raise ValueError(f"{folder}: missing expected tests")
    return sorted(seen)

def oracle(path):
    spec=importlib.util.spec_from_file_location(path.stem,path)
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module.verify

def verify_retained_images(root):
    """Check all manifest-allocated MCU images without changing the test gate."""
    folders = {"single": root / "build/p01/zephyr"}
    for role in (*ROLES, "front-variant", "front-supply", "front-position"):
        folders[role] = root / "build/p01-network" / role / "zephyr"
    return {role: verify_images(folder / "zephyr.elf", folder / "zephyr.bin",
                                folder / "zephyr.hex")
            for role, folder in folders.items()}

def assess(root, commit):
    if not re.fullmatch(r"[0-9a-f]{40}",commit): raise ValueError("invalid commit")
    if subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()!=commit:
        raise ValueError("checkout does not match requested revision")
    hashes={}
    for d,expected in MANIFESTS.items():
        hashes.update(verify_manifest(root,d,expected,commit))
    image_equivalence=verify_retained_images(root)
    tests={d:verify_robot(root/"build"/d,expected) for d,expected in EXPECTED.items()}
    renode=root/"simulation/renode"; hpc=root/"build/p01-hpc-evidence"
    oracle(renode/"verify_p01_hpc.py")(bounded(hpc/"hpc-uart.log",16*1024*1024))
    trace=root/"build/p01-plant-evidence/hpc/grants.jsonl"
    oracle(renode/"verify_p01_plant.py")(bounded(trace,65536),bounded(hpc/"plant-hpc-uart.log",16*1024*1024))
    metrics=verify_metrics(root/"build/p01-plant-evidence/hpc")
    replay=verify_replay(root/"build/p01-plant-evidence/embedded/grants.jsonl",root/"build/p01-replay-plant/embedded/grants.jsonl")
    return {"schema":"zarc.p01-selected-evidence/1","commit":commit,
            "selected_verdict":"PASS_SCOPED","full_virtual_acceptance":"BLOCKED",
            "physical_acceptance":"NOT RUN","product_acceptance":"NOT RUN",
            "tests":tests,"artifacts":hashes,"plant_trace_sha256":digest(trace),
            "native_owner_metrics":metrics,"logical_replay":replay,
            "embedded_image_equivalence":image_equivalence,
            "blockers":BLOCKERS,"provenance":"local evidence consistency; independent review required"}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--commit",required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--require-full",action="store_true")
    args=p.parse_args()
    try:
        report=assess(args.root.resolve(),args.commit)
        code=2 if args.require_full else 0
    except (OSError,ValueError,KeyError,TypeError,ET.ParseError,subprocess.CalledProcessError) as e:
        report={"schema":"zarc.p01-selected-evidence/1","commit":args.commit,
                "selected_verdict":"FAIL","full_virtual_acceptance":"BLOCKED",
                "physical_acceptance":"NOT RUN","product_acceptance":"NOT RUN",
                "error":str(e),"blockers":BLOCKERS}
        code=1
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(report["selected_verdict"],report["full_virtual_acceptance"])
    if report.get("error"):
        print("Evidence rejection:",report["error"])
    return code
if __name__=="__main__": raise SystemExit(main())
