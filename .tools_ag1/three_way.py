#!/usr/bin/env python
"""Three-way link comparison: rescue base / rescue tip / my current base."""
import json
import os
import subprocess

P = "docs/design/engineering-services/candidate-implementation-links.json"
REF = "C:/workspace/estate-waves/ag1-trace"
FIELDS = ("test_paths", "workflow", "workflow_test_refs", "unit_test_ids",
          "source_paths", "scope", "design", "reviewed_files", "reviewed_base",
          "native_source_anchors")


def commit_links(rev, cwd):
    out = subprocess.run(["git", "-C", cwd, "show", f"{rev}:{P}"],
                         capture_output=True, text=True, encoding="utf-8")
    if out.returncode:
        raise SystemExit(out.stderr[:400])
    return {l["requirement_id"]: l for l in json.loads(out.stdout)["links"]}


def local():
    with open(P, encoding="utf-8") as fh:
        return {l["requirement_id"]: l for l in json.load(fh)["links"]}


rb = commit_links("7ea2f810", REF)      # rescue branch base (pre-W5)
rt = commit_links("f1d77f8f", REF)      # rescue tip
mb = local()                            # my current base (pre-main tip)


def diffs(a, b, rid):
    return [f for f in FIELDS
            if json.dumps(a.get(f), sort_keys=True) != json.dumps(b.get(f), sort_keys=True)]


rescue_changed = {r for r in rt if diffs(rb.get(r, {}), rt[r], r)}
mine_changed = {r for r in mb if diffs(rb.get(r, {}), mb.get(r, {}), r)}
print("rescue changed:", len(rescue_changed))
print("pre-main (W5 etc) changed:", len(mine_changed))
both = sorted(rescue_changed & mine_changed)
print("CONFLICT (both touched):", len(both))
for r in both:
    print("  ", r, "rescue:", diffs(rb[r], rt[r], r), "| premain:", diffs(rb[r], mb[r], r))
print()
print("rescue-only (safe to consider):")
for r in sorted(rescue_changed - mine_changed):
    print("  ", r, diffs(rb[r], rt[r], r))
