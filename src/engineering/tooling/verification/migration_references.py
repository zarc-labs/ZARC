# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path, PurePosixPath
import re
import subprocess

# [Z2-007] The duplicate-key rejection contract lives in one place in this package: `strict_object`
# is built by engineering.local_exchange.serialization.duplicate_key_rejector in source_quality.
from engineering.tooling.verification.source_quality import strict_object


ROOT = Path(__file__).resolve().parents[4]
INVENTORY = Path("docs/governance/zero-legacy-migration-inventory.json")
COMMIT = re.compile(r"[0-9a-f]{40}")
REPOSITORIES = ("zarc-labs/ZARC", "zarc-labs/ZARC-Studio", "zarc-labs/OAIF")


def git(root, *arguments):
    return subprocess.check_output(["git", "-C", str(root), *arguments], stderr=subprocess.PIPE).decode("utf-8").strip()


def file_path(locator):
    if not isinstance(locator, str):
        raise ValueError("path locator must be text")
    path = re.sub(r":[1-9][0-9]*$", "", locator)
    if (not path or PurePosixPath(path).is_absolute() or ".." in PurePosixPath(path).parts
            or any(character in path for character in "\\\r\n\0:*?[") or path.startswith("-")):
        raise ValueError("invalid repository-relative path: " + repr(locator))
    return path


def verify(document, roots):
    if not isinstance(document, dict) or document.get("schema") != "zarc.zero-legacy-migration-inventory/1":
        raise ValueError("unsupported migration inventory schema")
    legs = document.get("legs")
    if not isinstance(legs, list) or not legs:
        raise ValueError("migration inventory must contain legs")
    declared = document.get("reference_exceptions", [])
    if not isinstance(declared, list):
        raise ValueError("reference_exceptions must be a list")
    exceptions = {}
    for entry in declared:
        # Name the offending record before anything else reads it: `entry["leg"]` and friends
        # raised a bare KeyError whose only trace in the report was the missing key's repr, which
        # told the operator nothing about which of the declared exceptions was malformed.
        if not isinstance(entry, dict) or not all(field in entry for field in ("leg", "endpoint", "index")):
            raise ValueError("invalid reference exception record: " + repr(entry))
        key = (entry["leg"], entry["endpoint"], entry["index"])
        if key in exceptions or entry.get("kind") not in {"prose", "unbound"} or not entry.get("reason"):
            raise ValueError("invalid or duplicate reference exception: " + repr(key))
        exceptions[key] = entry
    report = {"schema": "zarc.migration-reference-verification/1", "references": 0,
              "resolved": 0, "exceptions": [], "patterns": [], "errors": [],
              "scope": "Leg from/to path and subtree references only; recorded content identities and consumer prose are not verified.",
              "independent_review": "NOT RUN", "acceptance": "NOT RUN"}
    seen_legs, used_exceptions, commits = set(), set(), set()
    for leg in legs:
        if not isinstance(leg, dict) or not isinstance(leg.get("id"), str) or not leg["id"]:
            raise ValueError("invalid migration leg (an object with a text id is required): "
                             + repr(leg)[:120])
        identity = leg["id"]
        if identity in seen_legs:
            raise ValueError("duplicate migration leg: " + identity)
        seen_legs.add(identity)
        for side in ("from", "to"):
            if not isinstance(leg.get(side), dict):
                raise ValueError("migration leg %s has no %s endpoint object" % (identity, side))
            endpoint = leg[side]
            repository, revision = endpoint.get("repository"), endpoint.get("revision")
            if repository not in REPOSITORIES or repository not in roots:
                raise ValueError("repository checkout required: " + str(repository))
            paths = endpoint.get("paths", [])
            if not isinstance(paths, list):
                raise ValueError("endpoint paths must be a list")
            for index, locator in enumerate(paths):
                report["references"] += 1
                key = (identity, side, index)
                exception = exceptions.get(key)
                if exception:
                    if exception.get("path") != locator or exception.get("revision") != revision:
                        raise ValueError("reference exception no longer matches: " + repr(key))
                    if exception["kind"] == "unbound" and COMMIT.fullmatch(revision or ""):
                        raise ValueError("bound reference cannot use an unbound exception: " + repr(key))
                    if exception["kind"] == "prose" and " " not in locator:
                        raise ValueError("prose exception is a path locator: " + repr(key))
                    used_exceptions.add(key)
                    report["exceptions"].append(exception)
                    continue
                path = file_path(locator)
                try:
                    check_commit(roots[repository], repository, revision, commits)
                    if git(roots[repository], "cat-file", "-t", revision + ":" + path) != "blob":
                        raise ValueError("reference is not a file")
                    report["resolved"] += 1
                except (subprocess.CalledProcessError, ValueError) as error:
                    report["errors"].append({"leg": identity, "endpoint": side, "repository": repository,
                                             "revision": revision, "path": locator, "error": str(error)})
            pattern = endpoint.get("path_pattern")
            if pattern is not None:
                if not isinstance(pattern, str) or not pattern.endswith("/**"):
                    raise ValueError("unsupported subtree pattern: " + repr(pattern))
                prefix = file_path(pattern[:-3]) + "/"
                try:
                    check_commit(roots[repository], repository, revision, commits)
                    matches = git(roots[repository], "ls-tree", "-r", "--name-only", revision, "--", prefix).splitlines()
                    if not matches:
                        raise ValueError("subtree pattern matches no committed files")
                    report["patterns"].append({"leg": identity, "endpoint": side, "repository": repository,
                                               "revision": revision, "pattern": pattern, "files": len(matches)})
                except (subprocess.CalledProcessError, ValueError) as error:
                    report["errors"].append({"leg": identity, "endpoint": side, "pattern": pattern, "error": str(error)})
    if used_exceptions != set(exceptions):
        raise ValueError("unused reference exceptions: " + repr(sorted(set(exceptions) - used_exceptions)))
    report["status"] = "FAIL" if report["errors"] else "PASS"
    return report


def check_commit(root, repository, revision, seen):
    if not isinstance(revision, str) or not COMMIT.fullmatch(revision):
        raise ValueError("reference requires an exact commit ID")
    if (repository, revision) not in seen:
        if git(root, "cat-file", "-t", revision) != "commit":
            raise ValueError("reference revision is not a commit")
        seen.add((repository, revision))


def main():
    parser = argparse.ArgumentParser(description="Resolve migration endpoint references at their own recorded revisions.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--studio-root", type=Path, required=True)
    parser.add_argument("--oaif-root", type=Path, required=True)
    parser.add_argument("--inventory", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        document = json.loads((args.inventory or args.root / INVENTORY).read_text(encoding="utf-8"), object_pairs_hook=strict_object)
        roots = dict(zip(REPOSITORIES, (args.root, args.studio_root, args.oaif_root)))
        report = verify(document, roots)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        report = {"status": "FAIL", "error": str(error), "acceptance": "NOT RUN"}
    text = json.dumps(report, indent=2) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
