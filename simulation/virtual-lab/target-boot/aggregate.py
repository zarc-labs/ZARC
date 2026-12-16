# SPDX-License-Identifier: Apache-2.0
"""Reconcile retained P01 and independent target-boot results for six ECU roles.

A scoped evidence consistency check; no physical readback, runtime network
integration or independent qualification is inferred.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET


def _load_local(name):
    """Import a module that sits next to this file, resolved by absolute path.

    A bare ``from run import ...`` resolves through sys.path and sys.modules,
    so under a repository-wide pytest collection it can pick up a different
    simulation directory's module with the same basename (for example
    simulation/hardware-validation/run.py, which defines no PROFILES).
    Deriving the path from __file__ keeps the import deterministic whether
    this file is run as a script, imported by a test, or collected from the
    repository root. See issue #1368.
    """
    path = Path(__file__).resolve().parent / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"_target_boot_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run = _load_local("run")
PROFILES, ARTIFACTS, capture, digest, marker = (
    run.PROFILES, run.ARTIFACTS, run.capture, run.digest, run.marker)


def read_record(path):
    if not path.is_file() or path.is_symlink() or not 0 < path.stat().st_size <= 4 * 1024 * 1024:
        raise ValueError(f"missing or invalid record: {path}")
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON field")
            result[key] = value
        return result
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def child(root, relative):
    path = root / relative
    if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():
        raise ValueError("invalid retained path")
    return path


def probe(root, role, commit):
    ecu, board, _, machine = PROFILES[role]
    result = read_record(child(root, "result.json"))
    expected = {"ecu": ecu, "role": role, "board": board, "source_commit": commit,
                "status": "PASS_SCOPED", "scope": "NATIVE_BOOT_PROBE",
                "load_contract": "DIRECT_ELF" if machine else "UPSTREAM_XILINX_RUNNER"}
    if any(result.get(key) != value for key, value in expected.items()):
        raise ValueError(f"{role}: wrong scope, configuration or verdict")
    before = result["build_artifact_sha256"]
    if not set(ARTIFACTS) <= set(before) or before != result["post_execution_artifact_sha256"]:
        raise ValueError(f"{role}: incomplete or inconsistent artifact identity")
    actual = capture(child(root, "build/zephyr"))
    if before != actual:
        raise ValueError(f"{role}: retained artifact bytes differ")
    uart = child(root, "uart.log")
    if uart.stat().st_size > 16 * 1024 * 1024 or digest(uart) != result["uart_sha256"] or not marker(role, uart.read_bytes()):
        raise ValueError(f"{role}: invalid native boot evidence")
    for field in ("qemu_sha256", "compiler_sha256", "linker_sha256"):
        if not re.fullmatch(r"[a-f0-9]{64}", result.get(field, "")):
            raise ValueError(f"{role}: missing tool identity")
    return {"ecu": ecu, "role": role, "board": board, "scope": "NATIVE_BOOT_PROBE",
            "artifacts": actual, "uart_sha256": result["uart_sha256"]}


def p01(root, commit):
    gate = read_record(child(root, "build/p01-hpc-evidence/selected-verdict.json"))
    if gate.get("schema") != "zarc.p01-selected-evidence/1" or gate.get("commit") != commit or gate.get("selected_verdict") != "PASS_SCOPED":
        raise ValueError("P01 gate missing or not passed for same revision")
    definitions = (
        ("ECU-HPC-001", "hpc", ("build/p01-hpc/overlay/p01-hpc", "build/p01-hpc/buildroot/images/Image", "build/p01-hpc/buildroot/images/rootfs.ext4")),
        ("ECU-ZONAL-001", "front", tuple(f"build/p01-network/front/zephyr/zephyr.{ext}" for ext in ("elf","bin","hex"))),
        ("ECU-ZONAL-002", "rear", tuple(f"build/p01-network/rear/zephyr/zephyr.{ext}" for ext in ("elf","bin","hex"))),
    )
    # Re-evaluate the real existing gate, rather than trusting a verdict string.
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "verification"))
    from p01_gate import assess
    from p01_images import verify as verify_images
    recomputed = assess(root, commit)
    if recomputed != gate:
        raise ValueError("P01 retained gate does not match recomputed result")
    rows = []
    for ecu, role, paths in definitions:
        actual = {name: digest(child(root, name)) for name in paths}
        if any(gate["artifacts"].get(name) != h for name, h in actual.items()):
            raise ValueError(f"{role}: P01 artifact mismatch")
        row = {"ecu": ecu, "role": role, "scope": "P01_SELECTED_NETWORK", "artifacts": actual}
        if role in ("front", "rear"):
            folder = root / "build/p01-network" / role / "zephyr"
            row["file_image_equivalence"] = verify_images(folder / "zephyr.elf", folder / "zephyr.bin", folder / "zephyr.hex")
        rows.append(row)
    return rows


def reconcile(root, targets, commit):
    if not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("invalid commit")
    rows = p01(root, commit)
    rows.extend(probe(child(targets, role), role, commit) for role in PROFILES)
    if len(rows) != 6 or len({r["ecu"] for r in rows}) != 6:
        raise ValueError("six distinct roles required")
    return {"schema": "zarc.vhl-six-role-evidence/1", "source_commit": commit,
            "result": "MATCHED_SCOPED_EVIDENCE", "roles": rows,
            "integrated_six_ecu_execution": "NOT RUN",
            "full_virtual_acceptance": "BLOCKED", "physical_acceptance": "NOT RUN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--targets", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = reconcile(args.root.resolve(), args.targets.resolve(), args.commit)
        code = 0
    except (OSError, ValueError, KeyError, TypeError, ET.ParseError, subprocess.SubprocessError) as error:
        report = {"result": "FAIL", "error": str(error), "full_virtual_acceptance": "BLOCKED"}
        code = 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
