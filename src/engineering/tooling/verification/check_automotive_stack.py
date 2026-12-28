# SPDX-License-Identifier: Apache-2.0
"""CLI over `engineering.platform.automotive_stack`, cross-read against the controlled registers.

Run:  python -m engineering oaif automotive_stack [--json] [--declaration PATH]

The review composes four legs that used to be reported apart: the pinned 6.0.0 contract documents,
the binding catalog rows, the zonal placement and the encode/decode ABI leg. This command runs that
review, then reads `docs/requirements/requirements.csv` and `docs/requirements/trace.csv` to show
what the composition does and does not carry for each cited requirement.

Exit 0 states one thing: the review is coherent (arithmetic, definite per-segment outcomes,
actionable refusals, replay agreement) and it claims nothing the registers do not carry. It is NOT
a qualification verdict. The stack is reported NOT_QUALIFIED, consumer cutover NOT_AUTHORIZED and
product acceptance NOT RUN, and the command fails a report that claims otherwise. This tool reads
the registers and never writes them; the controlled verification state stays as found.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
# Script route only: inside an installed wheel `REPO / "src"` names a directory that does not
# exist, and mutating the importer's sys.path at import time is forbidden by
# tests/test_tooling_catalog_reachability.py.
if not __package__ and str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from engineering.platform.automotive_binding import TARGETS as BUS_TARGETS  # noqa: E402
from engineering.platform.automotive_stack import (CLAUSES, REFERENCE_STACK,  # noqa: E402
                                                   REPORT, SCHEMA, render, review)

REQUIREMENTS = Path("docs/requirements/requirements.csv")
TRACE = Path("docs/requirements/trace.csv")
# The tokens the review is allowed to carry while no hardware run, no signed approval and no
# independent product acceptance exists. A report that leaves this set has gained a claim.
NOT_RUN_TOKENS = {"stack_qualified": "NOT_QUALIFIED", "projection_qualified": "NOT_QUALIFIED",
                  "consumer_cutover": "NOT_AUTHORIZED", "acceptance": "NOT RUN"}


def actionable(text: str) -> bool:
    """A refusal is actionable when it names a location and states a condition or consequence.

    Every refusal the reference stack emits passes, and this is what catches one being rewritten
    into a bare noun phrase -- the failure mode the actionable-refusal pattern exists to remove.
    """
    return ": " in text and ("expected " in text or ", so " in text)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def register_reading(ids: list[str]) -> dict[str, object]:
    """Each cited requirement as the controlled registers hold it, with nothing promoted."""
    requirements = {row["ID"]: row for row in read_csv(REPO / REQUIREMENTS)}
    trace = {row["Requirement_ID"]: row for row in read_csv(REPO / TRACE)}
    rows, gaps = [], []
    for identity in ids:
        requirement = requirements.get(identity)
        link = trace.get(identity)
        if requirement is None:
            gaps.append(f"{identity}: cited by the declaration but absent from {REQUIREMENTS}")
            continue
        if link is None:
            gaps.append(f"{identity}: {REQUIREMENTS} carries it but {TRACE} has no verification row")
            continue
        if link["Method"] != requirement["Verification_method"]:
            gaps.append(f"{TRACE} for {identity}: Method {link['Method']!r} does not equal "
                        f"{REQUIREMENTS} Verification_method {requirement['Verification_method']!r}; "
                        "expected the two registers to state one method")
        if not link["Verification_ID"].strip():
            gaps.append(f"{TRACE} for {identity}: Verification_ID is empty; expected the row's "
                        "verification identifier")
        rows.append({"id": identity, "status": requirement["Status"],
                     "gate": requirement["Gate"], "scope": requirement["Scope"],
                     "method": link["Method"], "verification_id": link["Verification_ID"],
                     "evidence": link["Evidence"]})
    return {"requirements_csv": str(REQUIREMENTS), "trace_csv": str(TRACE),
            "requirement_rows": len(requirements), "trace_rows": len(trace),
            "cited": len(ids), "reported": rows, "register_gaps": gaps,
            "evidence_not_run": sum(1 for row in rows if row["evidence"] == "NOT RUN"),
            "written": False}


def incoherence(report: dict[str, object], registers: dict[str, object]) -> list[str]:
    """Every way this report fails to be coherent, as sentences naming the field and the expectation."""
    problems = []
    if report.get("schema") != REPORT:
        problems.append(f"report.schema: {report.get('schema')!r}; expected {REPORT!r} as "
                        f"{SCHEMA} emits it")
    for key, token in NOT_RUN_TOKENS.items():
        if report.get(key) != token:
            problems.append(f"report.{key}: {report.get(key)!r}; expected {token!r}, because no "
                            "hardware run, signed approval or independent acceptance backs any "
                            "stronger claim")
    if report.get("granting"):
        problems.append(f"report.granting: {report['granting']!r}; expected an empty list, because "
                        "an offline composition grants nothing")
    coverage = report["coverage"]
    if coverage["claim"] != "DECLARED_ONLY" or coverage["supported"] or coverage["exercised"]:
        problems.append(f"report.coverage: {coverage['claim']!r} supported={coverage['supported']} "
                        f"exercised={coverage['exercised']}; expected DECLARED_ONLY with both false, "
                        "because nothing here runs on a controller")
    totals = report["totals"]
    segments = report["segments"]
    admitted = [row for row in segments if row["admitted"]]
    refused = [row for row in segments if not row["admitted"]]
    if totals["admitted"] + totals["refused"] != totals["segments"] or len(admitted) != totals["admitted"] \
            or len(refused) != totals["refused"]:
        problems.append(f"report.totals: admitted {totals['admitted']} + refused "
                        f"{totals['refused']} for {totals['segments']} segments; expected the parts "
                        "to equal the whole and to match the segment rows")
    if totals["frames"] != sum(1 for row in admitted if row["wire"]):
        problems.append(f"report.totals.frames: {totals['frames']}; expected the count of admitted "
                        "segments carrying a wire leg")
    if totals["octets"] != sum(row["wire"]["octets"] for row in admitted if row["wire"]):
        problems.append(f"report.totals.octets: {totals['octets']}; expected the sum of the admitted "
                        "segments' frame octets")
    if totals["placed_components"] != len(report["architecture"]["placements"]):
        problems.append(f"report.totals.placed_components: {totals['placed_components']}; expected "
                        "the placement row count the zonal leg returned")
    for row in segments:
        identity = row["segment_id"]
        lines = list(row["refusals"]) + list(row["projection_refusals"])
        if row["admitted"] and lines:
            problems.append(f"segments[{identity}].admitted: admitted while refusing "
                            f"{len(lines)} leg(s); expected refusal to force a segment unintegrated")
        if not row["admitted"] and not lines:
            problems.append(f"segments[{identity}].admitted: refused with no refusal text; expected "
                            "the reason the segment was refused")
        for line in lines:
            if not actionable(line):
                problems.append(f"segments[{identity}].refusals: {line!r}; expected a location and "
                                "the condition or consequence, in one sentence")
        if not row["admitted"] and row["wire"] and row["wire"]["round_trip"] is not None:
            problems.append(f"segments[{identity}].wire.round_trip: a refused segment still reports "
                            "an ABI round trip; expected None, so a refusal cannot be read as a pass")
    for line in report["refusals"]:
        if not actionable(line):
            problems.append(f"report.refusals: {line!r}; expected an aggregate line at least as "
                            "actionable as the segment text it came from")
    if len(report["refusals"]) != sum(len(row["refusals"]) + len(row["projection_refusals"])
                                      for row in segments):
        problems.append(f"report.refusals: {len(report['refusals'])} aggregate line(s); expected the "
                        "sum across the segments, so no refusal is lost in aggregation")
    replay = report["upstream_case_replay"]
    if sorted(replay) != sorted(BUS_TARGETS):
        problems.append(f"report.upstream_case_replay: targets {sorted(replay)}; expected "
                        f"{sorted(BUS_TARGETS)}, one entry per binding row")
    for target, result in sorted(replay.items()):
        if result["disagreements"]:
            problems.append(f"report.upstream_case_replay[{target}].disagreements: "
                            f"{result['disagreements']!r}; expected none, because a published case "
                            "this build cannot reproduce is a defect in this build")
        if not result["agreements"]:
            problems.append(f"report.upstream_case_replay[{target}].agreements: 0; expected the "
                            "published cases for that target to be replayed")
    modes = report["clause_modes"]
    if sorted(modes) != sorted(CLAUSES):
        problems.append(f"report.clause_modes: {sorted(modes)}; expected exactly "
                        f"{sorted(CLAUSES)}, as the pinned enforcement record names them")
    for clause, mode in sorted(modes.items()):
        if mode not in {"SEMANTIC", "MANUAL", "EXTERNAL"}:
            problems.append(f"report.clause_modes[{clause}]: {mode!r}; expected a mode the pinned "
                            "enforcement record uses")
    if registers["register_gaps"]:
        problems.extend(registers["register_gaps"])
    if len(registers["reported"]) != registers["cited"]:
        problems.append(f"{REQUIREMENTS}: {registers['cited']} requirement(s) cited, "
                        f"{len(registers['reported'])} reported; expected every citation to resolve "
                        "to a row in both registers")
    return problems


def from_file(path: Path) -> dict[str, object]:
    declaration = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(declaration, dict) or declaration.get("schema") != SCHEMA:
        raise SystemExit(f"{path}: not a {SCHEMA} declaration; expected a JSON object whose schema "
                         f"field is {SCHEMA!r}")
    return declaration


def text_lines(registers: dict[str, object]) -> list[str]:
    lines = ["", f"controlled registers (read, never written): {registers['requirements_csv']} "
                 f"({registers['requirement_rows']} rows), {registers['trace_csv']} "
                 f"({registers['trace_rows']} rows)"]
    for row in registers["reported"]:
        lines.append(f"  {row['id']}  gate {row['gate']}  scope {row['scope']}  status "
                     f"{row['status']}  method {row['method']}  verification {row['verification_id']}"
                     f"  evidence {row['evidence']}")
    lines.append(f"  {registers['evidence_not_run']} of {registers['cited']} cited requirement(s) "
                 "report Evidence NOT RUN")
    if registers["register_gaps"]:
        lines.append("  register gaps:")
        lines.extend(f"    {gap}" for gap in registers["register_gaps"])
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="print the report and register reading "
                        "as one JSON object")
    parser.add_argument("--declaration", type=Path, default=None,
                        help=f"a {SCHEMA} stack declaration to review instead of the reference stack")
    args = parser.parse_args(argv)
    declaration = from_file(args.declaration) if args.declaration else REFERENCE_STACK
    report = review(declaration)
    registers = register_reading(report["requirement_ids"])
    problems = incoherence(report, registers)
    if args.json:
        print(json.dumps({"report": report, "registers": registers, "coherence": {
            "status": "COHERENT" if not problems else "INCOHERENT", "problems": problems,
            "meaning": "the review is internally consistent and over-claims nothing; it is not a "
                       "qualification, an approval or a product acceptance"}},
            indent=2, sort_keys=True))
    else:
        print(render(report))
        print("\n".join(text_lines(registers)))
        print(f"coherence: {'COHERENT' if not problems else 'INCOHERENT'}")
        for problem in problems:
            print(f"  refuse: {problem}")
        print("exit 0 = coherent and over-claiming nothing; the stack stays NOT_QUALIFIED, "
              "cutover NOT_AUTHORIZED, acceptance NOT RUN")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
