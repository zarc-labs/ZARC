"""Generate unsigned independent review inputs from the controlled source registers."""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import subprocess
from pathlib import Path

from engineering.output_policy import checkout_root

ROOT = checkout_root(__file__)
REQ = Path("docs/requirements")
ARC = Path("docs/architecture")

# Controlled inventory constants (docs/requirements and docs/architecture).
# The register halves are read from the controlled register manifest so a register
# amendment updates every consumer from one edit.
def register_counts(root=None):
    """Authoritative register census from the controlled register manifest.json."""
    base = Path(root) if root else ROOT
    counts = json.loads((base / REQ / "manifest.json").read_text(encoding="utf-8"))["counts"]
    return counts["requirements"], counts["clauses"]


REGISTER_ROWS, CLAUSE_ROWS = register_counts()
_TOTAL_REQUIREMENTS = REGISTER_ROWS
_TOTAL_CLAUSES = CLAUSE_ROWS
_TOTAL_COMPONENTS = 30
_TOTAL_INTERFACES = 28
_TOTAL_DELIVERABLES = 30
_RISK_COUNT = 23
_CHANGE_REQUEST_COUNT = 17
_SELF_REVIEW_COUNT = 20


def committed_sources(root, revision):
    """Read the scoped source inventory and bytes from a single Git tree."""
    inventory = subprocess.check_output(
        ["git", "ls-tree", "-r", "-z", revision, "--", REQ.as_posix(), ARC.as_posix()], cwd=root)
    paths = {}
    for entry in inventory.split(b"\0")[:-1]:
        metadata, raw_path = entry.split(b"\t", 1)
        mode, kind, oid = metadata.split()
        path = Path(raw_path.decode("utf-8"))
        if mode not in (b"100644", b"100755") or kind != b"blob" or path in paths:
            raise ValueError(f"invalid controlled source entry: {path}")
        paths[path] = oid
    if not paths:
        raise ValueError("empty controlled source inventory")
    oids = sorted(set(paths.values()))
    batch = subprocess.check_output(
        ["git", "cat-file", "--batch"], cwd=root, input=b"".join(oid + b"\n" for oid in oids))
    stream = io.BytesIO(batch)
    contents = {}
    for oid in oids:
        header = stream.readline().split()
        if len(header) != 3 or header[:2] != [oid, b"blob"]:
            raise ValueError("invalid controlled source blob")
        size = int(header[2])
        content = stream.read(size)
        if size < 0 or len(content) != size or stream.read(1) != b"\n":
            raise ValueError("incomplete controlled source blob")
        contents[oid] = content
    return {path: contents[oid] for path, oid in paths.items()}


def read(root, rel, key, *, sources=None):
    raw = (root / rel).read_bytes() if sources is None else sources[rel]
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    fields = reader.fieldnames or []
    if key not in fields or len(fields) != len(set(fields)) or any(not name.strip() for name in fields):
        raise ValueError(f"invalid controlled table header: {rel}")
    result = {}
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"invalid controlled table row width: {rel}")
        identifier = row[key]
        if not identifier or identifier != identifier.strip() or identifier in result:
            raise ValueError(f"duplicate or empty identifier: {rel}")
        result[identifier] = row
    if not result:
        raise ValueError(f"empty controlled table: {rel}")
    return result


def pack(root):
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("invalid review source revision")
    sources = committed_sources(root, revision)
    requirements = read(root, REQ / "requirements.csv", "ID", sources=sources)
    clauses = read(root, REQ / "clauses.csv", "Clause_ID", sources=sources)
    trace = read(root, ARC / "traceability/requirements-traceability.csv", "Requirement_ID", sources=sources)
    clause_trace = read(root, ARC / "traceability/clause-traceability.csv", "Clause_ID", sources=sources)
    if len(requirements)!=_TOTAL_REQUIREMENTS or len(clauses)!=_TOTAL_CLAUSES or set(requirements)!=set(trace) or set(clauses)!=set(clause_trace):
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
    readme=sources[ARC / "README.md"].decode("utf-8")
    deliverables=re.findall(r"^\| (ARC-\d{3}) \| ([^|]+) \| (.+?) \| Draft \|$",readme,re.M)
    if len(deliverables)!=_TOTAL_DELIVERABLES or {r[0] for r in deliverables}!={f"ARC-{i:03d}" for i in range(1, _TOTAL_DELIVERABLES + 1)}:
        raise ValueError("deliverable register incomplete")
    docs=[{"id":i,"title":t.strip(),"artifact_links":links,"state":"NOT REVIEWED",
           "reviewer":"","finding_id":"","rationale":""} for i,t,links in deliverables]
    sections={"ADR":(ARC/"adr","ADR-*.md"),"views":(ARC/"views","*.mmd")}
    registers = {
        key: [{"path": path.as_posix(), "sha256": hashlib.sha256(sources[path]).hexdigest(),
               "state": "NOT REVIEWED"}
              for path in sorted(sources) if path.parent == directory and path.match(pattern)]
        for key, (directory, pattern) in sections.items()
    }
    for key,file,pattern,expected in [
        ("risks","23-risks.md",r"RISK-\d{3}",_RISK_COUNT),
        ("change_requests","24-change-requests.md",r"CR-\d{3}",_CHANGE_REQUEST_COUNT),
        ("self_review_findings","review-record.md",r"RF-\d{3}",_SELF_REVIEW_COUNT),
    ]:
        raw = sources[ARC / file].decode("utf-8")
        ids = sorted(re.findall(r"^\| (" + pattern + r") \|", raw, re.M))
        if len(ids) != expected or len(set(ids)) != expected:
            raise ValueError(f"unexpected {key} register coverage: {len(ids)}")
        registers[key]=[{"id":i,"source":(ARC/file).as_posix(),"state":"NOT REVIEWED","disposition":""} for i in ids]
    manifest = sources[REQ / "manifest.json"]
    baseline_doc = json.loads(sources[ARC / "baseline.json"])
    architecture = baseline_doc["architecture_baseline"]
    requirements_baseline = baseline_doc["requirements_baseline"]
    return {"schema":"zarc.independent-review-input/1",
            "source_commit":revision,
            "requirements_revision":json.loads(manifest)["baseline"],
            "requirements_manifest_sha256":hashlib.sha256(manifest).hexdigest(),
            "previous_requirements_commit":requirements_baseline["previous_tag_commit"],
            "architecture":architecture,"acceptance":"NOT RUN","approval":"NOT RECORDED",
            "reviewer":{"name":"","organization":"","competence":"","independence_declaration":"",
                        "conflicts":"","date":"","decision":"NOT RECORDED"},
            "source_sha256":{path.as_posix(): hashlib.sha256(raw).hexdigest() for path, raw in sources.items()},"requirements_and_clauses":items,"deliverables":docs,"registers":registers,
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
