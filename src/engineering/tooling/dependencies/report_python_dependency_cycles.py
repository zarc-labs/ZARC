"""Report conservative static Python module import cycles under src.

Includes imports in conditional/function scopes and the implicit initialisation of
parent packages; dynamic imports, native headers and link dependencies are outside
scope. Findings are candidates, not a proof of forbidden architecture cycles.
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, stderr=subprocess.PIPE)


def module_paths(root):
    """Map each module name to one file; two files claiming one name are refused.

    A later file silently replacing an earlier one would drop its imports and its
    digest from the graph without any indication in the report.
    """
    modules = {}
    for path in sorted(root.rglob("*.py")):
        parts = path.relative_to(root).with_suffix("").parts
        name = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
        if not name:
            continue
        if name in modules:
            raise ValueError(f"duplicate resolved module name {name}: "
                             f"{modules[name]} and {path}")
        modules[name] = path
    return modules


def graph(root, modules=None, sources=None):
    modules = module_paths(root) if modules is None else modules
    sources = {name: path.read_bytes() for name, path in modules.items()} if sources is None else sources
    edges = {name: set() for name in modules}
    for name, path in modules.items():
        package = name if path.name == "__init__.py" else name.rpartition(".")[0]
        # Importing a submodule initialises each parent package first.
        parts = name.split(".")
        for depth in range(1, len(parts)):
            parent = ".".join(parts[:depth])
            if parent in modules:
                edges[name].add(parent)
        for node in ast.walk(ast.parse(sources[name], filename=str(path))):
            targets = []
            if isinstance(node, ast.Import):
                targets = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    parts = package.split(".") if package else []
                    if node.level > len(parts):
                        continue
                    base = ".".join(parts[:len(parts) - node.level + 1])
                    if node.module:
                        base += "." + node.module
                else:
                    base = node.module or ""
                targets = [base] + [base + "." + a.name for a in node.names if a.name != "*"]
            for target in targets:
                if target in modules and target != name:
                    edges[name].add(target)
    return edges


def components(edges):
    # Tarjan strongly connected components.
    index, low, stack, active, groups = {}, {}, [], set(), []
    def visit(v):
        index[v] = low[v] = len(index)
        stack.append(v)
        active.add(v)
        for w in sorted(edges[v]):
            if w not in index:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in active:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            group = []
            while True:
                w = stack.pop()
                active.remove(w)
                group.append(w)
                if w == v:
                    break
            if len(group) > 1:
                groups.append(sorted(group))
    for v in sorted(edges):
        if v not in index:
            visit(v)
    return sorted(groups)


def source_identity(root, modules, sources):
    """Record checkout context and the exact working bytes used by the graph."""
    try:
        commit = git(root, "rev-parse", "HEAD").decode("ascii").strip()
    except (OSError, subprocess.CalledProcessError):
        commit = "NOT RECORDED"
    digest = hashlib.sha256()
    artifacts = {}
    for name, path in sorted(modules.items()):
        file_digest = hashlib.sha256(sources[name]).hexdigest()
        artifacts[name] = {"path": path.relative_to(root).as_posix(), "sha256": file_digest}
        digest.update(name.encode("utf-8") + b"\0" + file_digest.encode("ascii") + b"\n")
    return commit, digest.hexdigest(), artifacts


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("src"))
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    modules = module_paths(a.root)
    sources = {name: path.read_bytes() for name, path in modules.items()}
    edges = graph(a.root, modules, sources)
    if not edges:
        raise ValueError("no Python modules discovered")
    commit, digest, artifacts = source_identity(a.root, modules, sources)
    result = {"scope": "static Python imports including parent-package initialisation; candidate cycles only",
              "checkout_head": commit, "source_commit": "NOT VERIFIED",
              "artifact_basis": "WORKING_TREE_BYTES", "artifact_digest": digest, "artifacts": artifacts,
              "edges": {k: sorted(v) for k, v in edges.items()},
              "cycles": components(edges)}
    a.out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
