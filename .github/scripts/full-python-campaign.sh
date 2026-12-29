#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Run the full Python discovery suite without suppressing provider failures.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
export PYTHONPATH="$PWD/src:$PWD"
mkdir -p build
output=build/full-python-campaign
mkdir "$output"
git rev-parse HEAD > "$output/source-commit.txt"
git status --porcelain --untracked-files=normal > "$output/worktree-status.txt"
if [[ -s "$output/worktree-status.txt" ]]; then
    echo "Full campaign requires a clean source checkout" >&2
    exit 1
fi
uname -a > "$output/runner.txt"
python --version > "$output/python-version.txt" 2>&1
python -m pip freeze > "$output/packages.txt"
python -m pip check > "$output/package-check.txt" 2>&1
export ZARC_REQUIRE_PROTOBUF=1

{
    # Toolchain preflight, in this script's own form: a tool a suite needs is either
    # on PATH or the campaign stops here. unittest exits 0 when every toolchain-bound
    # suite skips, so before these lines a runner without ssh-keygen or a C compiler
    # still reported a green full discovery campaign while the approval-anchor suite
    # (tests/test_requirements_approval_anchor.py) and the B-08 catalog contract
    # campaign (tests/test_b08_diagnostic_catalog_contract.py) never ran. The probe
    # list matches the tests' own: ssh-keygen on PATH, and one of cc/gcc/clang.
    command -v ssh-keygen >/dev/null 2>&1 \
        || { echo "ssh-keygen is not on PATH; the approval-anchor suite cannot run" >&2; exit 1; }
    compiler=""
    for candidate in cc gcc clang; do
        if command -v "$candidate" >/dev/null 2>&1; then
            compiler="$candidate"
            break
        fi
    done
    [[ -n "$compiler" ]] \
        || { echo "no C compiler on PATH (probed cc gcc clang); the C catalog contract campaign cannot run" >&2; exit 1; }
    printf 'preflight ssh-keygen: %s\n' "$(command -v ssh-keygen)"
    printf 'preflight compiler: %s %s\n' "$compiler" "$(command -v "$compiler")"
    python -m engineering.tooling.dependencies.check_campaign_pins \
        .github/dependencies/native-verification-requirements.txt \
        .github/dependencies/platform-verification-requirements.txt || exit 1
    chromium --version || exit 1
python - <<'PYTHON'
import platform
import shutil
import socket
import sys
import tempfile
from pathlib import Path

if (sys.implementation.name != "cpython" or sys.version_info[:2] != (3, 12)
        or sys.platform != "linux" or platform.machine() != "x86_64"):
    raise RuntimeError("The full campaign requires CPython 3.12 on Linux x86-64")

import torch
from playwright.sync_api import sync_playwright

if str(torch.__version__) != "2.13.0+cpu":
    raise RuntimeError("The full campaign requires the declared PyTorch CPU runtime")

with tempfile.TemporaryDirectory() as root:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.settimeout(5)
        listener.bind(str(Path(root) / "stream"))
        listener.listen(1)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(5)
            client.connect(str(Path(root) / "stream"))
            connection, _ = listener.accept()
            with connection:
                connection.settimeout(5)
                client.sendall(b"x")
                if connection.recv(1) != b"x":
                    raise RuntimeError("Unix stream round trip failed")
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as receiver:
        receiver.settimeout(5)
        receiver.bind(str(Path(root) / "datagram"))
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sender:
            sender.settimeout(5)
            sender.sendto(b"x", str(Path(root) / "datagram"))
            if receiver.recv(1) != b"x":
                raise RuntimeError("Unix datagram round trip failed")
    first, second = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
    with first, second:
        first.settimeout(5)
        second.settimeout(5)
        first.send(b"x")
        if second.recv(1) != b"x":
            raise RuntimeError("Unix datagram socketpair round trip failed")
with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
    listener.settimeout(5)
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.settimeout(5)
        client.connect(listener.getsockname())
        connection, _ = listener.accept()
        with connection:
            connection.settimeout(5)
            client.sendall(b"x")
            if connection.recv(1) != b"x":
                raise RuntimeError("TCP loopback round trip failed")

executable = shutil.which("chromium")
if executable is None:
    raise RuntimeError("A working chromium executable is required")
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=executable, headless=True,
        args=["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader",
              "--enable-unsafe-swiftshader"])
    browser.close()
PYTHON
} 2>&1 | tee "$output/prerequisites.log"

status=0
python -m unittest discover -s tests -t . -v > "$output/tests.log" 2>&1 || status=$?
printf '%s\n' "$status" > "$output/test-exit-code.txt"
# Retain how much of the campaign skipped. A zero exit code says nothing about it on
# its own and the summary assertion below proves only that tests ran, not that any
# given leg did, so the skip population is published with the run instead of being
# left to a reader scrolling the log.
skipped="$(grep -Eo 'skipped=[0-9]+' "$output/tests.log" | tail -1 | cut -d= -f2 || true)"
printf '%s\n' "${skipped:-not reported}" > "$output/test-skip-count.txt"
cat "$output/tests.log"
if [[ "$status" -eq 0 ]] && ! grep -Eq '^Ran [1-9][0-9]* tests? in ' "$output/tests.log"; then
    echo "No nonempty test execution summary found" >&2
    status=1
fi
printf '%s\n' "$status" > "$output/campaign-exit-code.txt"
exit "$status"
