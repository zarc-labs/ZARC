"""Exact-revision tracked-tree inventory and structural review, not acceptance."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import ast
from collections import Counter
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import shutil
import subprocess
import sys
from urllib.parse import unquote, urlsplit

MAX_FILES = 20000
MAX_TEXT = 2 * 1024 * 1024
LINK = re.compile(r"!?\[[^\]\n]*\]\((<[^>\n]+>|[^)\s]+)(?:\s+[^)\n]+)?\)")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


def command(root, args, timeout=60):
    return subprocess.run(args, cwd=root, stdin=subprocess.DEVNULL,
                          capture_output=True, check=True, timeout=timeout).stdout


def clean(root, revision):
    if not re.fullmatch(r"[a-f0-9]{40}", revision) or command(
            root, ["git", "rev-parse", "HEAD"]).decode().strip() != revision:
        raise ValueError("Exact source revision required")
    if command(root, ["git", "status", "--porcelain", "--untracked-files=no"]).strip():
        raise ValueError("Tracked source is dirty")


def relative_links(path, text, tracked):
    fence = None
    for line, content in enumerate(text.splitlines(), 1):
        marker = FENCE.match(content)
        if fence is not None:
            if (marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence)
                    and not marker[2].strip()):
                fence = None
            continue
        if marker and (marker[1][0] == "~" or "`" not in marker[2]):
            fence = marker[1]
            continue
        for match in LINK.finditer(content):
            target = match.group(1).strip("<>")
            if target.startswith(("#", "/", "$")):
                continue
            try:
                url = urlsplit(target)
            except ValueError:
                continue
            if url.scheme or url.netloc or not url.path:
                continue
            candidate = posixpath.normpath(posixpath.join(posixpath.dirname(path), unquote(url.path)))
            if candidate not in tracked and not any(p.startswith(candidate.rstrip("/") + "/") for p in tracked):
                yield {"kind": "LOCAL_LINK_REVIEW", "line": line, "target": target[:300]}


def inventory(root, revision):
    root = Path(root).resolve(strict=True)
    clean(root, revision)
    tree = command(root, ["git", "ls-tree", "-r", "-z", "-l", revision])
    entries = []
    for row in tree.split(b"\0"):
        if not row:
            continue
        metadata, raw_path = row.split(b"\t", 1)
        mode, kind, oid, size = metadata.decode("ascii").split()
        entries.append({"path": raw_path.decode("utf-8"), "mode": mode, "kind": kind,
                        "gitObject": oid, "bytes": None if size == "-" else int(size)})
    tracked = {e["path"] for e in entries}
    if not 1 <= len(entries) <= MAX_FILES or len(tracked) != len(entries):
        raise ValueError("Invalid tracked file inventory")
    findings, counts = [], Counter()
    node = shutil.which("node")
    for entry in entries:
        path = entry["path"]
        extension = PurePosixPath(path).suffix.lower()
        counts[extension or "(none)"] += 1
        entry["check"] = "INVENTORY_ONLY"
        if entry["kind"] != "blob" or entry["mode"] not in ("100644", "100755"):
            entry["check"] = "SPECIAL_ENTRY_REVIEW"
            continue
        if extension not in (".py", ".json", ".mjs", ".js", ".cjs", ".md"):
            continue
        if entry["bytes"] > MAX_TEXT:
            entry["check"] = "SIZE_LIMIT_REVIEW"
            continue
        location = root / path
        if location.resolve() != location or not location.is_file():
            raise ValueError("Tracked regular source location differs: " + path)
        raw = command(root, ["git", "cat-file", "blob", entry["gitObject"]])
        if len(raw) != entry["bytes"]:
            raise ValueError("Git object size differs: " + path)
        try:
            if extension == ".py":
                ast.parse(raw, filename=path)
            elif extension == ".json":
                json.loads(raw)
            elif extension in (".mjs", ".js", ".cjs"):
                if not node:
                    entry["check"] = "NODE_NOT_AVAILABLE"
                    continue
                command(root, [node, "--check", str(location)], timeout=15)
            else:
                findings.extend(dict(item, path=path) for item in relative_links(path, raw.decode("utf-8"), tracked))
                entry["check"] = "LOCAL_LINK_SCAN"
                continue
            entry["check"] = "SYNTAX_PARSED"
        except (SyntaxError, ValueError, UnicodeError, subprocess.SubprocessError) as error:
            entry["check"] = "REVIEW_FINDING"
            findings.append({"kind": "SYNTAX_OR_PARSE_REVIEW", "path": path, "message": str(error)[:500]})
    clean(root, revision)
    return {"schema": "zarc.repository-structural-inventory/1", "source_commit": revision,
            "tracked_entries": len(entries), "extensions": dict(sorted(counts.items())),
            "checks": dict(sorted(Counter(e["check"] for e in entries).items())),
            "entries": entries, "findings": findings,
            "scope": "TRACKED_TREE_OBJECT_INVENTORY_SELECTED_SYNTAX_AND_LOCAL_LINK_REVIEW",
            "semantic_review": "NOT RUN", "dependency_security_audit": "NOT RUN",
            "native_build": "NOT RUN", "acceptance": "NOT RUN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = inventory(args.root, args.commit)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write("\n")
        print(json.dumps({key: report[key] for key in ("source_commit", "tracked_entries", "checks", "scope", "acceptance")}))
        return 0
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print("Repository structural inventory failed: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
