#!/usr/bin/env python
"""Compare link records between two revisions/worktrees, per requirement_id."""
import json
import os
import subprocess
import sys

P = "docs/design/engineering-services/candidate-implementation-links.json"


def from_worktree(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)["links"]


def from_commit(rev):
    out = subprocess.run(["git", "-C", os.environ.get("REV_CWD","C:/workspace/estate-waves/ag1-trace"), "show", rev + ":" + P],
                         capture_output=True, text=True, encoding="utf-8")
    if out.returncode:
        print(out.stderr[:500], file=sys.stderr)
        sys.exit(1)
    return json.loads(out.stdout)["links"]


def key(l):
    return (tuple(l.get("test_paths") or ()), l.get("workflow") or "",
            tuple(l.get("workflow_test_refs") or ()), tuple(l.get("unit_test_ids") or ()),
            tuple(l.get("source_paths") or ()))


base = {l["requirement_id"]: l for l in from_worktree(P)}
ref = {l["requirement_id"]: l for l in from_commit(sys.argv[1])}
changed = []
for rid, r in ref.items():
    b = base.get(rid)
    if b is None:
        changed.append((rid, "NEW_RECORD"))
        continue
    diffs = []
    for f in ("test_paths", "workflow", "workflow_test_refs", "unit_test_ids",
              "source_paths", "scope", "design", "reviewed_files",
              "reviewed_base", "native_source_anchors"):
        if json.dumps(b.get(f), sort_keys=True) != json.dumps(r.get(f), sort_keys=True):
            diffs.append(f)
    if diffs:
        changed.append((rid, ",".join(diffs)))
print("ref records:", len(ref), "base records:", len(base))
print("changed:", len(changed))
for rid, d in changed:
    print(f"  {rid}: {d}")
