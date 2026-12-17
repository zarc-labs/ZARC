#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Resolve one candidate wheel closure, then verify it by hash-locked offline replay.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
export PYTHONPATH="$PWD/src:$PWD"
: "${VIRTUAL_ENV:?Activate a new CPython 3.12 virtual environment first}"
output=build/full-python-prerequisites
mkdir -p "$output"
mkdir "$output/wheelhouse"
# Keep every admitted hash intact in the dependency files; remove the hashes
# only from the resolution roots (a single --hash anywhere would make pip
# demand one for the unhashed torch/playwright roots too), then require the
# same admitted digests again in the candidate lock.
native=.github/dependencies/native-verification-requirements.txt
platform=.github/dependencies/platform-verification-requirements.txt
python - "$native" "$platform" "$output/roots.txt" <<'PYTHON'
import re
import sys
from pathlib import Path

native, platform, output = map(Path, sys.argv[1:])
pins = [line.strip() for line in native.read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")]
if not pins or any(not re.fullmatch(
    r"[a-z0-9][a-z0-9-]*==[A-Za-z0-9.!+_-]+ --hash=sha256:[0-9a-f]{64}", pin
) for pin in pins):
    raise ValueError("Unexpected native verification pin format")
roots = [pin.split()[0] for pin in pins]
for line in platform.read_text().splitlines():
    line = line.strip()
    if line and not line.startswith("#"):
        roots.append(line.split(" --hash=")[0])
roots.extend(["torch==2.10.0+cpu", "playwright==1.58.0"])
output.write_text("\n".join(roots) + "\n", encoding="utf-8")
PYTHON

python -m pip --isolated install --dry-run --ignore-installed --only-binary=:all: \
    --index-url https://pypi.org/simple \
    --extra-index-url https://download.pytorch.org/whl/cpu \
    --report "$output/resolution.json" -r "$output/roots.txt"
# Restrict every selected wheel's origin, including entries whose report
# already includes a hash. The CPU inference wheel must come from PyTorch;
# other wheel selections from these approved origins remain candidate inputs.
python - "$output/resolution.json" <<'PYTHON'
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

report = json.loads(Path(sys.argv[1]).read_text())
for item in report["install"]:
    name = re.sub(r"[-_.]+", "-", item["metadata"]["name"]).lower()
    url = urlsplit(item["download_info"]["url"])
    hosts = {"download.pytorch.org", "download-r2.pytorch.org"}
    if name != "torch":
        hosts.add("files.pythonhosted.org")
    if (url.scheme != "https" or url.hostname not in hosts
            or url.username or url.password or url.port not in (None, 443)
            or url.fragment):
        raise ValueError(f"Unadmitted wheel origin for {name}")
PYTHON

python -m engineering.tooling.dependencies.lock_python_report \
    "$output/resolution.json" --out "$output/candidate.lock" \
    --materialize-missing "$output/wheelhouse"
python - "$native" "$platform" "$output/candidate.lock" <<'PYTHON'
import re
import sys
from pathlib import Path

def admitted_lines(path):
    rows = {}
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "==" not in line:
            continue
        rows[line.split()[0]] = set(re.findall(r"--hash=sha256:([0-9a-f]{64})", line))
    return rows

lock = {}
for line in Path(sys.argv[3]).read_text().splitlines():
    line = line.strip()
    if not line or line.startswith("#"):
        continue
    lock[line.split()[0]] = set(re.findall(r"--hash=sha256:([0-9a-f]{64})", line))
missing = [spec for spec, hashes in {**admitted_lines(sys.argv[1]),
                                     **admitted_lines(sys.argv[2])}.items()
           if spec not in lock or not lock[spec] or not lock[spec] <= hashes]
if missing:
    raise ValueError("Candidate lock deviates from admitted wheel pins: "
                     + ", ".join(sorted(missing)))
PYTHON

python -m pip --isolated download --require-hashes --no-deps --only-binary=:all: \
    --index-url https://pypi.org/simple \
    --extra-index-url https://download.pytorch.org/whl/cpu \
    --find-links "$output/wheelhouse" --dest "$output/wheelhouse" \
    -r "$output/candidate.lock"
# Execute the actual full campaign in this isolated, hash-locked environment.
python -m pip --isolated install --no-index --find-links "$output/wheelhouse" \
    --require-hashes --only-binary=:all: --report "$output/replay-install.json" \
    -r "$output/candidate.lock"
python -m pip check | tee "$output/replay-package-check.txt"
python -m pip freeze > "$output/replay-packages.txt"
