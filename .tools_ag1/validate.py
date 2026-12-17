#!/usr/bin/env python
"""Mechanically validate rescue link proposals against THIS worktree."""
import json
import subprocess
import unittest
from pathlib import Path

P = "docs/design/engineering-services/candidate-implementation-links.json"
REF = "C:/workspace/estate-waves/ag1-trace"


def commit_links(rev):
    out = subprocess.run(["git", "-C", REF, "show", rev + ":" + P],
                         capture_output=True, text=True, encoding="utf-8")
    return {l["requirement_id"]: l for l in json.loads(out.stdout)["links"]}


def resolve(selector):
    loader = unittest.TestLoader()
    try:
        suite = loader.loadTestsFromNames([selector])
    except Exception as exc:
        return "IMPORT-ERROR " + type(exc).__name__
    names = set()

    def walk(s):
        for t in s:
            if isinstance(t, unittest.TestSuite):
                walk(t)
            else:
                names.add(t.id())
    walk(suite)
    if not names:
        return "EMPTY"
    if selector in names:
        return "OK"
    if any(n.startswith(selector + ".") for n in names):
        return "CLASS-OK"
    return "NO-MATCH " + ",".join(sorted(names)[:3])


def main():
    rt = commit_links("f1d77f8f")
    with open(P, encoding="utf-8") as fh:
        base = {l["requirement_id"]: l for l in json.load(fh)["links"]}
    zt = [r for r, l in base.items() if not l.get("test_paths")]
    zw = [r for r, l in base.items() if not l.get("workflow")]
    report = {}
    for rid in sorted(set(zt) | set(zw)):
        prop = rt.get(rid) or {}
        entry = {"tp_missing": [], "sel_bad": {}, "wf_missing": False,
                 "ref_bad": [], "proposal": bool(prop.get("test_paths") or prop.get("workflow"))}
        wf_path = Path(prop.get("workflow") or "")
        if prop.get("workflow") and not wf_path.is_file():
            entry["wf_missing"] = True
        text = wf_path.read_text(encoding="utf-8") if wf_path.is_file() else ""
        for ref in prop.get("workflow_test_refs") or []:
            tp_ok = Path(ref.get("test_path") or "").is_file()
            if not tp_ok:
                entry["ref_bad"].append({
                    "wf": ref.get("workflow"),
                    "tp": ref.get("test_path"),
                    "sel_in_wf": (ref.get("selector") or "")[:40] in text,
                })
        for tp in prop.get("test_paths") or []:
            if not Path(tp).is_file():
                entry["tp_missing"].append(tp)
        for sel in prop.get("unit_test_ids") or []:
            r = resolve(sel)
            if r not in ("OK", "CLASS-OK"):
                entry["sel_bad"][sel] = r
        report[rid] = entry
    bad = {k: v for k, v in report.items()
           if v["proposal"] and (v["tp_missing"] or v["sel_bad"] or v["wf_missing"] or v["ref_bad"])}
    print("total inspected:", len(report))
    print("defective proposals:", len(bad))
    for k, v in sorted(bad.items()):
        print(k, json.dumps(v))
    print()
    print("CLEAN:", " ".join(sorted(k for k, v in report.items() if v["proposal"] and k not in bad)))
    print()
    print("NONE:", " ".join(sorted(k for k, v in report.items() if not v["proposal"])))


main()
