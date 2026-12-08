# SPDX-License-Identifier: MIT
"""Offline streaming CLI; inputs must be acquired and approved externally."""
import argparse
import json
from pathlib import Path
import sys

from engineering.platform.physical_campaign import assessment
from engineering.platform.physical_approval import verify_plan_decision
from engineering.platform.independent_timing_capture import reconcile_edges
from engineering.platform.physical_artifacts import (
    verify_supporting_items, PLAN_ARTIFACTS, EVIDENCE_ITEMS, unique_object)
from engineering.services.trust import read_exact, MAX_RECORD, MAX_KEY, SIGNATURE_BYTES


def read_json(path):
    with path.open(encoding="utf-8") as stream:
        return json.load(stream, object_pairs_hook=unique_object)


def timing_rows(path):
    with path.open(encoding="ascii", newline="") as stream:
        for line in stream:
            fields = line.rstrip("\n").split(",")
            if len(fields) != 3 or any(not f.isascii() or not f.isdecimal() or len(f)>19 for f in fields):
                raise ValueError("invalid canonical timing row")
            values = tuple(int(f) for f in fields)
            if line != ",".join(str(v) for v in values) + "\n":
                raise ValueError("noncanonical timing row")
            yield values


def indicator_rows(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line, object_pairs_hook=unique_object)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--timing", type=Path, required=True)
    parser.add_argument("--instrument-edges", type=Path, required=True)
    parser.add_argument("--indicators", type=Path, required=True)
    parser.add_argument("--memory-trace", type=Path, required=True)
    parser.add_argument("--queue-trace", type=Path, required=True)
    for name in PLAN_ARTIFACTS + EVIDENCE_ITEMS:
        parser.add_argument("--"+name.replace("_", "-"), type=Path, required=True)
    parser.add_argument("--decision", type=Path, required=True)
    parser.add_argument("--signature", type=Path, required=True)
    parser.add_argument("--public-key", type=Path, required=True)
    parser.add_argument("--trusted-key-sha256", required=True)
    parser.add_argument("--principal", required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    try:
        plan = read_json(args.plan)
        approval = verify_plan_decision(plan, read_exact(args.decision, MAX_RECORD),
                                        read_exact(args.signature, SIGNATURE_BYTES),
                                        read_exact(args.public_key, MAX_KEY),
                                        trusted_key_sha256=args.trusted_key_sha256)
        evidence = read_json(args.evidence)
        artifacts = verify_supporting_items(plan, evidence, {name: getattr(args, name)
                                      for name in PLAN_ARTIFACTS + EVIDENCE_ITEMS})
        independent_rows = reconcile_edges(args.instrument_edges, timing_rows(args.timing),
                                           start=evidence["start_ns"], stop=evidence["stop_ns"],
                                           expected_sha256=evidence["instrument_edges_sha256"])
        report = assessment(plan, evidence, independent_rows,
                            reviewed_plan_sha256=approval["plan_sha256"], principal=args.principal,
                            indicator_rows=indicator_rows(args.indicators),
                            memory_rows=indicator_rows(args.memory_trace),
                            queue_rows=indicator_rows(args.queue_trace))
        report["plan_approval"] = approval
        report["supporting_artifacts"] = artifacts
        if artifacts["response_time_analysis"]["result"] != "PASS":
            report["results"]["RT-010"]["result"] = "HOLD"
        with args.report.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(f"campaign assessment refused: {exc}", file=sys.stderr)
        return 2
    # Candidate arithmetic only; an inventory review always remains open.
    return 1 if any(row["result"] == "HOLD" for row in report["results"].values()) else 0


if __name__ == "__main__":
    sys.exit(main())
