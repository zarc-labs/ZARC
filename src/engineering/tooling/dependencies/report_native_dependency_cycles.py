"""Conservative project-local native include graph; not a compiler/linker graph."""
# SPDX-License-Identifier: MIT
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
from engineering.tooling.dependencies.report_python_dependency_cycles import components

SUFFIXES = {".c", ".cpp", ".cc", ".cxx", ".h", ".hpp", ".hh", ".hxx"}
INCLUDE = re.compile(r'^\s*#\s*include\s*[<"]([^>"]+)[>"]', re.MULTILINE)

def graph(root, scopes):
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
    for name, path in relative.items():
        source = path.read_text(encoding="utf-8")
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
    return {"scope": "literal local include candidates; preprocessor and linker resolution not evaluated",
            "edges": {name: sorted(values) for name, values in edges.items()},
            "cycles": components(edges), "unresolved": unresolved}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = graph(args.root.resolve(), ("src", "simulation"))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

if __name__ == "__main__":
    main()
