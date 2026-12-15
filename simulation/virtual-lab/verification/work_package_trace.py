# SPDX-License-Identifier: Apache-2.0
"""Validate candidate source links and expose unmapped controlled obligations.

A source marker is not a test execution or criterion-level coverage verdict.
The full controlled requirement and clause register is never modified.
"""
import argparse
import csv
import json
from pathlib import Path
import re


def ids(path,key):
    with path.open(encoding="utf-8-sig",newline="") as stream:
        values=[row[key] for row in csv.DictReader(stream)]
    if not values or any(not item for item in values) or len(values)!=len(set(values)):
        raise ValueError(f"invalid controlled IDs: {path}")
    return set(values)


def assess(root,manifest):
    controlled=root/"docs/requirements/5.0.0"
    parents=ids(controlled/"requirements.csv","ID")
    clauses=ids(controlled/"clauses.csv","Clause_ID")
    if parents&clauses:
        raise ValueError("duplicate controlled identifiers")
    known=parents|clauses
    if manifest.get("schema")!="zarc.vhl-work-package-source-trace/1":
        raise ValueError("wrong trace schema")
    rows=manifest["packages"]
    if type(rows) is not list or len(rows)!=9 or {r["wp"] for r in rows}!=set(range(12,21)):
        raise ValueError("exact work package inventory required")
    mapped=set()
    report=[]
    for row in rows:
        refs=row["requirements"]
        if type(refs) is not list or not refs or len(refs)!=len(set(refs)) or not set(refs)<=known:
            raise ValueError(f"WP-{row['wp']}: unknown or duplicate requirement")
        if row.get("acceptance")!="NOT RUN" or not row.get("remaining"):
            raise ValueError("candidate scope and open boundaries required")
        tests=row["tests"]
        if type(tests) is not list or not tests:
            raise ValueError("missing candidate tests")
        seen=set()
        for test in tests:
            path=root/test["path"]
            selector=test["selector"]
            if (Path(test["path"]).is_absolute() or not path.resolve().is_relative_to(root.resolve())
                    or path.is_symlink() or not path.is_file()
                    or not isinstance(selector,str) or not re.fullmatch(r"[A-Za-z0-9_ .:-]{1,160}",selector)):
                raise ValueError("invalid test path or selector")
            pair=(test["path"],selector)
            if pair in seen or selector not in path.read_text(encoding="utf-8"):
                raise ValueError("missing or duplicate test selector")
            seen.add(pair)
        mapped.update(refs)
        report.append({"wp":row["wp"],"source_links":tests,"requirement_context":refs,
                       "remaining":row["remaining"],"acceptance":"NOT RUN"})
    return {"schema":"zarc.vhl-work-package-source-review/1","source_links_valid":True,
            "controlled_requirements":len(parents),"controlled_clauses":len(clauses),
            "candidate_context_count":len(mapped),"without_this_campaign_context":sorted(known-mapped),
            "criterion_coverage_proven":0,"packages":report,"acceptance":"NOT RUN"}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,required=True)
    parser.add_argument("--manifest",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    result=assess(args.root.resolve(),json.loads(args.manifest.read_text(encoding="utf-8")))
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with args.out.open("x",encoding="utf-8") as stream:
        json.dump(result,stream,indent=2)
        stream.write("\n")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
