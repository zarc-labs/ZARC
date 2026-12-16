"""Conservative project-local native include graph; not a compiler/linker graph."""
# SPDX-License-Identifier: Apache-2.0
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import subprocess

from engineering.tooling.dependencies.report_python_dependency_cycles import components

SUFFIXES = {".c", ".cpp", ".cc", ".cxx", ".h", ".hpp", ".hh", ".hxx"}
INCLUDE = re.compile(r'^\s*#\s*include\s*[<"]([^>"]+)[>"]', re.MULTILINE)
DEFAULT_SCOPES = ("src", "simulation")


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, stderr=subprocess.PIPE)


def scope_gaps(root, scopes):
    """Tracked native files outside the selected scopes.

    A dependency report that quietly excludes part of the tree reads as a complete
    result; naming the excluded population keeps it outside the claim.
    """
    try:
        tracked = [name.decode("utf-8") for name in git(root, "ls-files", "-z").split(b"\0") if name]
    except (OSError, subprocess.CalledProcessError):
        return {"state": "NOT EVALUATED", "reason": "no Git checkout at the analysis root"}
    prefixes = tuple(scope.rstrip("/") + "/" for scope in scopes)
    outside = sorted(name for name in tracked
                     if Path(name).suffix in SUFFIXES and not name.startswith(prefixes))
    return {"state": "RECORDED", "scopes": list(scopes), "outside_scopes": outside}


def graph(root, scopes):
    if not scopes or any(not scope or Path(scope).is_absolute() or ".." in Path(scope).parts or "\\" in scope for scope in scopes):
        raise ValueError("native scope must be relative to the analysis root")
    files = sorted({path for scope in scopes for path in (root / scope).rglob("*")
                    if path.is_file() and path.suffix in SUFFIXES})
    relative = {path.relative_to(root).as_posix(): path for path in files}
    suffixes = defaultdict(set)
    for name in relative:
        parts = name.split("/")
        for start in range(len(parts)):
            suffixes["/".join(parts[start:])].add(name)
    edges = {name: set() for name in relative}
    unresolved = []
    digest = hashlib.sha256()
    for name, path in relative.items():
        raw = path.read_bytes()
        source = raw.decode("utf-8")
        digest.update(name.encode("utf-8") + b"\0"
                      + hashlib.sha256(raw).hexdigest().encode("ascii") + b"\n")
        for match in INCLUDE.finditer(source):
            target = match.group(1)
            local = (path.parent / target).resolve()
            try:
                local_name = local.relative_to(root).as_posix()
            except ValueError:
                local_name = ""
            if local_name in relative:
                candidates = {local_name}
            else:
                candidates = suffixes[target]
            if len(candidates) == 1:
                edges[name].update(candidates)
            else:
                unresolved.append({"source": name, "include": target, "candidates": sorted(candidates)})
    if not edges:
        raise ValueError("no native sources found")
    try:
        commit = git(root, "rev-parse", "HEAD").decode("ascii").strip()
    except (OSError, subprocess.CalledProcessError):
        commit = "NOT RECORDED"
    return {"scope": "literal local include candidates; preprocessor and linker resolution not evaluated",
            "checkout_head": commit, "source_commit": "NOT VERIFIED",
            "artifact_basis": "WORKING_TREE_BYTES", "artifact_digest": digest.hexdigest(),
            "resolution_excluded": ["preprocessor conditionals", "compiler include paths",
                                    "linker and library dependencies", "generated headers"],
            "scope_gaps": scope_gaps(root, scopes),
            "edges": {name: sorted(values) for name, values in edges.items()},
            "cycles": components(edges), "unresolved": unresolved}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--scope", action="append", dest="scopes",
                        help="directory with native sources (repeatable; default: "
                             + ", ".join(DEFAULT_SCOPES) + ")")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = graph(args.root.resolve(), tuple(args.scopes or DEFAULT_SCOPES))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
