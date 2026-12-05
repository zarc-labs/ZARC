"""Generate traceable implementation-gap register and component/ICD design worklists."""
# SPDX-License-Identifier: MIT
from __future__ import annotations
import argparse
import csv
import json
import subprocess
from collections import Counter
from pathlib import Path
from generate_independent_review_pack import pack, read, ARC, ROOT

def split(value):
    return [v for v in value.split(";") if v and v!="-"]

def make(root):
    source=pack(root)
    components=read(root,ARC/"components.csv","Component_ID")
    interfaces=read(root,ARC/"interfaces.csv","Interface_ID")
    if len(components)!=30 or len(interfaces)!=28:
        raise ValueError("unexpected architecture inventory")
    # Explicit, manually grounded links only. H0 allocations are design links,
    # not semantic conformance evidence. Never infer clause closure from parent.
    h0=read(root,Path("docs/design/local-engineering/DD-006-requirement-allocation.csv"),"requirement_id")
    known={i["id"] for i in source["requirements_and_clauses"]}
    if not set(h0)<=known: raise ValueError("unknown H0 requirement link")
    scenario=json.loads((root/"simulation/vehicle/scenario.json").read_text())
    context=set(scenario["requirement_context"])
    if not context<=known: raise ValueError("unknown vehicle context")
    tracked=set(subprocess.check_output(["git","ls-files","-z"],cwd=root).decode().split("\0"))
    candidates={}
    for rid,row in h0.items():
        paths=[]
        for mod in split(row["design_modules"]):
            mod=mod.strip()
            if mod.endswith(".py"):
                path="src/engineering/local_exchange/"+mod
                if path not in tracked: raise ValueError("H0 module missing: "+path)
                paths.append(path)
        # Some design modules refer to schema descriptions rather than filenames.
        candidates[rid]={"paths":paths,"design":"docs/design/local-engineering/DD-006-requirement-allocation.csv",
                         "test_reference":row["verification_cases"],
                         "scope":"H0 synthetic candidate; not a full acceptance assessment"}
    for rid in sorted(context):
        if rid in candidates: raise ValueError("candidate link overlap; resolve explicitly")
        candidates[rid]={"paths":["simulation/vehicle/scenario.json","simulation/vehicle/vehicle.robot",
                                  "src/engineering/simulation/provider.py","src/engineering/simulation/telemetry.py"],
                         "design":"simulation/vehicle/README.md",
                         "test_reference":"Run A/B Native Four Node Scenario",
                         "scope":"scenario context only; not full requirement evidence"}
    # Explicit reviewed candidate links to additional implemented functions.
    # A linked test is a test reference, not an execution or acceptance claim.
    extra_path = Path("docs/design/engineering-services/candidate-implementation-links.json")
    extra = json.loads((root / extra_path).read_text(encoding="utf-8"))
    if extra["schema"] != 1:
        raise ValueError("unknown candidate link format")
    seen = set()
    for link in extra["links"]:
        rid = link["requirement_id"]
        if rid not in known or rid in seen:
            raise ValueError("unknown or duplicate candidate link: " + rid)
        seen.add(rid)
        for key in ("design", "workflow", "scope"):
            if not isinstance(link[key], str) or not link[key].strip():
                raise ValueError("incomplete candidate link: " + rid)
        for key in ("source_paths", "test_paths"):
            if not isinstance(link[key], list) or not link[key] or len(set(link[key])) != len(link[key]):
                raise ValueError("missing or duplicate candidate paths: " + rid)
        for rel in [link["design"], link["workflow"], *link["source_paths"], *link["test_paths"]]:
            if rel not in tracked or not (root / rel).is_file():
                raise ValueError("candidate path not tracked: " + rel)
        if rid not in candidates:
            candidates[rid] = {"paths": link["source_paths"], "design": link["design"],
                               "test_reference": "; ".join(link["test_paths"]),
                               "scope": link["scope"]}
        else:
            candidates[rid]["paths"] = sorted(set(candidates[rid]["paths"] + link["source_paths"]))
        candidates[rid]["additional_links"] = link
    rows=[]
    for item in source["requirements_and_clauses"]:
        key=item["id"];s=item["source"];a=item["allocation"]
        candidate=candidates.get(key)
        if candidate:
            for path in [candidate["design"],*candidate["paths"]]:
                if path not in tracked: raise ValueError("candidate path not tracked: "+path)
        rows.append({"id":key,"kind":item["kind"],"parent_id":s.get("Parent_ID",""),
                     "scope":s["Scope"],"gate":s.get("Gate",""),"requirement":s["Requirement"],
                     "acceptance_criteria":s["Acceptance"],"component":a["Component_ID"],
                     "interfaces":split(a["Interface_IDs"]),"adrs":split(a["ADR_IDs"]),
                     "verification_strategy":a["Verification_Strategy"],"candidate":candidate,
                     "implementation_state":"CANDIDATE_LINK_PRESENT" if candidate else "NOT ASSESSED",
                     "verification_state":"NOT ASSESSED","semantic_review":"NOT REVIEWED",
                     "acceptance":"NOT RUN","review_finding":"","reviewer":"","actual_evidence":[]})
    component_work=[]
    for cid,c in sorted(components.items()):
        assigned=[r["id"] for r in rows if r["component"]==cid]
        component_work.append({"id":cid,"architecture":c,"allocated_ids":assigned,
           "candidate_paths":sorted({p for r in rows if r["component"]==cid and r["candidate"] for p in r["candidate"]["paths"]}),
           "design_state":"WORKLIST; detailed design incomplete","approval":"NOT RECORDED",
           "required_design_decisions":{"module_boundaries":None,"state_and_invariants":None,
             "failure_and_recovery":None,"concurrency_and_resource_budgets":None,"authority":None,
             "test_cases_and_oracle":None,"configuration_applicability":None}})
    icds=[]
    for iid,i in sorted(interfaces.items()):
        icds.append({"id":iid,"architecture":i,
            "allocated_ids":[r["id"] for r in rows if iid in r["interfaces"]],
            "design_state":"WORKLIST; ICD not approved",
            "required_icd_decisions":{"versioned_data_schema":None,"sequence_and_state":None,
             "timing_and_capacity":None,"negative_response_and_recovery":None,
             "authentication_and_authority":None,"compatibility_and_test_vectors":None}})
    if len(rows)!=426 or len({r["id"] for r in rows})!=426:
        raise ValueError("incomplete register")
    return {"schema":"zarc.implementation-register/1","source_commit":source["source_commit"],
            "requirements_revision":source["requirements_revision"],"requirements_manifest_sha256":source["requirements_manifest_sha256"],"previous_requirements_tag":source["previous_requirements_tag"],"acceptance":"NOT RUN",
            "summary":dict(Counter(r["implementation_state"] for r in rows)),
            "rows":rows,"component_worklists":component_work,"interface_worklists":icds,
            "limitations":["candidate links are not a semantic review or a passed requirement",
              "unassessed means no reviewed link, not proof of absent implementation",
              "candidate source/test links describe partial implementation, not test execution or full acceptance",
              "clause assessment is independent of its parent",
              "review and actual evidence must be recorded by accountable reviewers"]}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    result=make(ROOT)
    args.out.mkdir(parents=True,exist_ok=False)
    (args.out/"implementation-register.json").write_text(json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    fields=["id","kind","parent_id","scope","gate","requirement","acceptance_criteria","component",
            "interfaces","adrs","verification_strategy","candidate","implementation_state",
            "verification_state","semantic_review","acceptance","review_finding","reviewer","actual_evidence"]
    with (args.out/"implementation-register.csv").open("w",encoding="utf-8-sig",newline="") as out:
        writer=csv.DictWriter(out,fieldnames=fields);writer.writeheader()
        for row in result["rows"]:
            writer.writerow({k:json.dumps(v,ensure_ascii=False,sort_keys=True) if isinstance(v,(dict,list)) else v for k,v in row.items()})
    print(json.dumps({"requirements":380,"clauses":46,"components":30,"interfaces":28,"summary":result["summary"],"accepted":0},sort_keys=True))

if __name__=="__main__":
    main()
