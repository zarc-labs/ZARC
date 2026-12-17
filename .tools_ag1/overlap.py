#!/usr/bin/env python
"""For each proposal, check whether the linked test file exercises the obligation's source modules."""
import json
import re
import subprocess
from pathlib import Path

P = "docs/design/engineering-services/candidate-implementation-links.json"
REF = "C:/workspace/estate-waves/ag1-trace"


def commit_links(rev):
    out = subprocess.run(["git", "-C", REF, "show", rev + ":" + P],
                         capture_output=True, text=True, encoding="utf-8")
    return {l["requirement_id"]: l for l in json.loads(out.stdout)["links"]}


rt = commit_links("f1d77f8f")
with open(P, encoding="utf-8") as fh:
    base = {l["requirement_id"]: l for l in json.load(fh)["links"]}

import sys
for rid in sys.argv[1:]:
    b = base[rid]
    l = rt.get(rid, {})
    srcs = b.get("source_paths") or []
    mods = {Path(s).stem for s in srcs}
    print("## " + rid + "  design=" + str(b.get("design")))
    print("  base source_paths: " + ", ".join(srcs))
    hits = []
    misses = []
    for tp in l.get("test_paths") or []:
        text = Path(tp).read_text(encoding="utf-8") if Path(tp).is_file() else ""
        found = sorted(m for m in mods if m and re.search(r"\b" + re.escape(m) + r"\b", text))
        (hits if found else misses).append((tp, found))
    for tp, f in hits:
        print("  HIT  " + tp + " <- " + ",".join(f))
    for tp, f in misses:
        print("  ?    " + tp + " (no source-module token)")
    print()
