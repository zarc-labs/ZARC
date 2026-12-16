"""Report revision-bound exact and Python structural duplication candidates."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import ast
from collections import defaultdict
import hashlib
import json
import sys
from pathlib import Path

from .source_quality import identity, identical_blob_groups, inventory


MIN_AST_NODES = 30


def python_functions(raw, path):
    """Find nontrivial equal ASTs, ignoring the declared function name only."""
    for node in ast.walk(ast.parse(raw, filename=path)):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if sum(1 for _ in ast.walk(node)) < MIN_AST_NODES:
            continue
        name = node.name
        # Do not mutate nested definitions in the parsed tree.
        fields = dict(ast.iter_fields(node))
        fields["name"] = "_function"
        normalized = ast.dump(type(node)(**fields), include_attributes=False)
        fingerprint = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        yield fingerprint, {"path": path, "name": name, "line": node.lineno}


def review(platform, studio):
    roots = {"ZARC": platform.resolve(), "ZARC-Studio": studio.resolve()}
    if len(set(roots.values())) != 2:
        raise ValueError("two distinct checkouts required")
    inventories = {}
    exact = []
    functions = defaultdict(list)
    errors = []
    for repo, root in roots.items():
        try:
            revision, files = inventory(root)
        except (OSError, ValueError) as exc:
            raise ValueError(f'{repo}: {exc}') from exc
        counts = {"tracked": len(files), "python_parsed": 0, "python_failed": 0,
                  "other_formats": 0}
        inventories[repo] = {"commit": revision, "coverage": counts}
        for row in files:
            name = row["path"]
            path = repo + "/" + name
            exact.append({"path": path, "blob": row["blob"]})
            if Path(name).suffix != ".py":
                counts["other_formats"] += 1
                continue
            raw = (root / name).read_bytes()
            blob = hashlib.sha1(f"blob {len(raw)}\0".encode("ascii") + raw,
                                usedforsecurity=False).hexdigest()
            if blob != row["blob"]:
                raise ValueError("source changed: " + path)
            try:
                matches = list(python_functions(raw, path))
            except (SyntaxError, ValueError, UnicodeError) as exc:
                errors.append({"path": path, "error": str(exc)})
                counts["python_failed"] += 1
                continue
            counts["python_parsed"] += 1
            for fingerprint, location in matches:
                functions[fingerprint].append(location)
    for repo, root in roots.items():
        if identity(root) != inventories[repo]["commit"]:
            raise ValueError("checkout changed during review: " + repo)
    return {"schema": "zarc.duplication-review/1", "repositories": inventories,
            "analysis": {"python_version": sys.version.split()[0], "minimum_ast_nodes": MIN_AST_NODES,
                         "algorithm": "outer-name-normalized-ast-v1"},
            "exact_groups": identical_blob_groups(exact),
            "cross_repository_exact_groups": [group for group in identical_blob_groups(exact)
                                               if len({path.split("/", 1)[0] for path in group}) > 1],
            "python_function_groups": [
                {"fingerprint": key, "locations": locations,
                 "cross_repository": len({row["path"].split("/", 1)[0] for row in locations}) > 1}
                for key, locations in sorted(functions.items()) if len(locations) > 1],
            "parse_errors": errors, "semantic_review": "REQUIRED",
            "acceptance": "NOT RUN",
            "limitations": ["Exact blobs include intentional copies and non-source files.",
                             "Repository labels identify caller-supplied checkouts, not authenticated repository origins.",
                            "Python AST comparison ignores only the outer function name and formatting; "
                            "functions below 30 AST nodes are not compared.",
                            "Token clones, other languages, semantic equivalence, reachability "
                            "and exception decisions require separate review."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", type=Path, required=True)
    parser.add_argument("--studio", type=Path, required=True)
    args = parser.parse_args()
    report = review(args.platform, args.studio)
    print(json.dumps(report, indent=2, sort_keys=True))
    return int(bool(report["parse_errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
