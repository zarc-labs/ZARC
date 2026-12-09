#!/usr/bin/env python3
"""Generate and check architecture traceability for the ZARC 5.0.0 register.

The generator never changes requirement content. It applies reviewed allocation
rules to every requirement and clause and writes deterministic CSV/report files.
The controlled tables are written only with an explicit --apply from a clean tracked
checkout; the default run is a dry run that writes the same artefacts under build/.
"""

from __future__ import annotations

import argparse
import csv
import re
import subprocess
import sys
from collections import Counter, OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
BASE = ROOT / "docs" / "architecture" / "5.0.0"
REQ = ROOT / "docs" / "requirements" / "5.0.0" / "requirements.csv"
CLAUSES = ROOT / "docs" / "requirements" / "5.0.0" / "clauses.csv"
RULES = BASE / "traceability" / "allocation-rules.csv"
OUT = BASE / "traceability" / "requirements-traceability.csv"
CL_OUT = BASE / "traceability" / "clause-traceability.csv"
REPORT = BASE / "traceability" / "traceability-report.md"
DRY_RUN_OUT = Path("build") / "architecture-traceability"

TRACE_HEADER = [
    "Requirement_ID", "Scope", "Gate", "Profile", "Capability_ID", "Subsystem",
    "Component_ID", "Interface_IDs", "ADR_IDs", "Disposition",
    "Verification_Strategy", "Evidence_Plan", "Review_Note",
]
CL_HEADER = [
    "Clause_ID", "Parent_ID", "Scope", "Capability_ID", "Subsystem", "Component_ID",
    "Interface_IDs", "ADR_IDs", "Disposition", "Verification_Strategy",
    "Evidence_Plan", "Review_Note",
]


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def load_ids(path: Path, key: str) -> set[str]:
    return {row[key] for row in read_csv(path)}


def adr_exists(adr: str) -> bool:
    return any((BASE / "adr").glob(f"{adr}-*.md"))


def matches(rule: dict, req: dict) -> bool:
    rid = req["ID"]
    family = rule["Family"]
    if not (rid == family or rid.startswith(family + "-")):
        return False
    kws = [k.strip().lower() for k in rule["Any_Keyword"].split(";") if k.strip()]
    if not kws:
        return True
    text = req["Requirement"].lower()
    for kw in kws:
        if kw.startswith("profile:"):
            if kw[len("profile:"):].replace(" ", "") in req["Profile"].lower().replace(" ", ""):
                return True
        elif len(kw) <= 3 and kw.isalnum():
            if re.search(rf"\b{re.escape(kw)}\b", text):
                return True
        elif kw in text:
            return True
    return False


def choose_rule(rules: list[dict], req: dict) -> dict | None:
    best = None
    for order, rule in enumerate(rules):
        if matches(rule, req):
            key = (-int(rule["Priority"]), order)
            if best is None or key < best[0]:
                best = (key, rule)
    return best[1] if best else None


def evidence_plan(req: dict) -> str:
    return f"Gate {req['Gate']}: {req['Verification_method']} evidence planned; acceptance NOT RUN."


def allocate(req: dict, rule: dict) -> dict:
    return OrderedDict([
        ("Requirement_ID", req["ID"]),
        ("Scope", req["Scope"]),
        ("Gate", req["Gate"]),
        ("Profile", req["Profile"]),
        ("Capability_ID", rule["Capability_ID"]),
        ("Subsystem", rule["Subsystem"]),
        ("Component_ID", rule["Component_ID"]),
        ("Interface_IDs", rule["Interfaces"]),
        ("ADR_IDs", rule["ADRs"]),
        ("Disposition", rule["Disposition"]),
        ("Verification_Strategy", req["Verification_method"]),
        ("Evidence_Plan", evidence_plan(req)),
        ("Review_Note", f"{rule['Note']} (rule {rule['Rule_ID']})"),
    ])


def build() -> tuple[list[dict], list[dict], dict]:
    reqs = read_csv(REQ)
    clauses = read_csv(CLAUSES)
    rules = read_csv(RULES)
    caps = load_ids(BASE / "capabilities.csv", "Capability_ID")
    comps = {r["Component_ID"]: r for r in read_csv(BASE / "components.csv")}
    ints = load_ids(BASE / "interfaces.csv", "Interface_ID")

    errors: list[str] = []
    rows: list[dict] = []
    used_rules: Counter = Counter()
    req_by_id = {r["ID"]: r for r in reqs}

    for req in reqs:
        rule = choose_rule(rules, req)
        if rule is None:
            errors.append(f"UNALLOCATED: {req['ID']}")
            continue
        used_rules[rule["Rule_ID"]] += 1
        if rule["Capability_ID"] not in caps:
            errors.append(f"{req['ID']}: unknown capability {rule['Capability_ID']}")
        comp = rule["Component_ID"]
        if comp != "-":
            if comp not in comps:
                errors.append(f"{req['ID']}: unknown component {comp}")
            elif comps[comp]["Subsystem"] != rule["Subsystem"]:
                errors.append(
                    f"{req['ID']}: subsystem mismatch {rule['Subsystem']} vs {comp} ({comps[comp]['Subsystem']})"
                )
        for iid in filter(None, (x.strip() for x in rule["Interfaces"].split(";"))):
            if iid != "-" and iid not in ints:
                errors.append(f"{req['ID']}: unknown interface {iid}")
        for adr in filter(None, (x.strip() for x in rule["ADRs"].split(";"))):
            if adr != "-" and not adr_exists(adr):
                errors.append(f"{req['ID']}: missing ADR {adr}")
        rows.append(allocate(req, rule))

    cl_rows: list[dict] = []
    for cl in clauses:
        parent = req_by_id.get(cl["Parent_ID"])
        if parent is None:
            errors.append(f"CLAUSE ORPHAN: {cl['Clause_ID']} parent {cl['Parent_ID']}")
            continue
        rule = choose_rule(rules, parent)
        if rule is None:
            errors.append(f"CLAUSE UNALLOCATED: {cl['Clause_ID']}")
            continue
        cl_rows.append(OrderedDict([
            ("Clause_ID", cl["Clause_ID"]),
            ("Parent_ID", cl["Parent_ID"]),
            ("Scope", cl["Scope"]),
            ("Capability_ID", rule["Capability_ID"]),
            ("Subsystem", rule["Subsystem"]),
            ("Component_ID", rule["Component_ID"]),
            ("Interface_IDs", rule["Interfaces"]),
            ("ADR_IDs", rule["ADRs"]),
            ("Disposition", rule["Disposition"]),
            ("Verification_Strategy", parent["Verification_method"]),
            ("Evidence_Plan", f"Scope {cl['Scope']}: clause evidence planned; parent gate {parent['Gate']} is contextual only; acceptance NOT RUN."),
            ("Review_Note", f"Inherits parent allocation {rule['Rule_ID']}."),
        ]))

    stats = {
        "requirements": len(reqs),
        "clauses": len(clauses),
        "rows": len(rows),
        "clause_rows": len(cl_rows),
        "rules": len(rules),
        "used_rules": len(used_rules),
        "by_disposition": Counter(r["Disposition"] for r in rows),
        "by_capability": Counter(r["Capability_ID"] for r in rows),
        "by_subsystem": Counter(r["Subsystem"] for r in rows),
        "by_scope": Counter(r["Scope"] for r in rows),
        "components_used": Counter(r["Component_ID"] for r in rows if r["Component_ID"] != "-"),
        "interfaces_used": Counter(
            i for r in rows for i in r["Interface_IDs"].split(";") if i != "-"
        ),
        "adrs_used": Counter(a for r in rows for a in r["ADR_IDs"].split(";") if a != "-"),
        "caps": caps,
        "comps": set(comps),
        "ints": ints,
        "adrs": {a for a in (r["ADRs"] for r in rules) for a in a.split(";") if a != "-"},
        "unused_rules": sorted(set(r["Rule_ID"] for r in rules) - set(used_rules)),
        "errors": errors,
    }
    return rows, cl_rows, stats


def write_csv(path: Path, header: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=header, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def write_text(path: Path, text: str) -> None:
    """Keep generated text LF-only on every host; text mode would emit CRLF on Windows."""
    path.write_bytes(text.encode("utf-8"))


def tracked_checkout_is_clean() -> bool:
    result = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"],
                            cwd=ROOT, capture_output=True, text=True, check=True)
    if result.returncode != 0:
        raise RuntimeError("git status exited " + str(result.returncode))
    return not result.stdout.strip()


def render_report(stats: dict) -> str:
    lines = [
        "# Traceability analysis report",
        "",
        "Generated by `src/engineering/tooling/architecture/gen_architecture_traceability.py` from the active register and",
        "`allocation-rules.csv`. Do not edit by hand.",
        "",
        "## Completeness",
        "",
        f"- Requirements in active register: **{stats['requirements']}**",
        f"- Requirements allocated: **{stats['rows']}**",
        f"- Clauses in active register: **{stats['clauses']}**",
        f"- Clauses allocated: **{stats['clause_rows']}**",
        f"- Unallocated requirements/clauses: **{len(stats['errors'])}**",
        f"- Allocation rules: {stats['rules']} (used: {stats['used_rules']})",
        "",
        "## Disposition distribution",
        "",
        "| Disposition | Requirements |",
        "| --- | --- |",
    ]
    for key, value in sorted(stats["by_disposition"].items()):
        lines.append(f"| {key} | {value} |")
    lines += ["", "## Allocation by capability", "", "| Capability | Requirements |", "| --- | --- |"]
    for key, value in sorted(stats["by_capability"].items()):
        lines.append(f"| {key} | {value} |")
    lines += ["", "## Allocation by subsystem", "", "| Subsystem | Requirements |", "| --- | --- |"]
    for key, value in sorted(stats["by_subsystem"].items()):
        lines.append(f"| {key} | {value} |")
    lines += ["", "## Allocation by scope", "", "| Scope | Requirements |", "| --- | --- |"]
    for key, value in sorted(stats["by_scope"].items()):
        lines.append(f"| {key} | {value} |")

    unused_caps = sorted(stats["caps"] - set(stats["by_capability"]))
    unused_comps = sorted(stats["comps"] - set(stats["components_used"]))
    unused_ints = sorted(stats["ints"] - set(stats["interfaces_used"]))
    lines += [
        "",
        "## Orphan and gap analysis",
        "",
        f"- Capabilities with no allocated requirement: {', '.join(unused_caps) if unused_caps else 'none'}",
        f"- Components with no allocated requirement: {', '.join(unused_comps) if unused_comps else 'none'}",
        f"- Interfaces not referenced by any requirement: {', '.join(unused_ints) if unused_ints else 'none'}",
        f"- Allocation rules never matched: {', '.join(stats['unused_rules']) if stats['unused_rules'] else 'none'}",
        "",
        "Interfaces and components with no direct requirement are still used by capabilities;",
        "they are listed rather than hidden. An interface with no requirement and no capability use",
        "would be removed during review.",
        "",
        "## Duplicate and conflict checks",
        "",
        "- Each requirement has exactly one row; duplicate requirement IDs are rejected by the validator.",
        "- Component/subsystem mismatches are rejected at generation time.",
        "- Conflicting or infeasible requirements are tracked separately in `../24-change-requests.md`.",
        "",
        "## Verification status",
        "",
        "All rows plan evidence; **none** of them contains an acceptance result. The controlled `trace.csv`",
        "remains authoritative for verification state, where every row is `NOT RUN`.",
        "",
        "## Errors",
        "",
    ]
    if stats["errors"]:
        lines += [f"- {e}" for e in stats["errors"]]
    else:
        lines.append("- None.")
    lines.append("")
    return "\n".join(lines)


def check_generated(expected, report_path: Path, report_text: str) -> list[str]:
    """Reject missing or stale generated tables, headers and summary report."""
    changed = []
    for path, header, data in expected:
        if not path.is_file():
            changed.append(str(path))
            continue
        with path.open(encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            current = list(reader)
        if reader.fieldnames != header or current != [dict(row) for row in data]:
            changed.append(str(path))
    if not report_path.is_file() or report_path.read_text(encoding="utf-8") != report_text:
        changed.append(str(report_path))
    return changed


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="fail if generated files differ; writes nothing")
    ap.add_argument("--report", type=Path, metavar="PATH",
                    help="render the analysis report to PATH (under build/) instead of the controlled report")
    ap.add_argument("--out", type=Path, default=DRY_RUN_OUT,
                    help="dry-run artefact directory, under build/ (default: build/architecture-traceability)")
    ap.add_argument("--apply", action="store_true",
                    help="write the controlled traceability tables and report; requires a clean tracked checkout")
    args = ap.parse_args(argv)
    if args.check and (args.apply or args.report):
        ap.error("--check is read-only; it accepts neither --apply nor --report")
    report_path = (ROOT / args.report).resolve() if args.report else REPORT
    out_dir = (ROOT / args.out).resolve()
    build_root = (ROOT / "build").resolve()
    if args.report and not report_path.is_relative_to(build_root):
        ap.error("--report must write under build/; the controlled report needs --apply")
    if not out_dir.is_relative_to(build_root):
        ap.error("--out must be under build/")

    rows, cl_rows, stats = build()
    if stats["errors"]:
        for e in stats["errors"]:
            print("ERROR:", e, file=sys.stderr)
        return 1
    report_text = render_report(stats)

    if args.check:
        expected = [(OUT, TRACE_HEADER, rows), (CL_OUT, CL_HEADER, cl_rows)]
        changed = check_generated(expected, REPORT, report_text)
        if changed:
            print("OUT OF DATE:", ", ".join(changed), file=sys.stderr)
            return 1
        print(f"PASS: {len(rows)} requirements, {len(cl_rows)} clauses allocated; traceability is current.")
        return 0

    if args.apply:
        if not tracked_checkout_is_clean():
            print("REFUSED: --apply writes controlled documents only from a clean tracked checkout; "
                  "use the dry-run output under build/", file=sys.stderr)
            return 2
        write_csv(OUT, TRACE_HEADER, rows)
        write_csv(CL_OUT, CL_HEADER, cl_rows)
        write_text(report_path, report_text)
        print(f"Applied: wrote {len(rows)} requirement rows and {len(cl_rows)} clause rows to the "
              f"controlled tables and the report to {report_path.relative_to(ROOT).as_posix()}.")
        print("Disposition:", dict(sorted(stats["by_disposition"].items())))
        return 0

    out_dir.mkdir(parents=True, exist_ok=True)
    write_csv(out_dir / OUT.name, TRACE_HEADER, rows)
    write_csv(out_dir / CL_OUT.name, CL_HEADER, cl_rows)
    write_text(report_path if args.report else out_dir / REPORT.name, report_text)
    stale = check_generated([(OUT, TRACE_HEADER, rows), (CL_OUT, CL_HEADER, cl_rows)], REPORT, report_text)
    print(f"Dry run: wrote {len(rows)} requirement rows and {len(cl_rows)} clause rows under "
          f"{out_dir.relative_to(ROOT).as_posix()}; controlled documents not modified.")
    print("Controlled files differing from this output: "
          + (", ".join(Path(path).relative_to(ROOT).as_posix() for path in stale) if stale else "none"))
    if stale:
        print("Re-run with --apply from a clean tracked checkout to update the controlled tables.")
    print("Disposition:", dict(sorted(stats["by_disposition"].items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
