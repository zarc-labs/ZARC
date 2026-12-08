"""Screen installed Python distributions for direct import evidence.

Run from the selected environment against source/test/tool roots. No direct
import does NOT mean unused: build, CLI, transitive, plugin, dynamic and
native uses need separate review. Never removes packages.
"""
# SPDX-License-Identifier: MIT
import argparse
import ast
import importlib.metadata as md
import json
from pathlib import Path

def report(roots):
    owners = md.packages_distributions()
    observed = {}
    files = set()
    for root in roots:
        files.update(root.rglob("*.py"))
    if not files:
        raise ValueError("no Python source discovered")
    for path in sorted(files):
        for node in ast.walk(ast.parse(path.read_bytes(), filename=str(path))):
            if isinstance(node, ast.Import):
                imports = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imports = [node.module.split(".")[0]]
            else:
                continue
            for name in imports:
                for owner in owners.get(name, []):
                    observed.setdefault(owner, set()).add(str(path))
    distributions = {d.metadata["Name"]: d for d in md.distributions() if d.metadata.get("Name")}
    # Retain declared metadata and console entry points so the reviewer can
    # distinguish transitive/build/CLI roles from absent source imports.
    metadata = {}
    for name, dist in sorted(distributions.items()):
        metadata[name] = {"requires_dist": sorted(getattr(dist, "requires", None) or []),
                          "console_scripts": sorted(ep.name for ep in getattr(dist, "entry_points", ())
                                                    if ep.group == "console_scripts")}
    return {"scope": "static import evidence and installed metadata; absence is not proof of non-use",
            "observed": {k: sorted(v) for k, v in sorted(observed.items())},
            "metadata": metadata,
            "review_candidates": sorted(distributions.keys() - observed.keys())}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("roots", nargs="+", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    a.out.write_text(json.dumps(report(a.roots), indent=2) + "\n", encoding="utf-8")

if __name__ == "__main__":
    main()
