"""Install a revision-bound Engineering Studio launcher from a local checkout."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
REQUIRED = (
    "src/engineering/local_exchange/studio_desktop.py",
    "src/engineering/local_exchange/studio_project.py",
    "src/engineering/local_exchange/studio_sessions.py",
    "src/engineering/local_exchange/studio_capture_view.py",
    "src/engineering/local_exchange/studio_review.py",
    "src/engineering/local_exchange/studio_recording.py",
    "src/engineering/local_exchange/studio_native_recording.py",
    "src/engineering/local_exchange/studio_mdf_peer.py",
    "src/engineering/simulation/provider_session.py",
    "src/engineering/simulation/virtual_lab.py",
    "src/engineering/simulation/multi_telemetry.py",
    "src/engineering/simulation/diagnostic_dashboard.py",
    "src/engineering/simulation/twin_viewer.py",
    "src/engineering/simulation/twin_assets.py",
    "src/engineering/simulation/qemu_provider.py",
    "simulation/vehicle/topology-reference.json",
    "simulation/vehicle/coverage-matrix.json",
    "simulation/renode/lab.py",
)


def head(root):
    value = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    if len(value) != 40 or any(c not in "0123456789abcdef" for c in value):
        raise ValueError("Invalid revision identity")
    return value


def install(root, destination):
    root, destination = Path(root).resolve(), Path(destination).resolve()
    if destination == root or root in destination.parents:
        raise ValueError("Install outside the source checkout")
    if any(not (root / path).is_file() for path in REQUIRED):
        raise ValueError("Incomplete Engineering Studio source checkout")
    commit = head(root)
    tracked = set(subprocess.check_output(["git", "ls-tree", "-r", "--name-only", "-z", commit],
                                          cwd=root, text=True).split("\0"))
    if not set(REQUIRED) <= tracked:
        raise ValueError("Incomplete committed Engineering Studio source inventory")
    if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"],
                               cwd=root, text=True).strip():
        raise ValueError("Commit or remove tracked edits before installation")
    if not sys.executable:
        raise ValueError("Python interpreter path unavailable")
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    record = {"schema": "zarc.studio-launcher/1", "checkout": str(root), "source_commit": commit,
              "python": sys.executable, "mode": "SOURCE_CHECKOUT_LAUNCHER", "acceptance": "NOT RUN"}
    (destination / "installation.json").write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    launcher = '''# SPDX-License-Identifier: MIT
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(%r)
COMMIT = %r
PYTHON = %r


def main():
    try:
        actual = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        dirty = subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"],
                                        cwd=ROOT, text=True).strip()
        if actual != COMMIT or dirty:
            raise ValueError("Checkout changed; install a new revision-bound launcher")
        env = dict(os.environ, PYTHONPATH=os.pathsep.join((str(ROOT / "src"), str(ROOT))))
        if sys.argv[1:] == ["--check"]:
            # This tests the selected interpreter's import, not display availability.
            code = ("import json, sys, importlib.util; "
                    "tk = importlib.util.find_spec('tkinter'); "
                    "print(json.dumps(dict(python=sys.version.split()[0], "
                    "tkinter_module=bool(tk), python_supported=sys.version_info >= (3, 10), "
                    "gui='NOT RUN', native_execution='NOT RUN', "
                    "toolchain_compatibility='NOT VERIFIED', acceptance='NOT RUN'))); "
                    "import tkinter; sys.exit(0 if sys.version_info >= (3, 10) else 2)")
            checked = subprocess.run([PYTHON, "-c", code], cwd=ROOT, env=env, timeout=15)
            return 0 if checked.returncode == 0 else 2
        if sys.argv[1:]:
            raise ValueError("Use launch.py or launch.py --check")
        return subprocess.call([PYTHON, "-m", "engineering.local_exchange.studio_desktop"],
                               cwd=ROOT, env=env)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Studio launch refused: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
''' % (str(root), commit, sys.executable)
    (destination / "launch.py").write_text(launcher, encoding="utf-8")
    # These entry points locate launch.py independently of the caller's working
    # directory; launch.py still uses the exact recorded Python interpreter.
    shell = destination / "launch.sh"
    shell.write_text('#!/bin/sh\nexec python3 "$(dirname "$0")/launch.py" "$@"\n',
                     encoding="utf-8", newline="\n")
    shell.chmod(0o700)
    (destination / "launch.cmd").write_bytes(
        b'@echo off\r\npython "%~dp0launch.py" %*\r\nexit /b %errorlevel%\r\n')
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        record = install(ROOT, args.destination)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(2, f"Installation refused: {error}\n")
    print(json.dumps(record, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
