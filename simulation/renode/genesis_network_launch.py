"""Generate the candidate six-node virtual lab launch configuration.

The operator owns isolated TAP interfaces and must provision both simulators.
No device, process, network or firmware execution is started by this tool.
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROLES = ("front-left", "front-right", "rear-left", "rear-right", "cabin")
REQUIRED = tuple(role + "/zephyr/zephyr.elf" for role in ROLES) + (
    "overlay/genesis-hpc", "buildroot/images/Image", "buildroot/images/rootfs.ext4",
)


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(path):
    need(path.is_file() and not path.is_symlink(), "regular artifact required: " + str(path))
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def monitor_path(path):
    value = str(path)
    need(re.fullmatch(r"/[A-Za-z0-9_./-]+", value), "unsafe monitor path")
    return "@" + value


def generate(source, artifacts, output, renode_tap, qemu_tap):
    need("," not in str(artifacts), "QEMU artifact path contains option separator")
    source, artifacts = source.resolve(strict=True), artifacts.resolve(strict=True)
    need(output.is_absolute() and not output.exists() and output.parent.is_dir(),
         "new absolute output directory required")
    need(output.resolve() != source and source not in output.resolve().parents,
         "launch output must be outside source")
    need(all(re.fullmatch(r"[a-zA-Z0-9_-]{1,15}", name) for name in (renode_tap, qemu_tap))
         and renode_tap != qemu_tap, "distinct operator-provisioned TAP names required")
    revision = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    need(re.fullmatch(r"[a-f0-9]{40}", revision)
         and (artifacts / "source-commit.txt").read_text().strip() == revision,
         "artifact source revision mismatch")
    need(not subprocess.check_output(["git", "-C", str(source), "status", "--porcelain",
                                      "--untracked-files=no"], text=True).strip(),
         "clean tracked source required")
    pins = {}
    manifest = artifacts / "images.sha256"
    need(manifest.is_file() and not manifest.is_symlink() and manifest.stat().st_size <= 4096,
         "bounded build manifest required")
    for line in manifest.read_text(encoding="ascii").splitlines():
        # The build emits an arm64 kernel named "Image", so the manifest name
        # class carries upper case; only REQUIRED names are admitted below.
        match = re.fullmatch(r"([a-f0-9]{64})  ([A-Za-z0-9./_-]+)", line)
        need(match is not None, "invalid manifest line")
        sha, name = match.groups()
        need(name in REQUIRED and name not in pins, "unexpected artifact")
        pins[name] = sha
    need(set(pins) == set(REQUIRED), "incomplete image inventory")
    for name in REQUIRED:
        need(digest(artifacts / name) == pins[name], "image digest mismatch: " + name)
    board = source / "simulation/renode/nucleo_h743zi.repl"
    model_hash = digest(board)
    lines = [
        'emulation CreateSwitch "genesisSwitch"',
        'emulation SetGlobalQuantum "0.000025"',
        'emulation SetGlobalSerialExecution True',
        'emulation CreateTap "' + renode_tap + '" "genesisTap" true',
        'connector Connect host.genesisTap genesisSwitch',
    ]
    for role in ROLES:
        lines.extend([
            'mach create "' + role + '"',
            "machine LoadPlatformDescription " + monitor_path(board),
            "sysbus LoadELF " + monitor_path(artifacts / role / "zephyr/zephyr.elf"),
            "connector Connect sysbus.ethernet genesisSwitch",
            "sysbus.usart3 CreateFileBackend " + monitor_path(output / (role + ".uart")) + " true",
        ])
    # The script intentionally leaves machines paused for operator inspection.
    qemu = ["qemu-system-aarch64", "-machine", "virt", "-cpu", "cortex-a53",
            "-m", "512", "-smp", "1", "-nographic", "-monitor", "none", "-no-reboot",
            "-kernel", str(artifacts / "buildroot/images/Image"),
            "-append", "rootwait root=/dev/vda ro init=/genesis-hpc console=ttyAMA0 panic=1",
            "-drive", "file=" + str(artifacts / "buildroot/images/rootfs.ext4")
            + ",if=none,format=raw,id=root,readonly=on",
            "-device", "virtio-blk-pci,drive=root",
            "-netdev", "tap,id=genesis,ifname=" + qemu_tap + ",script=no,downscript=no",
            "-device", "virtio-net-pci,netdev=genesis,mac=02:00:00:00:00:10"]
    output.mkdir(mode=0o700)
    (output / "genesis.resc").write_text("\n".join(lines)+"\n", encoding="ascii")
    (output / "qemu-argv.json").write_text(json.dumps(qemu, indent=2)+"\n", encoding="utf-8")
    (output / "launch-manifest.json").write_text(json.dumps({
        "source_commit": revision, "artifact_sha256": pins, "model_sha256": model_hash,
        "renode_tap": renode_tap, "qemu_tap": qemu_tap, "scope": "VIRTUAL_GPIO_BENCH_CANDIDATE",
        "execution": "NOT RUN", "acceptance": "NOT RUN",
    }, indent=2, sort_keys=True)+"\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--renode-tap", required=True, help="trusted isolated TAP, already provisioned")
    parser.add_argument("--qemu-tap", required=True, help="trusted isolated TAP, already provisioned")
    args = parser.parse_args()
    try:
        generate(args.source, args.artifacts, args.output, args.renode_tap, args.qemu_tap)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print("Genesis launch configuration refused: " + str(error), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
