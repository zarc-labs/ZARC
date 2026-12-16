"""Screen installed Python distributions for direct import evidence.

Run from the selected environment against source/test/tool roots. No direct
import does NOT mean unused: build, CLI, transitive, plugin, dynamic and
native uses need separate review. Never removes packages.
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
import ast
import importlib.metadata as md
import json
import platform
import re
import sys
from pathlib import Path


def distribution_key(name):
    """Normalize distribution identities per Python package name normalization."""
    return re.sub(r"[-_.]+", "-", name).lower()


def environment_identity():
    """The interpreter and installed distributions the screen was computed in.

    Without this a later reader cannot tell whether a distribution was absent from
    the environment or present and simply not imported.
    """
    distributions = {}
    identities = {}
    for distribution in md.distributions():
        name = distribution.metadata.get("Name")
        if not name:
            continue
        version = distribution.metadata.get("Version") or "NOT RECORDED"
        key = distribution_key(name)
        if key in identities:
            previous = identities[key]
            if distributions[previous] != version:
                raise ValueError("conflicting installed versions for " + key)
            if previous <= name:
                continue
            del distributions[previous]
        identities[key] = name
        distributions[name] = version
    return {"python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "executable": Path(sys.executable).name,
            "platform": platform.platform(),
            "distributions": dict(sorted(distributions.items()))}


def report(roots):
    environment = environment_identity()
    owners = md.packages_distributions()
    installed = {distribution_key(name): name for name in environment["distributions"]}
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
                    key = distribution_key(owner)
                    if key not in installed:
                        raise ValueError("import owner absent from distribution inventory: " + owner)
                    observed.setdefault(installed[key], set()).add(str(path))
    all_names = set(environment["distributions"])
    return {"scope": "static direct imports only; absence is not proof of non-use",
            "environment": environment,
            "observed": {k: sorted(v) for k, v in sorted(observed.items())},
            "review_candidates": sorted(all_names - observed.keys())}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("roots", nargs="+", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    a.out.write_text(json.dumps(report(a.roots), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
