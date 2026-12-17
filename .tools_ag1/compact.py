#!/usr/bin/env python
"""Compact review: obligation text vs proposed selector names + docstrings."""
import csv
import json
import re
import subprocess
from pathlib import Path

P = "docs/design/engineering-services/candidate-implementation-links.json"
REF = "C:/workspace/estate-waves/ag1-trace"
REQ = Path("docs/requirements/5.0.0")


def commit_links(rev):
    out = subprocess.run(["git", "-C", REF, "show", rev + ":" + P],
                         capture_output=True, text=True, encoding="utf-8")
    return {l["requirement_id"]: l for l in json.loads(out.stdout)["links"]}


def texts():
    t = {}
    for row in csv.DictReader(open(REQ / "requirements.csv", newline="", encoding="utf-8-sig")):
        t[row["ID"]] = (row["Requirement"], row["Acceptance"], row["Verification_method"])
    for row in csv.DictReader(open(REQ / "clauses.csv", newline="", encoding="utf-8-sig")):
        t[row["Clause_ID"]] = (row["Requirement"], row["Acceptance"], "clause")
    return t


rt = commit_links("f1d77f8f")
T = texts()
import sys
for rid in sys.argv[1:]:
    q = T.get(rid, ("<none>",) * 3)
    print("## " + rid)
    print("  REQ: " + q[0][:330].replace("\n", " "))
    print("  ACC: " + q[1][:220].replace("\n", " "))
    l = rt.get(rid, {})
    print("  WF : " + str(l.get("workflow")))
    for s in l.get("unit_test_ids") or []:
        print("   - " + s.split(".", 2)[-1])
    print()
