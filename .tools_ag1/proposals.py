#!/usr/bin/env python
"""Dump rescue-proposed links for the zero-test/zero-workflow records at my base."""
import json
import subprocess

P = "docs/design/engineering-services/candidate-implementation-links.json"
REF = "C:/workspace/estate-waves/ag1-trace"


def commit_links(rev):
    out = subprocess.run(["git", "-C", REF, "show", f"{rev}:{P}"],
                         capture_output=True, text=True, encoding="utf-8")
    return {l["requirement_id"]: l for l in json.loads(out.stdout)["links"]}


rt = commit_links("f1d77f8f")
with open(P, encoding="utf-8") as fh:
    mb = {l["requirement_id"]: l for l in json.load(fh)["links"]}

zt = [r for r, l in mb.items() if not l.get("test_paths")]
zw = [r for r, l in mb.items() if not l.get("workflow")]
print("base zero-test:", len(zt), "zero-wf:", len(zw))
print()
print("=== rescue proposals for zero-test records ===")
for r in sorted(zt):
    l = rt.get(r, {})
    tp = l.get("test_paths") or []
    ut = l.get("unit_test_ids") or []
    wf = l.get("workflow") or ""
    wtr = l.get("workflow_test_refs") or []
    if tp:
        print(f"{r}\n  test_paths: {tp}\n  unit_test_ids: {ut}\n  workflow: {wf}\n  wf_refs: {wtr}")
print()
print("=== records where rescue added workflow but base zero-wf and rescue test_paths empty ===")
for r in sorted(set(zw) - set(zt)):
    print(" ", r, rt.get(r, {}).get("workflow"))
print()
print("=== still zero-test in rescue among base zero-test ===")
for r in sorted(zt):
    if not (rt.get(r, {}).get("test_paths")):
        print(" ", r)
