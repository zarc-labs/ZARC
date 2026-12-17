#!/usr/bin/env python
"""Dump obligation text + rescue-linked test method source for genuineness review."""
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

P = "docs/design/engineering-services/candidate-implementation-links.json"
REF = "C:/workspace/estate-waves/ag1-trace"
REQ = Path("docs/requirements/5.0.0")


def commit_links(rev):
    out = subprocess.run(["git", "-C", REF, "show", f"{rev}:{P}"],
                         capture_output=True, text=True, encoding="utf-8")
    return {l["requirement_id"]: l for l in json.loads(out.stdout)["links"]}


def texts():
    t = {}
    for row in csv.DictReader(open(REQ / "requirements.csv", newline="", encoding="utf-8-sig")):
        t[row["ID"]] = (row["Requirement"], row["Acceptance"], row["Verification_method"],
                        row["Scope"])
    for row in csv.DictReader(open(REQ / "clauses.csv", newline="", encoding="utf-8-sig")):
        t[row["Clause_ID"]] = (row["Requirement"], row["Acceptance"], "(clause)", row["Scope"])
    return t


def method_src(path, dotted):
    cls, meth = dotted.rsplit(".", 1)
    cls = cls.rsplit(".", 1)[-1]
    try:
        src = Path(path).read_text(encoding="utf-8")
    except OSError:
        return "<missing file>"
    m = re.search(r"\n    def " + re.escape(meth) + r"\(self.*?(?=\n    def |\nclass |\Z)",
                  src, re.S)
    if not m:
        m = re.search(r"\ndef " + re.escape(meth) + r"\(.*?(?=\ndef |\nclass |\Z)", src, re.S)
    return m.group(0).strip() if m else "<selector not found in file>"


def main():
    want = sys.argv[1:]
    rt = commit_links("f1d77f8f")
    T = texts()
    for rid in want:
        req = T.get(rid, ("<no register row>",) * 4)
        print("#" * 78)
        print("##", rid)
        print("REQ:", req[0][:700])
        print("ACC:", req[1][:500])
        print("VM :", req[2][:200])
        l = rt.get(rid, {})
        print("PROPOSED test_paths:", l.get("test_paths"))
        print("PROPOSED workflow:", l.get("workflow"))
        for sel in l.get("unit_test_ids") or []:
            tp = sel.split(".py.")[-1]
            path = None
            for cand in l.get("test_paths") or []:
                mod = cand[:-3].replace("/", ".").replace("\\", ".")
                if sel.startswith(mod + "."):
                    path = cand
                    break
            print("--- selector", sel, "in", path)
            if path:
                print(method_src(path, sel)[:1400])
        print()


main()
