"""Install a revision-bound Engineering Studio launcher from a local checkout."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import time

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


MANIFEST = "installation.json"
LAUNCHER_FILES = ("launch.py", "launch.sh", "launch.cmd")
OWNED = (MANIFEST,) + LAUNCHER_FILES
SCHEMA = "zarc.studio-launcher/1"


def recorded_installation(destination):
    """The launcher manifest inside a destination, or None when there is no readable one.

    A manifest that is present but not parseable is raised on rather than reported as
    "not an installation": falling through there would let a corrupt record justify
    overwriting whatever directory holds it.
    """
    path = Path(destination) / MANIFEST
    if not path.is_file():
        return None
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(
            f"{path} exists but is not readable JSON ({error}). Inspect it, then re-run with "
            "--force to rewrite the launcher files this installer owns, or remove the "
            "directory by hand.") from error
    if not isinstance(record, dict) or record.get("schema") != SCHEMA:
        return None
    return record


def replacement_reason(destination, upgrade, force):
    """Return the recorded installation being replaced, or raise with the next action."""
    destination = Path(destination)
    if not destination.exists():
        return None
    recorded = recorded_installation(destination)
    if force:
        return recorded
    if recorded is not None and upgrade:
        return recorded
    if recorded is None:
        listing = ", ".join(sorted(path.name for path in destination.iterdir())) or "nothing"
        raise FileExistsError(
            f"{destination} already exists and is not a Studio launcher install "
            f"(it contains: {listing}). Choose another destination, or re-run with --force to "
            "replace the launcher files this installer owns.")
    raise FileExistsError(
        f"{destination} already holds a Studio launcher for commit "
        f"{recorded.get('source_commit', 'unknown')}. Re-run with --upgrade to replace that "
        "launcher in place, or choose another destination.")


def install(root, destination, upgrade=False, force=False):
    """Write one revision-bound launcher; an existing destination needs --upgrade or --force."""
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
    replacing = replacement_reason(destination, upgrade, force)
    # Content this installer does not own is never removed, only reported.
    preserved = (sorted(path.name for path in destination.iterdir() if path.name not in OWNED)
                 if destination.exists() else [])
    if not destination.exists():
        destination.mkdir(mode=0o700, parents=True, exist_ok=False)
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
    # The manifest is written last so it always describes a complete launcher.
    record = {"schema": SCHEMA, "manifest_version": 2, "checkout": str(root),
              "source_commit": commit, "python": sys.executable,
              "mode": "SOURCE_CHECKOUT_LAUNCHER",
              "installed_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "replaced_install": bool(replacing),
              "previous_source_commit": (replacing or {}).get("source_commit"),
              "preserved_entries": preserved,
              "files": {name: sha256((destination / name).read_bytes()).hexdigest()
                        for name in LAUNCHER_FILES},
              "acceptance": "NOT RUN"}
    (destination / MANIFEST).write_text(
        json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return record


def uninstall(destination, force=False):
    """Remove the launcher files this installer owns; anything else is reported, not deleted."""
    destination = Path(destination).resolve()
    if not destination.exists():
        raise FileNotFoundError(f"{destination} does not exist; nothing to uninstall")
    if destination.is_symlink() or not destination.is_dir():
        raise ValueError(f"{destination} is not a directory; refusing to remove it")
    recorded = recorded_installation(destination)
    present = sorted(path.name for path in destination.iterdir())
    if recorded is None and not force:
        raise ValueError(
            f"{destination} has no readable {MANIFEST} recording schema {SCHEMA} "
            f"(it contains: {', '.join(present) or 'nothing'}). Refusing to remove an "
            "unmanaged directory. Inspect it, then re-run with --force to remove only the "
            "launcher file names this installer owns.")
    owned = [name for name in present if name in OWNED]
    foreign = [name for name in present if name not in OWNED]
    if foreign and not force:
        raise ValueError(
            f"{destination} holds entries this installer does not own: {', '.join(foreign)}. "
            "Move them elsewhere, then re-run; --force removes the launcher files and leaves "
            "those entries in place.")
    for name in owned:
        (destination / name).unlink()
    remaining = sorted(path.name for path in destination.iterdir())
    directory_removed = not remaining
    if directory_removed:
        destination.rmdir()
    return {"schema": SCHEMA, "destination": str(destination), "removed": owned,
            "preserved_entries": remaining, "directory_removed": directory_removed,
            "source_commit": (recorded or {}).get("source_commit"), "acceptance": "NOT RUN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--upgrade", action="store_true",
                        help="replace the launcher files of an existing recorded installation")
    parser.add_argument("--uninstall", action="store_true",
                        help="remove the launcher files this installer owns")
    parser.add_argument("--force", action="store_true",
                        help="act on a destination with no readable launcher manifest; "
                             "entries this installer does not own are preserved, never deleted")
    args = parser.parse_args()
    verb = "Uninstall" if args.uninstall else "Installation"
    try:
        if args.uninstall:
            record = uninstall(args.destination, force=args.force)
        else:
            record = install(ROOT, args.destination, upgrade=args.upgrade, force=args.force)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        # The path and the next action are stated in words rather than surfacing a raw
        # platform error such as "[WinError 183] Cannot create a file when that file exists".
        parser.exit(2, f"{verb} refused: {error}\n")
    print(json.dumps(record, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
