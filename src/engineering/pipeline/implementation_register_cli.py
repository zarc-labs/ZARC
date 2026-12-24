"""Export the implementation register and derived trace reports."""
# SPDX-License-Identifier: Apache-2.0
import argparse
from collections import Counter
import csv
import json
from pathlib import Path

from .generate_independent_review_pack import ROOT, pack
from .generate_implementation_register import make, make_bidirectional_trace, make_test_trace
from .reconcile_completion import reconcile
from ..tooling.pipeline.assess_implementation import (
    ASSESSMENT_PATH, rename_lineage_resolver, review_trees, reviewed_rows, tracked_blobs,
)
from ..tooling.pipeline.deep_obligation_trace import audit


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--execution",type=Path,help="Exact-revision unit execution report")
    args=parser.parse_args()
    result=make(ROOT)
    out = args.out.resolve()
    if not out.is_relative_to((ROOT / "build").resolve()):
        parser.error("output must be under build/")
    args.out = out
    args.out.mkdir(parents=True,exist_ok=False)
    (args.out/"implementation-register.json").write_text(json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    trace = make_test_trace(result)
    (args.out / "requirement-test-trace.json").write_text(
        json.dumps(trace, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    bidirectional = make_bidirectional_trace(ROOT, result)
    (args.out / "bidirectional-trace.json").write_text(
        json.dumps(bidirectional, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    # Derive a deeper ledger from the same authoritative inputs, with exact
    # tracked blob identities and separately scoped clause work items.
    allocations = {i["id"]: i["allocation"] for i in pack(ROOT)["requirements_and_clauses"]}
    blobs = tracked_blobs(ROOT)
    document = json.loads((ROOT / ASSESSMENT_PATH).read_text(encoding="utf-8"))
    reviews = reviewed_rows(result, document, blobs, review_trees(ROOT, document),
                            lineage=rename_lineage_resolver(ROOT))
    completion = None
    if args.execution:
        completion = reconcile(result, json.loads(args.execution.read_text(encoding="utf-8")))
    deep = audit(bidirectional, allocations, blobs, reviews, completion)
    (args.out / "deep-obligation-trace.json").write_text(
        json.dumps(deep, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    fields=["id","kind","parent_id","scope","gate","requirement","acceptance_criteria","component",
            "interfaces","adrs","verification_strategy","candidate","implementation_state",
            "verification_state","semantic_review","acceptance","review_finding","reviewer","actual_evidence"]
    with (args.out/"implementation-register.csv").open("w",encoding="utf-8-sig",newline="") as out:
        writer=csv.DictWriter(out,fieldnames=fields);writer.writeheader()
        for row in result["rows"]:
            writer.writerow({k:json.dumps(v,ensure_ascii=False,sort_keys=True) if isinstance(v,(dict,list)) else v for k,v in row.items()})
    counts = Counter(row["kind"] for row in result["rows"])
    print(json.dumps({"requirements":counts["requirement"],"clauses":counts["clause"],
                      "components":len(result["component_worklists"]),
                      "interfaces":len(result["interface_worklists"]),
                      "summary":result["summary"],
                      "explicit_candidate_mapping":result["explicit_candidate_mapping"],
                      "accepted":0},sort_keys=True))

if __name__=="__main__":
    main()
