"""Generate unsigned independent review inputs from the controlled source registers."""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REQ = Path("docs/requirements/5.0.0")
ARC = Path("docs/architecture/5.0.0")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(root, rel, key):
    with (root/rel).open(encoding="utf-8-sig",newline="") as stream:
        rows=list(csv.DictReader(stream))
    result={row[key]:row for row in rows}
    if len(result)!=len(rows) or "" in result:
        raise ValueError(f"duplicate or empty identifier: {rel}")
    return result


def pack(root):
    requirements=read(root,REQ/"requirements.csv","ID")
    clauses=read(root,REQ/"clauses.csv","Clause_ID")
    trace=read(root,ARC/"traceability/requirements-traceability.csv","Requirement_ID")
    clause_trace=read(root,ARC/"traceability/clause-traceability.csv","Clause_ID")
    if len(requirements)!=380 or len(clauses)!=46 or set(requirements)!=set(trace) or set(clauses)!=set(clause_trace):
        raise ValueError("review coverage is incomplete")
    items=[]
    for req,row in requirements.items():
        alloc=trace[req]
        if (row["Scope"],row["Gate"],row["Profile"])!=(alloc["Scope"],alloc["Gate"],alloc["Profile"]):
            raise ValueError(f"allocation metadata drift {req}")
        items.append({"id":req,"kind":"requirement","source":row,"allocation":alloc,
                      "review":{"state":"NOT REVIEWED","reviewer":"","rationale":"","finding_id":"","evidence_reference":""}})
    for cid,row in clauses.items():
        alloc=clause_trace[cid]
        if row["Parent_ID"] not in requirements or row["Parent_ID"]!=alloc["Parent_ID"] or row["Scope"]!=alloc["Scope"]:
            raise ValueError(f"clause metadata drift {cid}")
        items.append({"id":cid,"kind":"clause","source":row,"allocation":alloc,
                      "review":{"state":"NOT REVIEWED","reviewer":"","rationale":"","finding_id":"","evidence_reference":""}})
    readme=(root/ARC/"README.md").read_text(encoding="utf-8")
    deliverables=re.findall(r"^\| (ARC-\d{3}) \| ([^|]+) \| (.+?) \| Draft \|$",readme,re.M)
    if len(deliverables)!=30 or {r[0] for r in deliverables}!={f"ARC-{i:03d}" for i in range(1,31)}:
        raise ValueError("deliverable register incomplete")
    docs=[{"id":i,"title":t.strip(),"artifact_links":links,"state":"NOT REVIEWED",
           "reviewer":"","finding_id":"","rationale":""} for i,t,links in deliverables]
    sections={"ADR":(ARC/"adr","ADR-*.md"),"views":(ARC/"views","*.mmd")}
    registers={k:[{"path":p.relative_to(root).as_posix(),"sha256":sha(p),"state":"NOT REVIEWED"}
                   for p in sorted((root/rel).glob(glob))] for k,(rel,glob) in sections.items()}
    for key,file,pattern,expected in [
        ("risks","23-risks.md",r"RISK-\d{3}",23),
        ("change_requests","24-change-requests.md",r"CR-\d{3}",17),
        ("self_review_findings","review-record.md",r"RF-\d{3}",20),
    ]:
        path=root/ARC/file
        ids=sorted(set(re.findall(pattern,path.read_text(encoding="utf-8"))))
        # References can be repeated; count distinct review rows, not mentions.
        if len(ids)!=expected:
            raise ValueError(f"unexpected {key} register coverage: {len(ids)}")
        registers[key]=[{"id":i,"source":(ARC/file).as_posix(),"state":"NOT REVIEWED","disposition":""} for i in ids]
    sources={}
    for rel in (REQ,ARC):
        for p in sorted((root/rel).rglob("*")):
            if p.is_file():
                sources[p.relative_to(root).as_posix()]=sha(p)
    return {"schema":"zarc.independent-review-input/1",
            "source_commit":subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip(),
            "requirements_revision":json.loads((root/REQ/"manifest.json").read_text(encoding="utf-8"))["baseline"],
            "requirements_manifest_sha256":sha(root/REQ/"manifest.json"),
            "previous_requirements_tag":subprocess.check_output(["git","rev-parse","requirements-v5.0.0^{commit}"],cwd=root,text=True).strip(),
            "architecture":"5.0.0-draft.1","acceptance":"NOT RUN","approval":"NOT RECORDED",
            "reviewer":{"name":"","organization":"","competence":"","independence_declaration":"",
                        "conflicts":"","date":"","decision":"NOT RECORDED"},
            "source_sha256":sources,"requirements_and_clauses":items,"deliverables":docs,"registers":registers,
            "note":"Generated inputs only. No human judgement or independent approval is implied."}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    record=pack(ROOT)
    args.out.mkdir(parents=True,exist_ok=False)
    (args.out/"review-input.json").write_text(json.dumps(record,indent=2,ensure_ascii=False,sort_keys=True)+"\n",encoding="utf-8")
    fields=["id","kind","requirement","acceptance_criteria","scope","gate","component","interfaces","adrs",
            "allocation_rationale","evidence_plan","review_state","reviewer","finding_id","rationale","evidence_reference"]
    with (args.out/"review-input.csv").open("w",encoding="utf-8-sig",newline="") as out:
        writer=csv.DictWriter(out,fieldnames=fields); writer.writeheader()
        for i in record["requirements_and_clauses"]:
            s,a=i["source"],i["allocation"]
            writer.writerow(dict(id=i["id"],kind=i["kind"],requirement=s["Requirement"],acceptance_criteria=s["Acceptance"],
                scope=s["Scope"],gate=s.get("Gate",""),component=a["Component_ID"],interfaces=a["Interface_IDs"],adrs=a["ADR_IDs"],
                allocation_rationale=a["Review_Note"],evidence_plan=a["Evidence_Plan"],review_state="NOT REVIEWED"))
    print(f"{len(record['requirements_and_clauses'])} requirement/clause inputs; {len(record['deliverables'])} architecture deliverables; all decisions NOT RECORDED")

if __name__=="__main__":
    main()
