#!/usr/bin/env python
"""Apply adjudicated trace-link closures to candidate-implementation-links.json.

Review basis (ag1-cont wave, 2026-12-18):
 * 33 rescue proposals accepted after reading the obligation register text and the
   body of every linked test method.
 * ZARC-PL-014 rejected: tests/simulation/test_lockstep_native_campaign.py covers
   SIL Kit co-simulation lockstep, not processor lockstep/split-lock mode evidence.
 * ZARC-HOST-010 rejected: no broker principal-to-capability authorization fixture
   exists (the MQTT harness runs allow_anonymous true).
 * ZARC-ADOPT-041 / 041.1 rejected: tests/test_approval_vocabulary.py verifies approval
   state tokens, not terminology identity, controlled translations or locale review.
 * One explicit full-python-campaign discovery reference is added per native-review
   record so the workflow claim is machine-checkable, not asserted.
"""
import json
import subprocess
from pathlib import Path

P = Path("docs/design/engineering-services/candidate-implementation-links.json")
REF = "C:/workspace/estate-waves/ag1-trace"
NATIVE_REVIEW = ".github/workflows/native-review.yml"
DISCOVERY_JOB = "full-python-campaign"

ACCEPT = [
    "ZARC-ADOPT-004", "ZARC-ADOPT-006", "ZARC-ADOPT-020", "ZARC-ADOPT-024",
    "ZARC-ADOPT-025", "ZARC-ADOPT-026", "ZARC-ADOPT-030", "ZARC-ADOPT-030.1",
    "ZARC-ADOPT-032", "ZARC-ADOPT-037", "ZARC-ADOPT-039.1", "ZARC-ADOPT-040",
    "ZARC-ASR-001", "ZARC-ASR-003", "ZARC-ASR-005", "ZARC-ASR-011", "ZARC-ASR-027",
    "ZARC-GOV-002", "ZARC-GOV-002.1", "ZARC-HOST-011", "ZARC-HOST-012",
    "ZARC-OUT-011", "ZARC-R3-GV-05.1", "ZARC-R3-GV-06.1", "ZARC-RT-022",
    "ZARC-SAF-001", "ZARC-SEC-001.1", "ZARC-STD-004", "ZARC-STD-005", "ZARC-STD-012",
    "ZARC-STD-039", "ZARC-STD-064", "ZARC-TEC-010",
]
WORKFLOW_ONLY = ["ZARC-TEC-007", "ZARC-TEC-001.1"]

NOTE = (
    " Traceability mapping pass 2026-12-18: the cited workflow is the mapped CI home for"
    " the linked selectors; the native-review full-python-campaign job runs"
    " `python -m unittest discover -s tests -t .` over this repository, so each linked"
    " tests/ module is scheduled there. Discovery is a wiring statement, not an executed"
    " result, a skip outcome or an acceptance claim; physical validation and independent"
    " review remain separate obligations.")

ref_links = {l["requirement_id"]: l for l in json.loads(
    subprocess.run(["git", "-C", REF, "show", "f1d77f8f:" + P.as_posix()],
                   capture_output=True, text=True, encoding="utf-8").stdout)["links"]}

data = json.loads(P.read_text(encoding="utf-8"))
records = {l["requirement_id"]: l for l in data["links"]}
applied = []

for rid in ACCEPT + WORKFLOW_ONLY:
    prop, rec = ref_links[rid], records[rid]
    if prop.get("test_paths"):
        rec["test_paths"] = list(prop["test_paths"])
    if prop.get("unit_test_ids"):
        rec["unit_test_ids"] = list(prop["unit_test_ids"])
    rec["workflow"] = prop.get("workflow") or NATIVE_REVIEW
    rec["workflow_test_refs"] = list(prop.get("workflow_test_refs") or [])
    if "Traceability mapping pass 2026-12-18" not in rec["scope"]:
        rec["scope"] = rec["scope"].rstrip() + NOTE
    applied.append(rid)

added = 0
for rid in ACCEPT:
    rec = records[rid]
    if rec["workflow"] != NATIVE_REVIEW or rec["workflow_test_refs"]:
        continue
    for selector in rec.get("unit_test_ids") or []:
        method = selector.rsplit(".", 1)[-1]
        probe = "def " + method + "(self):"
        hit = next((tp for tp in rec["test_paths"]
                    if tp.startswith("tests/") and tp.endswith(".py")
                    and Path(tp).read_text(encoding="utf-8").count(probe) == 1), None)
        if hit:
            rec["workflow_test_refs"].append({
                "job": DISCOVERY_JOB, "test_path": hit, "selector": probe,
                "scope": "Scheduled by the full Python discovery campaign at this exact"
                         " revision; discovery is not an executed result."})
            added += 1
            break

P.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n",
             encoding="utf-8", newline="\n")
print("applied:", len(applied))
print("discovery refs added:", added)
zt = sorted(l["requirement_id"] for l in data["links"] if not l.get("test_paths"))
zw = sorted(l["requirement_id"] for l in data["links"] if not l.get("workflow"))
print("zero-test now:", len(zt))
print(" ", " ".join(zt))
print("zero-workflow now:", len(zw))
print(" ", " ".join(zw))
