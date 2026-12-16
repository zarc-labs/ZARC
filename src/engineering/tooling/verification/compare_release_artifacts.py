"""Compare retained build artifacts; matching bytes are not release approval."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat


MAX_FILES = 10000
MAX_BYTES = 2 * 1024**3


def inventory(root):
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("artifact root must be a real directory")
    entries = {}
    total = 0
    for path in sorted(root.rglob("*")):
        mode = path.lstat().st_mode
        if stat.S_ISDIR(mode):
            continue
        if not stat.S_ISREG(mode):
            raise ValueError("nonregular artifact: " + path.relative_to(root).as_posix())
        if len(entries) >= MAX_FILES:
            raise ValueError("artifact count exceeds limit")
        before = path.stat()
        if before.st_size > MAX_BYTES - total:
            raise ValueError("artifact bytes exceed limit")
        h = hashlib.sha256()
        size = 0
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                size += len(block)
                if size > MAX_BYTES - total:
                    raise ValueError("artifact bytes exceed limit")
                h.update(block)
        after = path.stat()
        if (before.st_size != size or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ino != after.st_ino or after.st_size != size
                or before.st_mode != after.st_mode):
            raise ValueError("artifact changed during comparison")
        total += size
        entries[path.relative_to(root).as_posix()] = {
            "size": size, "sha256": h.hexdigest(),
            "executable": bool(before.st_mode & 0o111) if os.name != "nt" else None,
            "execute_mode": format(before.st_mode & 0o111, "03o") if os.name != "nt" else None}
    return entries


def compare(left, right, expected_paths, source_commit, configuration_sha256):
    if not isinstance(source_commit, str) or not re.fullmatch(r"[0-9a-f]{40}", source_commit):
        raise ValueError("exact source commit required")
    if not isinstance(configuration_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", configuration_sha256):
        raise ValueError("configuration digest required")
    if not isinstance(expected_paths, list) or not 1 <= len(expected_paths) <= MAX_FILES:
        raise ValueError("nonempty bounded artifact inventory required")
    for name in expected_paths:
        if (not isinstance(name, str) or not name or "\\" in name or ":" in name
                or any(ord(c) < 32 for c in name) or name.startswith("/")
                or any(part in ("", ".", "..") for part in name.split("/"))
                or PurePosixPath(name).as_posix() != name):
            raise ValueError("invalid inventory path")
    expected = set(expected_paths)
    if len(expected) != len(expected_paths) or len({p.casefold() for p in expected}) != len(expected):
        raise ValueError("duplicate or case-colliding inventory path")
    a, b = Path(left).resolve(), Path(right).resolve()
    if a == b or a in b.parents or b in a.parents:
        raise ValueError("distinct nonnested artifact directories required")
    first, second = inventory(left), inventory(right)
    rows = []
    for name in sorted(expected | first.keys() | second.keys()):
        x, y = first.get(name), second.get(name)
        state = ("UNEXPECTED" if name not in expected else "MISSING" if x is None or y is None
                 else "MATCH" if x == y else "DIFFERENT")
        rows.append({"path": name, "left": x, "right": y, "state": state})
    return {"schema": "zarc.release-artifact-comparison/1", "source_commit": source_commit,
            "configuration_sha256": configuration_sha256, "artifacts": rows,
            "verdict": "MATCH" if all(row["state"] == "MATCH" for row in rows) else "HOLD",
            "acceptance": "NOT RUN", "identity_scope": "CALLER DECLARED; build provenance not verified",
            "executable_mode_scope": "POSIX_EXECUTABLE_BITS" if os.name != "nt" else "NOT ASSESSED"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("left", type=Path)
    parser.add_argument("right", type=Path)
    parser.add_argument("inventory", type=Path, help="JSON array of expected relative paths")
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--configuration-sha256", required=True)
    args = parser.parse_args()
    try:
        if args.inventory.stat().st_size > 1024 * 1024:
            raise ValueError("inventory JSON exceeds limit")
        report = compare(args.left, args.right, json.loads(args.inventory.read_text(encoding="utf-8")),
                         args.source_commit, args.configuration_sha256)
    except (OSError, ValueError) as error:
        parser.exit(2, f"comparison refused: {error}\n")
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0 if report["verdict"] == "MATCH" else 1


if __name__ == "__main__":
    raise SystemExit(main())
