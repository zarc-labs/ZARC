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
# The resolution roots must never declare hashes: the dry-run resolver below
# runs without --require-hashes, but pip switches hash-checking on automatically
# as soon as any requirement in the file carries one, which then fails every
# hash-free root (CI run 50061287453, job 154333932555: the hashed platform pin
# lines auto-triggered the mode and protobuf==6.33.6 had no hash). Keep the
# already admitted protobuf digests intact in the native lock, strip hash options
# from every resolution root, then require exactly those digests in the
# candidate lock, which is where hash enforcement actually happens.
native=.github/dependencies/native-verification-requirements.txt
platform=.github/dependencies/platform-verification-requirements.txt
python - "$native" "$platform" "$output/roots.txt" <<'PYTHON'
import re
import sys
from pathlib import Path

native, platform, output = map(Path, sys.argv[1:])
pins = [line.strip() for line in native.read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")]
# One pin line may enumerate several accepted digests, exactly as pip allows and
# as engineering.tooling.dependencies.check_campaign_pins already admits: an
# upstream release that publishes a wheel per platform carries one hash each.
# At least one sha256 digest per line stays mandatory; that is what this checks.
if not pins or any(not re.fullmatch(
    r"[a-z0-9][a-z0-9-]*==[A-Za-z0-9.!+_-]+(?: --hash=sha256:[0-9a-f]{64})+", pin
) for pin in pins):
    raise ValueError("Unexpected native verification pin format")

def resolution_root(line):
    """Reduce a declared pin line to its bare name==version requirement.

    Comments and blank lines yield None; every "--hash=" option and inline
    comment tail is stripped so no root can re-enable pip's automatic
    hash-checking mode.
    """
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    spec = line.split(" --hash=", 1)[0]
    return spec.split(" #", 1)[0].strip() or None

roots = [resolution_root(pin) for pin in pins]
roots.extend(resolution_root(line) for line in platform.read_text().splitlines())
roots.extend(["torch==2.13.0+cpu", "playwright==1.58.0"])
roots = [root for root in roots if root]
if any(token.startswith("--") for root in roots for token in root.split()):
    raise ValueError("Resolution roots must not declare install options")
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

def admitted(path):
    rows = {}
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "==" not in line:
            continue
        rows[line.split()[0]] = set(re.findall(r"--hash=sha256:([0-9a-f]{64})", line))
    return rows

# Root stripping (above) intentionally removed the declared hashes from the
# resolution input, so this is the only place every reviewed digest — native
# and platform closure alike — is re-enforced before the offline replay.
admitted_map = {}
for path in (sys.argv[1], sys.argv[2]):
    for spec, hashes in admitted(path).items():
        admitted_map[spec] = admitted_map.get(spec, set()) | hashes

lock = {}
for line in Path(sys.argv[3]).read_text().splitlines():
    line = line.strip()
    if not line or line.startswith("#"):
        continue
    lock[line.split()[0]] = set(re.findall(r"--hash=sha256:([0-9a-f]{64})", line))
missing = [spec for spec, hashes in admitted_map.items()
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
