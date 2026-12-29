"""Execute and retain a bounded ARM/RISC-V QEMU logical regression campaign."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil

from .qemu_native_evidence import BOARDS, hex_value, verify, require


def execute_run(**kwargs):
    from .qemu_provider import execute
    return execute(**kwargs)


def run(source_root, source_commit, zephyr_workspace, sdk, binaries, output, repeats=2):
    require(hex_value(source_commit, 40), "invalid source revision")
    require(type(repeats) is int and 2 <= repeats <= 4, "require two to four repeats per target")
    require(type(binaries) is dict and set(binaries) == set(BOARDS), "exact ARM/RISC-V binary inventory required")
    source, workspace, sdk, output = (Path(p).resolve() for p in
                                       (source_root, zephyr_workspace, sdk, output))
    require(not output.exists() and all(output != p and p not in output.parents
                                        for p in (source, workspace, sdk)), "output must be new and outside inputs")
    require(source.is_dir() and (workspace / ".west").is_dir() and sdk.is_dir(), "missing source or toolchain")
    paths = {board: Path(binary).resolve() for board, binary in binaries.items()}
    require(all(p.is_file() and os.access(p, os.X_OK) for p in paths.values()),
            "required QEMU executable unavailable")
    require(len(set(paths.values())) == len(BOARDS), "distinct target executables required")
    require(shutil.which("west") is not None, "west executable unavailable")
    output.mkdir(parents=True, exist_ok=False)
    results, tools, reference, zephyr = [], {}, None, None
    for board in BOARDS:
        for index in range(1, repeats + 1):
            folder = output / f"{board}-{index:02d}"
            returned = execute_run(source_root=source, source_commit=source_commit,
                                   zephyr_workspace=workspace, sdk=sdk, binary=paths[board],
                                   output=folder, board=board)
            path = folder / "qemu-provider.json"
            from .cross_provider import read_bounded
            raw = read_bounded(path)
            digest = hashlib.sha256(raw).hexdigest()
            record = json.loads(raw)
            require(record == returned, "provider report differs from persisted record")
            # Compare the Zephyr revision across runs before the independent verifier: verify()
            # pins the revision to the provider constant, so checking after it would leave the
            # drift refusal below unreachable. Nothing is counted or published until verify()
            # has accepted this record.
            if zephyr is None:
                zephyr = record["zephyr_commit"]
            require(zephyr == record["zephyr_commit"], "Zephyr revision changed between runs")
            verified = verify(folder, source_commit, digest, paths[board])
            require(verified["board"] == board, "unexpected executed target")
            tool = (record["qemu_version"], record["qemu_sha256"], record["sdk_version"])
            require(tools.setdefault(board, tool) == tool, "target tool identity changed between runs")
            if reference is None:
                reference = verified["observations"]
            require(reference == verified["observations"], "cross-target logical mismatch")
            results.append({"id": folder.name, "board": board, "record_sha256": digest,
                            "elf_sha256": verified["elf_sha256"], "uart_sha256": verified["uart_sha256"],
                            "artifact_consistency": verified["artifact_consistency"]})
    report = {"schema": "zarc.qemu-native-campaign/1", "source_commit": source_commit,
              "zephyr_commit": zephyr, "repeats_per_target": repeats, "runs": results,
              "tools": {board: dict(zip(("version", "sha256", "sdk_version"), tool)) for board, tool in tools.items()},
              "elf_byte_identity_by_target": {board: len({r["elf_sha256"] for r in results if r["board"] == board}) == 1
                                               for board in BOARDS},
              "logical_comparison": "MATCH", "observations": reference,
              "execution_scope": "PROVIDER_NATIVE_BATCH", "independent_authentication": "NOT ASSERTED",
              "exact_timing": "NOT ASSERTED", "target_equivalence": "NOT ASSERTED", "acceptance": "NOT RUN"}
    # Publish a completion record only after all runs have been verified.
    raw = json.dumps(report, sort_keys=True, indent=2, allow_nan=False).encode() + b"\n"
    with (output / "campaign.json").open("xb") as stream:
        stream.write(raw)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("source-root", "zephyr-workspace", "sdk", "arm-qemu", "riscv-qemu", "output"):
        parser.add_argument("--" + flag, type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--repeats", type=int, default=2)
    args = parser.parse_args()
    try:
        run(args.source_root, args.source_commit, args.zephyr_workspace, args.sdk,
            {"qemu_cortex_m3": args.arm_qemu, "qemu_riscv32": args.riscv_qemu}, args.output, args.repeats)
    except (ValueError, OSError, RuntimeError) as exc:
        parser.exit(1, f"campaign failed: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
