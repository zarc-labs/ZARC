"""Generate traceable implementation-gap register and component/ICD design worklists."""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
import ast
import csv
import io
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

from engineering.tooling.pipeline.bidirectional_trace import build_trace

from .generate_independent_review_pack import ARC, ROOT, pack, read
from .workflow_test_refs import validate_workflow_test_refs

OUTPUT_FILES = ("implementation-register.json", "requirement-test-trace.json",
                "bidirectional-trace.json", "deep-obligation-trace.json",
                "implementation-register.csv")


def split(value):
    """Split a semicolon list into normalized references; padding is not content."""
    items = [item.strip() for item in value.split(";")]
    return [item for item in items if item and item != "-"]


def withdrawn_workflows(extra):
    """Workflows the register records as removed, each with the commit that removed it."""
    declared = extra.get("withdrawn_workflows", {})
    if type(declared) is not dict:
        raise ValueError("invalid withdrawn workflow register")
    for path, commit in declared.items():
        if (not path.startswith(".github/workflows/") or "\\" in path
                or not re.fullmatch(r"[0-9a-f]{7,40}", commit)):
            raise ValueError("invalid withdrawn workflow entry: " + path)
    return declared


def resolve_workflow(root, workflow, tracked, withdrawn):
    """A candidate workflow must resolve in this revision or be declared withdrawn."""
    if workflow in withdrawn:
        if workflow in tracked or (root / workflow).exists():
            # Restoring a workflow means deleting its entry from the withdrawn set
            # in the same change, so the reference is checked again.
            raise ValueError("workflow declared withdrawn but present: " + workflow)
        return "WITHDRAWN"
    if workflow not in tracked or not (root / workflow).is_file():
        raise ValueError("candidate workflow not tracked or absent: " + workflow)
    return "PRESENT"


def discoverable_test_classes(tree):
    """Classes a unittest runner discovers, resolved through local base classes."""
    classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}

    def is_test_class(name, seen=()):
        node = classes.get(name)
        if node is None or name in seen:
            return False
        return any(base == "TestCase" or base.endswith(".TestCase")
                   or is_test_class(base, (*seen, name))
                   for base in (ast.unparse(b) for b in node.bases))

    return {name for name in classes if is_test_class(name)}


def validated_unit_test_ids(root, link):
    """Validate selectors without importing tests or executing discovery."""
    ids = link.get("unit_test_ids", [])
    if not isinstance(ids, list) or any(not isinstance(case, str) for case in ids):
        raise ValueError(f"{link['requirement_id']}: invalid unit test selector list")
    if len(set(ids)) != len(ids):
        raise ValueError(f"{link['requirement_id']}: duplicate unit test selector")
    for case in ids:
        parts = case.split(".")
        if (len(parts) < 4 or parts[0] != "tests"
                or any(not part.isidentifier() for part in parts)
                or not parts[-1].startswith("test_")):
            raise ValueError(f"invalid unit test selector: {case}")
        module, class_name, method = parts[:-2], parts[-2], parts[-1]
        path = "/".join(module) + ".py"
        if path not in link["test_paths"]:
            raise ValueError(f"unit test selector outside linked test files: {case}")
        tree = ast.parse((root / path).read_text(encoding="utf-8-sig"), filename=path)
        # A method defined on a class the runner would not collect is not a link.
        if class_name not in discoverable_test_classes(tree):
            raise ValueError(f"unit test selector is not runner-discoverable: {case}")
        if not any(isinstance(cls, ast.ClassDef) and cls.name == class_name
                   and any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                           and node.name == method for node in cls.body)
                   for cls in tree.body):
            raise ValueError(f"unit test selector does not exist: {case}")
    return ids


def make_test_trace(register):
    rows = []
    for item in register["rows"]:
        candidate = item["candidate"] or {}
        link = candidate.get("additional_links", {})
        case_ids = link.get("unit_test_ids", [])
        workflow_refs = link.get("workflow_test_refs", [])
        workflow_state = candidate.get("workflow_state")
        # A withdrawn workflow records where a check was once defined; it is not a
        # current linkage form, so it is retained and quantified separately below.
        resolved = workflow_state == "PRESENT"
        forms = [name for name, present in (("UNIT", case_ids),
                                            ("WORKFLOW", workflow_refs and resolved)) if present]
        state = ("CASE_LINKED" if case_ids else "WORKFLOW_CASE_LINKED" if workflow_refs and resolved
                 else "CANDIDATE_REFERENCE" if candidate else "NOT ASSESSED")
        rows.append({
            "requirement_id": item["id"],
            "kind": item["kind"],
            "parent_id": item["parent_id"],
            "scope": item["scope"],
            "interface_ids": item["interfaces"],
            "source_paths": candidate.get("paths", []),
            "test_paths": link.get("test_paths", []),
            "unit_test_ids": case_ids,
            "workflow_test_refs": workflow_refs,
            "workflow_state": workflow_state,
            # Both linkage forms are retained, so one primary state cannot hide the other.
            "linkage_forms": forms,
            "workflow_execution": "NOT JOINED" if workflow_refs else "NOT LINKED",
            # The candidate test reference stays in the trace even where selectors exist.
            "test_reference": candidate.get("test_reference"),
            "candidate_scope": link.get("scope", candidate.get("scope")),
            "workflow": link.get("workflow"),
            "trace_state": state,
            "acceptance": item["acceptance"],
        })
    return {
        "schema": "zarc.requirement-test-trace/1",
        "source_commit": register["source_commit"],
        "requirements_manifest_sha256": register["requirements_manifest_sha256"],
        "summary": dict(Counter(row["trace_state"] for row in rows)),
        # Each linkage form is counted on its own, so neither can hide the other and a
        # recorded reference with no resolvable workflow is not counted as linkage.
        "linkage_summary": {
            "records": len(rows),
            "unit_selectors": sum(bool(row["unit_test_ids"]) for row in rows),
            "workflow_references": sum(bool(row["workflow_test_refs"]) for row in rows),
            "both": sum(bool(row["unit_test_ids"] and row["workflow_test_refs"]) for row in rows),
            "neither": sum(not row["unit_test_ids"] and not row["workflow_test_refs"]
                           for row in rows),
            "workflow_unresolved": sum(bool(row["workflow_test_refs"])
                                       and row["workflow_state"] != "PRESENT" for row in rows),
        },
        "rows": rows,
        "limitations": [
            "Candidate links describe supported sub-behavior. Test outcomes are retained by their workflows.",
            "Workflow test references identify source and job anchors, not observed outcomes.",
            "A reference to a withdrawn workflow names a check that no longer exists in this revision.",
            "A parent requirement link does not provide a test link for its clauses.",
            "Unassessed items and linked tests require independent semantic disposition.",
        ],
    }


def vehicle_context(scenario, known):
    """Scenario context requirements; a repetition would silently shrink the inventory."""
    context = scenario["requirement_context"]
    if not isinstance(context, list) or len(set(context)) != len(context):
        raise ValueError("duplicate vehicle context requirement")
    if not set(context) <= known:
        raise ValueError("unknown vehicle context")
    return context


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
    context=set(vehicle_context(scenario,known))
    tracked=set(subprocess.check_output(["git","ls-files","-z"],cwd=root).decode().split("\0"))
    unresolved_design=[]
    candidates={}
    for rid,row in h0.items():
        paths=[]
        documents=[]
        for mod in split(row["design_modules"]):
            if mod.endswith(".py"):
                path="src/engineering/local_exchange/"+mod
                if path not in tracked: raise ValueError("H0 module missing: "+path)
                paths.append(path)
            else:
                # A design module that names a schema or other relationship cannot be
                # joined to a source path; retain it for explicit reconciliation.
                documents.append(mod)
                unresolved_design.append({"id":rid,"reference":mod})
        candidates[rid]={"paths":paths,"design":"docs/design/local-engineering/DD-006-requirement-allocation.csv",
                         "test_reference":row["verification_cases"],
                         "scope":"H0 synthetic candidate; not a full acceptance assessment",
                         "validated":True,"design_documents":documents,
                         "workflow_state":"NOT LINKED","unresolvable_workflow_refs":0}
    for rid in sorted(context):
        if rid in candidates: raise ValueError("candidate link overlap; resolve explicitly")
        candidates[rid]={"paths":["simulation/vehicle/scenario.json","simulation/vehicle/vehicle.robot",
                                  "src/engineering/simulation/provider.py","src/engineering/simulation/telemetry.py"],
                         "design":"simulation/vehicle/README.md",
                         "test_reference":"Run A/B Native Four Node Scenario",
                         "scope":"scenario context only; not full requirement evidence",
                         "validated":True,"design_documents":[],
                         "workflow_state":"NOT LINKED","unresolvable_workflow_refs":0}
    # Explicit reviewed candidate links to additional implemented functions.
    # A linked test is a test reference, not an execution or acceptance claim.
    extra_path = Path("docs/design/engineering-services/candidate-implementation-links.json")
    extra = json.loads((root / extra_path).read_text(encoding="utf-8"))
    if extra["schema"] != 1:
        raise ValueError("unknown candidate link format")
    # The withdrawn set is controlled data: an absent workflow is only acceptable
    # here, and an entry for a workflow that exists is a stale declaration.
    withdrawn = withdrawn_workflows(extra)
    seen = set()
    discovery_only = []
    for link in extra["links"]:
        rid = link["requirement_id"]
        if rid not in known or rid in seen:
            raise ValueError("unknown or duplicate candidate link: " + rid)
        seen.add(rid)
        for key in ("design", "workflow", "scope"):
            if not isinstance(link[key], str) or not link[key].strip():
                raise ValueError("incomplete candidate link: " + rid)
        for key in ("source_paths", "test_paths"):
            if not isinstance(link[key], list) or len(set(link[key])) != len(link[key]):
                raise ValueError("missing or duplicate candidate paths: " + rid)
        state = resolve_workflow(root, link["workflow"], tracked, withdrawn)
        for rel in [link["design"], *link["source_paths"], *link["test_paths"]]:
            if rel not in tracked or not (root / rel).is_file():
                raise ValueError("candidate path not tracked or absent: " + rel)
        validated_unit_test_ids(root, link)
        validate_workflow_test_refs(root, link, tracked=tracked, withdrawn=withdrawn)
        # A recorded anchor on a withdrawn workflow stays in the evidence record but
        # cannot be resolved at this revision, so it is counted rather than promoted.
        resolution = {"workflow_state": state,
                      "unresolvable_workflow_refs": sum(
                          1 for ref in link.get("workflow_test_refs", [])
                          if ref.get("workflow", link["workflow"]) in withdrawn)}
        if not link["source_paths"] or not link["test_paths"]:
            # Retain discovery candidates explicitly; never count a source-only
            # or empty record as a validated source/test implementation link.
            discovery_only.append({"id": rid, "source_paths": link["source_paths"],
                                   "test_paths": link["test_paths"],
                                   "scope": link["scope"],
                                   "state": ("TEST ARTIFACT MISSING" if link["source_paths"]
                                             else "NO SOURCE OR TEST ARTIFACT"),
                                   **resolution})
            # The primary record still shows what discovery found, without an
            # additional link, so no summary can read it as a reviewed link.
            entry = candidates.setdefault(rid, {"paths": [], "design": link["design"],
                                                "test_reference": "; ".join(link["test_paths"]),
                                                "scope": link["scope"], "validated": False,
                                                "design_documents": []})
            entry["paths"] = sorted(set(entry["paths"] + link["source_paths"]))
            entry["test_paths"] = list(link["test_paths"])
            entry.update(resolution)
            continue
        if rid not in candidates:
            candidates[rid] = {"paths": link["source_paths"], "design": link["design"],
                               "test_reference": "; ".join(link["test_paths"]),
                               "scope": link["scope"], "validated": True,
                               "design_documents": []}
        else:
            candidates[rid]["paths"] = sorted(set(candidates[rid]["paths"] + link["source_paths"]))
            candidates[rid]["validated"] = True
        candidates[rid]["additional_links"] = link
        candidates[rid].update(resolution)
    rows=[]
    for item in source["requirements_and_clauses"]:
        key=item["id"];s=item["source"];a=item["allocation"]
        candidate=candidates.get(key)
        if candidate:
            for path in [candidate["design"],*candidate["paths"]]:
                if path not in tracked or not (root / path).is_file():
                    raise ValueError("candidate path not tracked or absent: "+path)
        rows.append({"id":key,"kind":item["kind"],"parent_id":s.get("Parent_ID",""),
                     "scope":s["Scope"],"gate":s.get("Gate",""),"requirement":s["Requirement"],
                     "acceptance_criteria":s["Acceptance"],"component":a["Component_ID"],
                     "interfaces":split(a["Interface_IDs"]),"adrs":split(a["ADR_IDs"]),
                     "verification_strategy":a["Verification_Strategy"],"candidate":candidate,
                     "implementation_state":("CANDIDATE_LINK_PRESENT"
                                            if candidate and candidate.get("validated")
                                            else "DISCOVERY_ONLY" if candidate else "NOT ASSESSED"),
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
            "explicit_candidate_mapping": explicit_mapping_summary(rows),
            "workflow_resolution": workflow_resolution(rows, withdrawn),
            "discovery_only": discovery_only,
            "unresolved_design_references": unresolved_design,
            "rows":rows,"component_worklists":component_work,"interface_worklists":icds,
            "limitations":["candidate links are not a semantic review or a passed requirement",
              "unassessed means no reviewed link, not proof of absent implementation",
              "candidate source/test links describe partial implementation, not test execution or full acceptance",
              "clause assessment is independent of its parent",
              "non-Python design references are listed for separate reconciliation and are not source links",
              "a withdrawn workflow reference preserves where a check was defined; it is not a verification path at this revision",
              "review and actual evidence must be recorded by accountable reviewers"]}


def workflow_resolution(rows, withdrawn):
    """Report how every candidate workflow reference resolves at this revision."""
    links = Counter(row["candidate"]["workflow_state"] for row in rows if row["candidate"])
    refs = [row["candidate"]["additional_links"].get("workflow_test_refs", [])
            for row in rows if row["candidate"] and "additional_links" in row["candidate"]]
    return {"records_with_candidate": sum(links.values()),
            "links": dict(links),
            "workflow_test_refs": {
                "recorded": sum(len(ref) for ref in refs),
                "unresolvable": sum((row["candidate"] or {}).get("unresolvable_workflow_refs", 0)
                                    for row in rows)},
            "withdrawn_workflows": dict(sorted(withdrawn.items()))}


def explicit_mapping_summary(rows):
    """Distinguish explicit candidate records from other candidate references."""
    mapped = sorted(row["id"] for row in rows
                    if (row["candidate"] or {}).get("additional_links") is not None)
    mapped_ids = set(mapped)
    unmapped = sorted(row["id"] for row in rows if row["id"] not in mapped_ids)
    return {"mapped": len(mapped), "unmapped": len(unmapped),
            "unmapped_ids": unmapped, "acceptance": "NOT RUN"}


def output_directory(out):
    """Generated reports are build products; a controlled path is not an output."""
    build = (ROOT / "build").resolve()
    target = (out if out.is_absolute() else ROOT / out).resolve()
    if target == build or not target.is_relative_to(build):
        raise ValueError(f"{out}: generated reports must be written under build/")
    return target


def head_commit(root):
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()


def write_all(files):
    """Replace each payload only after every payload has been rendered."""
    staged = []
    for path, content in files:
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_bytes(content)
        staged.append((temporary, path))
    for temporary, path in staged:
        os.replace(temporary, path)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--execution",type=Path,help="Exact-revision unit execution report")
    args=parser.parse_args(argv)
    try:
        out=output_directory(args.out)
        existing=[name for name in OUTPUT_FILES if (out/name).exists()]
        if existing:
            print("REFUSED: would overwrite "+", ".join(existing)+"; write a new snapshot directory",file=sys.stderr)
            return 2
        commit=head_commit(ROOT)
        result=make(ROOT)
        withdrawn=set(result["workflow_resolution"]["withdrawn_workflows"])
        controlled=Path("docs/requirements/5.0.0")
        bidirectional=build_trace(
            result, read(ROOT, controlled/"needs.csv", "ID"),
            read(ROOT, controlled/"requirements.csv", "ID"),
            read(ROOT, controlled/"clauses.csv", "Clause_ID"),
            read(ROOT, controlled/"trace.csv", "Requirement_ID"),
            withdrawn=withdrawn,
        )
        # Derive a deeper ledger from the same authoritative inputs, with exact
        # tracked blob identities and separately scoped clause work items.
        from engineering.tooling.pipeline.assess_implementation import (
            ASSESSMENT_PATH,
            review_trees,
            reviewed_rows,
            tracked_blobs,
        )
        from engineering.tooling.pipeline.deep_obligation_trace import audit
        allocations={i["id"]: i["allocation"] for i in pack(ROOT)["requirements_and_clauses"]}
        blobs=tracked_blobs(ROOT)
        assessments=json.loads((ROOT/ASSESSMENT_PATH).read_text(encoding="utf-8"))
        reviews=reviewed_rows(result, assessments, blobs, review_trees(ROOT, assessments))
        completion=None
        if args.execution:
            from .reconcile_completion import reconcile
            completion=reconcile(result, json.loads(args.execution.read_text(encoding="utf-8")))
        trace=make_test_trace(result)
        deep=audit(bidirectional, allocations, blobs, reviews, completion, withdrawn=withdrawn)
        # One consistency check across the complete output set: every report must
        # describe the revision that was current when the run started.
        if result["source_commit"]!=commit or head_commit(ROOT)!=commit:
            raise ValueError("the repository revision changed while reports were generated")
        fields=["id","kind","parent_id","scope","gate","requirement","acceptance_criteria","component",
                "interfaces","adrs","verification_strategy","candidate","implementation_state",
                "verification_state","semantic_review","acceptance","review_finding","reviewer","actual_evidence"]
        buffer=io.StringIO(newline="")
        writer=csv.DictWriter(buffer,fieldnames=fields);writer.writeheader()
        for row in result["rows"]:
            writer.writerow({k:json.dumps(v,ensure_ascii=False,sort_keys=True) if isinstance(v,(dict,list)) else v for k,v in row.items()})
        payloads=[(out/"implementation-register.json",
                   json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True).encode("utf-8")),
                  (out/"requirement-test-trace.json",
                   json.dumps(trace,ensure_ascii=False,indent=2,sort_keys=True).encode("utf-8")),
                  (out/"bidirectional-trace.json",
                   json.dumps(bidirectional,ensure_ascii=False,indent=2,sort_keys=True).encode("utf-8")),
                  (out/"deep-obligation-trace.json",
                   json.dumps(deep,ensure_ascii=False,indent=2,sort_keys=True).encode("utf-8")),
                  (out/"implementation-register.csv",buffer.getvalue().encode("utf-8-sig"))]
        out.mkdir(parents=True,exist_ok=True)
        write_all(payloads)
        counts = Counter(row["kind"] for row in result["rows"])
        print(json.dumps({"requirements":counts["requirement"],"clauses":counts["clause"],
                          "components":len(result["component_worklists"]),
                          "interfaces":len(result["interface_worklists"]),
                          "summary":result["summary"],
                          "explicit_candidate_mapping":result["explicit_candidate_mapping"],
                          "workflow_resolution":result["workflow_resolution"],
                          "discovery_only":len(result["discovery_only"]),
                          "unresolved_design_references":len(result["unresolved_design_references"]),
                          "source_commit":commit,"accepted":0},sort_keys=True))
        return 0
    except (ValueError,OSError) as error:
        print(f"implementation register refused: {error}",file=sys.stderr)
        return 2

if __name__=="__main__":
    raise SystemExit(main())
