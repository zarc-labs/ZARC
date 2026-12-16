"""Execute the existing native P01 build scripts for an admitted project."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

from .lockstep_native_campaign import check_source, require
from .p01_demo import stop_process
from .p01_project import inspect_build, parse_bytes

BUILDROOT_REVISION = "ffbffaea9f3fa08a5bdbad772441ee8e0e506401"


def execute(source, revision, project, project_sha256, buildroot, timeout=10800):
    """Trusted operator CLI, fixed topology only; no renderer commands or paths."""
    require(not Path(project).is_symlink(), "project must not be a symlink")
    source, project, buildroot = map(lambda x: Path(x).resolve(strict=True),
                                     (source, project, buildroot))
    require(re.fullmatch(r"[a-f0-9]{40}", revision) is not None
            and re.fullmatch(r"[a-f0-9]{64}", project_sha256) is not None,
            "exact source and project pins required")
    require(type(timeout) is int and 1 <= timeout <= 14400, "invalid build deadline")
    require(project.is_file() and 0 < project.stat().st_size <= 294912,
            "invalid project size")
    def admitted():
        require(not project.is_symlink() and project.is_file(), "invalid project input")
        with project.open("rb") as stream:
            raw = stream.read(294913)
        require(0 < len(raw) <= 294912 and hashlib.sha256(raw).hexdigest() == project_sha256,
                "project input digest changed")
        return parse_bytes(raw, source, revision)
    selected = admitted()
    check_source(source, revision)
    check_source(buildroot, BUILDROOT_REVISION)
    require(source != buildroot and source not in buildroot.parents
            and buildroot not in source.parents, "separate Buildroot checkout required")
    require(all(shutil.which(x) for x in ("bash", "west", "make", "aarch64-linux-gnu-gcc",
                                          "qemu-system-aarch64")), "native build tools unavailable")
    deadline = time.monotonic() + timeout
    commands = [
        ["bash", str(source / "simulation/renode/build-p01-network.sh")],
        ["bash", str(source / "simulation/renode/build-p01-hpc.sh"), str(buildroot)],
    ]
    for argv in commands:
        check_source(source, revision)
        require(admitted() == selected, "project changed during build")
        remaining = deadline - time.monotonic()
        require(remaining > 0, "build deadline exceeded")
        process = subprocess.Popen(argv, cwd=source, stdin=subprocess.DEVNULL,
                                   stdout=sys.stderr, stderr=sys.stderr, start_new_session=True)
        try:
            require(process.wait(timeout=remaining) == 0, "native build command failed")
        finally:
            stop_process(process)
    require(admitted() == selected, "project changed during build")
    check_source(buildroot, BUILDROOT_REVISION)
    report = inspect_build(selected, source, revision)
    return dict(report, project_input_sha256=project_sha256,
                build_execution="PASS_SCOPED", build_origin="NOT VERIFIED",
                buildroot_revision=BUILDROOT_REVISION)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--project-sha256", required=True)
    parser.add_argument("--buildroot", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=10800)
    args = parser.parse_args(argv)
    try:
        result = execute(args.source, args.commit, args.project, args.project_sha256,
                         args.buildroot, args.timeout)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError, KeyboardInterrupt) as error:
        print("Native project build refused or failed: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
