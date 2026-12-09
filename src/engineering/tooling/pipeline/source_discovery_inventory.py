"""Inventory every tracked artifact against explicit implementation links."""
# SPDX-License-Identifier: MIT
from collections import Counter, defaultdict
import argparse
import json
from pathlib import Path
import re
import subprocess

from engineering.pipeline.generate_implementation_register import make
from engineering.pipeline.record_unit_execution import checkout_identity

AREAS = frozenset(("src", "tests", "simulation", "tools", "interfaces", ".github", "website"))


def tracked_blobs(root, revision):
    """Use the pinned Git tree, not a filesystem glob or an inferred filename."""
    raw = subprocess.check_output(
        ["git", "ls-tree", "-r", "-z", "--full-tree", revision], cwd=root)
    entries = {}
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        metadata, name = entry.split(b"\t", 1)
        mode, kind, digest = metadata.decode("ascii").split()
        path = name.decode("utf-8")
        if path in entries or kind not in ("blob", "commit"):
            raise ValueError("duplicate or unsupported tracked artifact")
        entries[path] = {"mode": mode, "kind": kind, "git_object": digest}
    return entries


def inventory(register, entries):
    """Report links and a complete review queue; never infer functional absence."""
    if (register["schema"] != "zarc.implementation-register/1"
            or register["acceptance"] != "NOT RUN"):
        raise ValueError("unsupported register identity")
    revision = register["source_commit"]
    manifest = register["requirements_manifest_sha256"]
    if not re.fullmatch(r"[a-f0-9]{40}", revision) or not re.fullmatch(r"[a-f0-9]{64}", manifest):
        raise ValueError("invalid source or manifest identity")
    ids = {row["id"] for row in register["rows"]}
    if len(ids) != len(register["rows"]):
        raise ValueError("duplicate obligation identity")
    reverse = defaultdict(lambda: defaultdict(set))

    def link(path, role, rid):
        if path not in entries:
            raise ValueError("link outside tracked inventory: " + path)
        reverse[path][role].add(rid)

    for row in register["rows"]:
        if row["acceptance"] != "NOT RUN":
            raise ValueError("acceptance is not discovery evidence")
        candidate = row["candidate"] or {}
        extra = candidate.get("additional_links", {})
        for path in candidate.get("paths", []):
            link(path, "candidate_source", row["id"])
        for path in extra.get("source_paths", []):
            link(path, "explicit_source", row["id"])
        for path in extra.get("test_paths", []):
            link(path, "explicit_test", row["id"])
        for path in {candidate.get("design"), extra.get("design")} - {None}:
            link(path, "design", row["id"])
        if extra.get("workflow"):
            link(extra["workflow"], "workflow", row["id"])
        for ref in extra.get("workflow_test_refs", []):
            link(ref.get("workflow", extra["workflow"]), "workflow", row["id"])
    files = []
    summary = defaultdict(Counter)
    for path, obj in sorted(entries.items()):
        if not re.fullmatch(r"[a-f0-9]{40}", obj["git_object"]):
            raise ValueError("invalid tracked object identity")
        top = path.split("/", 1)[0]
        area = top if top in AREAS or top == "docs" else "other"
        roles = {role: sorted(values) for role, values in sorted(reverse[path].items())}
        state = "LINK_PRESENT" if roles else "NO_DIRECT_LINK"
        files.append({"path": path, **obj, "area": area, "links": roles,
                      "link_state": state, "semantic_review": "NOT REVIEWED",
                      "implementation_disposition": "NOT ASSESSED"})
        summary[area][state] += 1
    return {"schema": "zarc.source-discovery-inventory/1", "source_commit": revision,
            "requirements_manifest_sha256": manifest, "tracked_files": len(files),
            "obligations": len(ids), "areas": {area: dict(sorted(counts.items()))
                                             for area, counts in sorted(summary.items())},
            "files": files, "semantic_review_complete": False, "acceptance": "NOT RUN",
            "limitations": ["A direct link is not complete semantic traceability.",
                            "No direct link does not prove missing functionality.",
                            "Every tracked object remains subject to review; generated reports do not certify review."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    out = args.out.resolve()
    if not out.is_relative_to(root / "build"):
        parser.error("output must be under build/")
    revision = checkout_identity(root)
    register = make(root)
    if register["source_commit"] != revision or len(register["rows"]) != 426:
        raise ValueError("incomplete or changed controlled inventory")
    report = inventory(register, tracked_blobs(root, revision))
    if checkout_identity(root) != revision:
        raise ValueError("checkout changed during discovery")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, sort_keys=True, indent=2)
        handle.write("\n")
    print(f'{report["tracked_files"]} tracked artifacts inventoried; semantic review remains open')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
