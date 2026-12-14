#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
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
    chromium --version || exit 1
python - <<'PYTHON'
import shutil
import socket
import tempfile
from pathlib import Path

import torch
from playwright.sync_api import sync_playwright

if str(torch.__version__) != "2.10.0+cpu":
    raise RuntimeError("The full campaign requires the declared PyTorch CPU runtime")

with tempfile.TemporaryDirectory() as root:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(Path(root) / "stream"))
        listener.listen(1)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.connect(str(Path(root) / "stream"))
            connection, _ = listener.accept()
            connection.close()
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as receiver:
        receiver.bind(str(Path(root) / "datagram"))
    pair = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
    for endpoint in pair:
        endpoint.close()
with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
    listener.bind(("127.0.0.1", 0))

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
cat "$output/tests.log"
if [[ "$status" -eq 0 ]] && ! grep -Eq '^Ran [1-9][0-9]* tests? in ' "$output/tests.log"; then
    echo "No nonempty test execution summary found" >&2
    status=1
fi
printf '%s\n' "$status" > "$output/campaign-exit-code.txt"
exit "$status"
