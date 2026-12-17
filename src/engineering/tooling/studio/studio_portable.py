"""Pack and restore an exact, single-commit offline Studio source checkout."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from engineering.local_exchange.serialization import sha256_bytes, sha256_file
import zipfile

ROOT = Path(__file__).resolve().parents[4]
SCHEMA = "zarc.studio-portable/1"
SHA = re.compile(r"[0-9a-f]{40}")
HASH = re.compile(r"[0-9a-f]{64}")
MAX_PACK = 512 * 1024 * 1024
REQUIRED = (
    "src/engineering/tooling/studio/install_studio.py",
    "src/engineering/tooling/studio/__init__.py",
    "src/engineering/tooling/__init__.py",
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


def require(ok, message):
    if not ok:
        raise ValueError(message)


def git(root, *args, **kwargs):
    env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    return subprocess.run(["git", "-c", "core.hooksPath=" + os.devnull, "-C", str(root), *args],
                          env=env, check=True, **kwargs)


def output(root, *args):
    return git(root, *args, stdout=subprocess.PIPE).stdout


def digest(path):
    """Archive identity through the single canonical file-digest helper (MD-D2A-18)."""
    return sha256_file(path)


def check_tree(root, commit):
    entries = output(root, "ls-tree", "-r", "-z", commit).split(b"\0")
    paths = set()
    for entry in filter(None, entries):
        fields, path = entry.split(b"\t", 1)
        mode, kind, _ = fields.split()
        require(mode in (b"100644", b"100755") and kind == b"blob",
                "Portable snapshot does not admit symlinks or submodules")
        paths.add(path.decode("utf-8"))
    require(set(REQUIRED) <= paths, "Studio source inventory is incomplete")


def build(root, archive):
    root, archive = Path(root).resolve(), Path(archive).resolve()
    require(root not in archive.parents and root != archive, "Package outside checkout")
    require(not archive.exists(), "Package already exists")
    commit = output(root, "rev-parse", "HEAD").decode().strip()
    require(SHA.fullmatch(commit), "Unsupported source revision")
    require(not output(root, "status", "--porcelain", "--untracked-files=no"), "Tracked checkout is dirty")
    check_tree(root, commit)
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        repo = tmp / "bare"
        repo.mkdir()
        git(repo, "init", "--bare", "-q")
        git(repo, "-c", "protocol.file.allow=always", "fetch", "-q", "--depth=1", "--no-tags", str(root), commit)
        require(output(repo, "rev-parse", "FETCH_HEAD").decode().strip() == commit
                and output(repo, "rev-list", "--count", commit).strip() == b"1", "Snapshot is not a single revision")
        shallow = (repo / "shallow").exists()
        pack = tmp / "snapshot.pack"
        with pack.open("wb") as stream:
            git(repo, "pack-objects", "--stdout", "--revs", input=(commit + "\n").encode(), stdout=stream)
        require(0 < pack.stat().st_size <= MAX_PACK, "Snapshot exceeds package limit")
        manifest = {"schema": SCHEMA, "source_commit": commit, "shallow": shallow,
                    "pack_bytes": pack.stat().st_size, "pack_sha256": digest(pack), "acceptance": "NOT RUN"}
        with archive.open("xb") as stream:
            with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_STORED) as z:
                z.writestr("manifest.json", json.dumps(manifest, sort_keys=True, separators=(",", ":")))
                z.write(pack, "snapshot.pack")
    return {**manifest, "archive_sha256": digest(archive)}


def restore(archive, expected_sha256, destination):
    archive, destination = Path(archive).resolve(), Path(destination).resolve()
    require(type(expected_sha256) is str and HASH.fullmatch(expected_sha256), "Trusted archive pin required")
    require(archive.is_file() and archive.stat().st_size <= MAX_PACK + 65536, "Invalid package size")
    require(not destination.exists(), "Destination already exists")
    with archive.open("rb") as stream:
        h = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
        require(h.hexdigest() == expected_sha256, "Archive digest mismatch")
        stream.seek(0)
        with zipfile.ZipFile(stream) as z:
            require(sorted(z.namelist()) == ["manifest.json", "snapshot.pack"], "Unexpected package inventory")
            require(z.getinfo("manifest.json").file_size <= 4096, "Manifest too large")
            m = json.loads(z.read("manifest.json"))
            require(type(m) is dict and set(m) == {"schema", "source_commit", "shallow", "pack_bytes", "pack_sha256", "acceptance"}
                    and m["schema"] == SCHEMA and m["acceptance"] == "NOT RUN"
                    and type(m["source_commit"]) is str and SHA.fullmatch(m["source_commit"])
                    and type(m["shallow"]) is bool and type(m["pack_bytes"]) is int
                    and 0 < m["pack_bytes"] <= MAX_PACK and type(m["pack_sha256"]) is str
                    and HASH.fullmatch(m["pack_sha256"]), "Invalid package manifest")
            require(z.getinfo("snapshot.pack").file_size == m["pack_bytes"], "Pack size mismatch")
            with tempfile.TemporaryDirectory() as temp:
                pack = Path(temp) / "snapshot.pack"
                with z.open("snapshot.pack") as source, pack.open("wb") as target:
                    shutil.copyfileobj(source, target, 1024 * 1024)
                require(digest(pack) == m["pack_sha256"], "Pack digest mismatch")
                destination.mkdir(parents=True, exist_ok=False)
                try:
                    git(destination, "init", "-q")
                    commit = m["source_commit"]
                    if m["shallow"]:
                        (destination / ".git/shallow").write_text(commit + "\n", encoding="ascii")
                    with pack.open("rb") as source:
                        git(destination, "index-pack", "--stdin", stdin=source, stdout=subprocess.PIPE)
                    check_tree(destination, commit)
                    git(destination, "checkout", "-q", "--detach", commit)
                    git(destination, "fsck", "--full", "--no-reflogs", stdout=subprocess.PIPE)
                    require(output(destination, "rev-parse", "HEAD").decode().strip() == commit
                            and output(destination, "rev-list", "--count", "HEAD").strip() == b"1"
                            and not output(destination, "status", "--porcelain", "--untracked-files=all")
                            and not output(destination, "remote"), "Restored checkout identity mismatch")
                except BaseException:
                    shutil.rmtree(destination)
                    raise
    return {"source_commit": m["source_commit"], "archive_sha256": expected_sha256,
            "source_authentication": "NOT VERIFIED", "native_execution": "NOT RUN", "acceptance": "NOT RUN"}


def install_package(archive, expected_sha256, destination):
    """Restore a pinned offline package and install its launcher into a new directory."""
    from .install_studio import install
    destination = Path(destination).resolve()
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    try:
        restored = restore(archive, expected_sha256, destination / "checkout")
        launcher = install(destination / "checkout", destination / "launcher")
        require(launcher["source_commit"] == restored["source_commit"], "Launcher revision mismatch")
        return {"source_commit": restored["source_commit"],
                "launcher": str(destination / "launcher" / "launch.py"),
                "native_dependency_provisioning": "NOT RUN", "acceptance": "NOT RUN"}
    except BaseException:
        shutil.rmtree(destination)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    make = sub.add_parser("build")
    make.add_argument("archive", type=Path)
    load = sub.add_parser("restore")
    load.add_argument("archive", type=Path)
    load.add_argument("--expected-sha256", required=True)
    load.add_argument("--destination", type=Path, required=True)
    setup = sub.add_parser("install")
    setup.add_argument("archive", type=Path)
    setup.add_argument("--expected-sha256", required=True)
    setup.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.action == "build":
            result = build(ROOT, args.archive)
        elif args.action == "restore":
            result = restore(args.archive, args.expected_sha256, args.destination)
        else:
            result = install_package(args.archive, args.expected_sha256, args.destination)
    except (OSError, ValueError, UnicodeError, zipfile.BadZipFile, subprocess.SubprocessError) as error:
        parser.exit(2, f"Portable Studio refused: {error}\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
