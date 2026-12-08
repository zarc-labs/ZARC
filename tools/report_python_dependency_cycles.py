"""Report conservative static Python module import cycles under src.

Includes imports in conditional/function scopes; dynamic imports, native
headers and link dependencies are outside scope. Findings are candidates,
not a proof of forbidden architecture cycles.
"""
# SPDX-License-Identifier: MIT
import argparse
import ast
import json
from pathlib import Path

def graph(root):
    modules = {}
    for path in sorted(root.rglob("*.py")):
        parts = path.relative_to(root).with_suffix("").parts
        name = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
        if name:
            modules[name] = path
    edges = {name: set() for name in modules}
    for name, path in modules.items():
        package = name if path.name == "__init__.py" else name.rpartition(".")[0]
        for node in ast.walk(ast.parse(path.read_bytes(), filename=str(path))):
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

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("src"))
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    edges = graph(a.root)
    if not edges:
        raise ValueError("no Python modules discovered")
    result = {"scope": "static Python imports; candidate cycles only",
              "edges": {k: sorted(v) for k, v in edges.items()},
              "cycles": components(edges)}
    a.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

if __name__ == "__main__":
    main()
