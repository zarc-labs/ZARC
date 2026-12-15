"""Run the existing native QEMU logical fixture on a provisioned host."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

BOARD = "qemu_cortex_m3"
BOARDS = (BOARD, "qemu_riscv32")
FIXTURE = "simulation/providers/qemu"
# The Zephyr revision every other consumer pins (tools/verify-dependency-source.sh,
# simulation/hardware-validation/run.py, simulation/virtual-lab/target-boot/run.py).
# Resolving the local v4.2.0 tag instead would accept whatever the tag points at
# on this host, so the tag is only checked against this constant.
ZEPHYR_COMMIT = "413b789deb391d3a37d06b463288a5fe765ee57e"
COMMIT = re.compile(r"[0-9a-f]{40}")

from ._utilities import require
from .native_progress import stage, control_observer


def digest(path):
    require(path.is_file() and not path.is_symlink(), "required regular file missing")
    with path.open("rb") as stream:
        result = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def query(argv, cwd):
    return subprocess.check_output(argv, cwd=cwd, text=True, timeout=30).strip()


def build_plan(checkout, output, west, binary, board=BOARD):
    """Fixed fixture and admitted targets; no arbitrary image or command arguments."""
    require(type(board) is str and board in BOARDS, "unsupported QEMU board")
    elf = output / "build" / "zephyr" / "zephyr.elf"
    launch = [sys.executable, str(checkout / FIXTURE / "run.py"), str(binary),
              str(elf), str(output / "uart.txt")]
    if board != BOARD:
        launch.extend(("--board", board))
    return ([str(west), "build", "-p", "always", "-b", board,
             str(checkout / FIXTURE), "-d", str(output / "build")], launch, elf)


def execute(source_root, source_commit, zephyr_workspace, sdk, binary, output, board=BOARD):
    """Build and execute the pinned fixture; raise on missing tools or failed evidence."""
    stage("PREFLIGHT")
    require(type(board) is str and board in BOARDS, "unsupported QEMU board")
    require(type(source_commit) is str and COMMIT.fullmatch(source_commit), "invalid source revision")
    source_root, workspace, sdk, binary, output = (Path(p).resolve() for p in
        (source_root, zephyr_workspace, sdk, binary, output))
    require(not output.exists() and all(output != root and root not in output.parents
        for root in (source_root, workspace, sdk)), "output must be new and outside source and toolchain")
    require(source_root.is_dir() and (workspace / ".west").is_dir(), "source or west workspace missing")
    require(binary.is_file() and os.access(binary, os.X_OK), "QEMU executable unavailable")
    require((sdk / "sdk_version").is_file() and (sdk / "sdk_version").read_text().strip() == "0.17.2",
            "Zephyr SDK 0.17.2 required")
    west = shutil.which("west")
    require(west is not None, "west executable unavailable")
    require(query(["git", "rev-parse", "HEAD"], source_root) == source_commit,
            "source revision mismatch")
    zephyr = workspace / "zephyr"
    require(zephyr.is_dir(), "Zephyr source missing")
    zephyr_commit = query(["git", "rev-parse", "HEAD"], zephyr)
    tag_commit = query(["git", "rev-parse", "v4.2.0^{commit}"], zephyr)
    require(COMMIT.fullmatch(zephyr_commit) and zephyr_commit == ZEPHYR_COMMIT,
            f"Zephyr v4.2.0 at {ZEPHYR_COMMIT} required")
    require(tag_commit == ZEPHYR_COMMIT, "Zephyr v4.2.0 tag does not name the pinned commit")
    require(not query(["git", "status", "--porcelain"], zephyr), "Zephyr source is not clean")
    binary_hash = digest(binary)
    version = query([str(binary), "--version"], source_root)
    require(digest(binary) == binary_hash, "QEMU executable changed during version query")
    require(bool(version) and len(version) <= 8192, "invalid QEMU version response")
    from simulation.renode.lab import run_command
    from .cross_provider import qemu_observations, read_bounded
    output.mkdir(parents=True, exist_ok=False)
    checkout = output / "checkout"
    log = output / "console.log"
    env = dict(os.environ, ZEPHYR_BASE=str(zephyr), ZEPHYR_SDK_INSTALL_DIR=str(sdk),
               GITHUB_WORKSPACE=str(checkout))
    stage("PREPARE_CHECKOUT")
    run_command(["git", "worktree", "add", "--detach", str(checkout), source_commit],
                source_root, env, log, 120)
    try:
        build, launch, elf = build_plan(checkout, output, west, binary, board)
        stage("BUILD_FIRMWARE")
        run_command(build, workspace, env, log, 900)
        elf_hash = digest(elf)
        require(digest(binary) == binary_hash, "QEMU executable changed before launch")
        stage("EXECUTE_FIXTURE")
        control = control_observer()
        if control is None:
            run_command(launch, checkout, env, log, 60)
        else:
            from .qemu_control import available
            require(available(), "local QMP unavailable")
            # An owner-private socket only, never a TCP monitor.
            with TemporaryDirectory(prefix="zarc-qmp-") as directory:
                endpoint = Path(directory) / "monitor.sock"
                require(len(os.fsencode(endpoint)) < 100 and "," not in str(endpoint),
                        "invalid private QMP socket path")
                control(endpoint)
                try:
                    run_command(launch + ["--qmp-socket", str(endpoint)],
                                checkout, env, log, 60)
                finally:
                    control(None)
        stage("VALIDATE_CAPTURE")
        require(digest(binary) == binary_hash, "QEMU executable changed during execution")
        raw = read_bounded(output / "uart.txt")
        observations = qemu_observations(raw)
        require(digest(elf) == elf_hash, "firmware changed during execution")
        record = {"schema": "zarc.qemu-native-provider/1", "provider": "qemu-arm-native" if board == BOARD else "qemu-riscv32-native",
                  "source_commit": source_commit, "zephyr_commit": zephyr_commit,
                  "sdk_version": "0.17.2", "qemu_version": version, "qemu_sha256": binary_hash,
                  "board": board, "elf_sha256": elf_hash,
                  "uart_sha256": hashlib.sha256(raw).hexdigest(), "observations": observations,
                  "native_result": "PASS", "acceptance": "NOT RUN",
                  "limitations": ["single logical fixture", "no synchronized multi-provider time",
                                  "no cross-target hardware, physical timing or peripheral equivalence"]}
    finally:
        stage("CLEANUP_CHECKOUT")
        run_command(["git", "worktree", "remove", "--force", str(checkout)],
                    source_root, env, log, 120)
    stage("RETAIN_REPORT")
    with (output / "qemu-provider.json").open("x", encoding="utf-8") as target:
        json.dump(record, target, indent=2, sort_keys=True)
        target.write("\n")
    return record
