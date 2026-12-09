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
import io
import os
import re
import subprocess
import sys
from collections import Counter, OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
BASE = ROOT / "docs" / "architecture" / "5.0.0"
REQ = ROOT / "docs" / "requirements" / "5.0.0" / "requirements.csv"
CLAUSES = ROOT / "docs" / "requirements" / "5.0.0" / "clauses.csv"
VERIFICATION = ROOT / "docs" / "requirements" / "5.0.0" / "trace.csv"
RULES = BASE / "traceability" / "allocation-rules.csv"
OUT = BASE / "traceability" / "requirements-traceability.csv"
CL_OUT = BASE / "traceability" / "clause-traceability.csv"
REPORT = BASE / "traceability" / "traceability-report.md"
DRY_RUN_OUT = Path("build") / "architecture-traceability"

REQUIREMENT_HEADER = (
    "ID", "Parent", "Scope", "Gate", "Owner", "Profile", "Applicability", "Claim_scope",
    "Requirement", "Acceptance", "Verification_method", "Stakeholder_needs", "Status", "Evidence",
)
CLAUSE_HEADER = ("Clause_ID", "Parent_ID", "Scope", "Requirement", "Acceptance")
RULE_HEADER = ("Rule_ID", "Priority", "Family", "Any_Keyword", "Capability_ID", "Subsystem",
               "Component_ID", "Interfaces", "ADRs", "Disposition", "Note")
CAPABILITY_HEADER = ("Capability_ID", "Name", "Description", "Owner_Subsystem", "Components",
                     "Primary_Requirements", "Gate_Profiles")
COMPONENT_HEADER = ("Component_ID", "Name", "Subsystem", "Type", "Responsibility",
                    "Capability_IDs", "Interface_IDs", "Applicable_Profiles", "Decision")
INTERFACE_HEADER = ("Interface_ID", "Name", "Provider", "Consumer", "Purpose", "Data_Content",
                    "Protocol_Binding", "Interaction_Pattern", "Timing", "Error_Behaviour",
                    "Security", "Compatibility", "Availability", "Verification", "Requirements",
                    "ICD_Ref")
VERIFICATION_HEADER = ("Requirement_ID", "Verification_ID", "Method", "Evidence")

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


def read_csv(path: Path, header: tuple[str, ...]) -> list[dict]:
    """Read a controlled register, refusing a header, row width or padding defect."""
    with path.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        fields = tuple(reader.fieldnames or ())
        if fields != header:
            raise ValueError(f"{path.name}: header {fields} does not match {header}")
        rows = list(reader)
    if not rows:
        raise ValueError(f"{path.name}: empty register")
    for row in rows:
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"{path.name}: row width differs from the header")
        if any(value != value.strip() for value in row.values()):
            raise ValueError(f"{path.name}: padded field value")
    return rows


def index(rows: list[dict], key: str, label: str) -> dict[str, dict]:
    """Index by controlled identity; a repeated identity would silently shadow a row."""
    result: dict[str, dict] = {}
    for row in rows:
        identifier = row[key]
        if not identifier:
            raise ValueError(f"{label}: empty identity")
        if identifier in result:
            raise ValueError(f"{label}: duplicate identity {identifier}")
        result[identifier] = row
    return result


def adr_files(adr: str) -> list[Path]:
    return sorted((BASE / "adr").glob(f"{adr}-*.md"))


def adr_error(adr: str) -> str | None:
    """An ADR identity must name exactly one controlled decision record."""
    matches = adr_files(adr)
    if not matches:
        return f"missing ADR {adr}"
    if len(matches) > 1:
        return f"ambiguous ADR {adr}: {', '.join(p.name for p in matches)}"
    return None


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


def allocation_identity(rule: dict) -> tuple:
    """What an allocation actually decides, for detecting order-dependent ties."""
    return (rule["Capability_ID"], rule["Subsystem"], rule["Component_ID"],
            rule["Interfaces"], rule["ADRs"], rule["Disposition"])


def choose_rule(rules: list[dict], req: dict) -> tuple[dict | None, list[dict]]:
    """Select by explicit precedence; return every rule sharing the highest one.

    CSV order must not decide an allocation: when two equally ranked rules
    disagree, the caller reports a conflict instead of taking the first row.
    """
    hits = [rule for rule in rules if matches(rule, req)]
    if not hits:
        return None, []
    best = max(int(rule["Priority"]) for rule in hits)
    return next(rule for rule in hits if int(rule["Priority"]) == best), [
        rule for rule in hits if int(rule["Priority"]) == best]


def conflicting(tied: list[dict]) -> bool:
    return len({allocation_identity(rule) for rule in tied}) > 1


def evidence_plan(req: dict) -> str:
    return f"Gate {req['Gate']}: {req['Verification_method']} evidence planned; acceptance NOT RUN."


def clause_view(clause: dict, parent: dict) -> dict:
    """Match a clause on its own obligation text, not on its parent's record."""
    return {"ID": clause["Clause_ID"], "Requirement": clause["Requirement"],
            "Profile": parent["Profile"], "Scope": clause["Scope"],
            "Gate": parent["Gate"], "Verification_method": parent["Verification_method"]}


def rule_errors(rule: dict, req_id: str, caps: set[str], comps: dict, ints: set[str]) -> list[str]:
    """Every controlled identity a rule names must exist exactly once."""
    errors = []
    if rule["Capability_ID"] not in caps:
        errors.append(f"{req_id}: unknown capability {rule['Capability_ID']}")
    component = rule["Component_ID"]
    if component != "-":
        if component not in comps:
            errors.append(f"{req_id}: unknown component {component}")
        elif comps[component]["Subsystem"] != rule["Subsystem"]:
            errors.append(f"{req_id}: subsystem mismatch {rule['Subsystem']} vs {component} "
                          f"({comps[component]['Subsystem']})")
    for interface in filter(None, (x.strip() for x in rule["Interfaces"].split(";"))):
        if interface != "-" and interface not in ints:
            errors.append(f"{req_id}: unknown interface {interface}")
    for adr in filter(None, (x.strip() for x in rule["ADRs"].split(";"))):
        if adr != "-":
            problem = adr_error(adr)
            if problem:
                errors.append(f"{req_id}: {problem}")
    return errors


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


def verification_states() -> Counter:
    """Execution state belongs to the controlled verification register, not to plans."""
    return Counter(row["Evidence"] for row in read_csv(VERIFICATION, VERIFICATION_HEADER))


def build() -> tuple[list[dict], list[dict], dict]:
    reqs = read_csv(REQ, REQUIREMENT_HEADER)
    clauses = read_csv(CLAUSES, CLAUSE_HEADER)
    rules = read_csv(RULES, RULE_HEADER)
    capabilities = read_csv(BASE / "capabilities.csv", CAPABILITY_HEADER)
    components = read_csv(BASE / "components.csv", COMPONENT_HEADER)
    interfaces = read_csv(BASE / "interfaces.csv", INTERFACE_HEADER)

    req_by_id = index(reqs, "ID", "requirements")
    index(clauses, "Clause_ID", "clauses")
    index(rules, "Rule_ID", "allocation rules")
    caps = set(index(capabilities, "Capability_ID", "capabilities"))
    comps = index(components, "Component_ID", "components")
    ints = set(index(interfaces, "Interface_ID", "interfaces"))

    errors: list[str] = []
    unallocated: list[str] = []
    rows: list[dict] = []
    used_rules: Counter = Counter()
    multi_match: list[dict] = []

    for req in reqs:
        rule, tied = choose_rule(rules, req)
        if rule is None:
            errors.append(f"UNALLOCATED: {req['ID']}")
            unallocated.append(req["ID"])
            continue
        if conflicting(tied):
            errors.append(f"{req['ID']}: equal-precedence rules disagree "
                          f"({', '.join(sorted(r['Rule_ID'] for r in tied))})")
            unallocated.append(req["ID"])
            continue
        if len(tied) > 1:
            multi_match.append({"id": req["ID"], "chosen": rule["Rule_ID"],
                                "also": sorted(r["Rule_ID"] for r in tied
                                               if r["Rule_ID"] != rule["Rule_ID"])})
        used_rules[rule["Rule_ID"]] += 1
        errors.extend(rule_errors(rule, req["ID"], caps, comps, ints))
        rows.append(allocate(req, rule))

    cl_rows: list[dict] = []
    clause_rules: Counter = Counter()
    clause_findings: list[dict] = []
    scope_findings: list[dict] = []
    for cl in clauses:
        parent = req_by_id.get(cl["Parent_ID"])
        if parent is None:
            errors.append(f"CLAUSE ORPHAN: {cl['Clause_ID']} parent {cl['Parent_ID']}")
            unallocated.append(cl["Clause_ID"])
            continue
        inherited, _ = choose_rule(rules, parent)
        own, own_tied = choose_rule(rules, clause_view(cl, parent))
        if inherited is None or own is None:
            errors.append(f"CLAUSE UNALLOCATED: {cl['Clause_ID']}")
            unallocated.append(cl["Clause_ID"])
            continue
        if conflicting(own_tied):
            errors.append(f"{cl['Clause_ID']}: equal-precedence rules disagree "
                          f"({', '.join(sorted(r['Rule_ID'] for r in own_tied))})")
            unallocated.append(cl["Clause_ID"])
            continue
        note = f"Inherits parent allocation {inherited['Rule_ID']}."
        if own["Rule_ID"] != inherited["Rule_ID"]:
            # The clause obligation does not select the parent's rule. Replacing
            # a reviewed allocation with another keyword match would not be an
            # independent selection, so the divergence is recorded for disposition.
            clause_findings.append({"id": cl["Clause_ID"], "own": own["Rule_ID"],
                                    "inherited": inherited["Rule_ID"]})
            note += f" Its own text selects {own['Rule_ID']}, requiring explicit confirmation."
        if cl["Scope"] != parent["Scope"]:
            scope_findings.append({"id": cl["Clause_ID"], "scope": cl["Scope"],
                                   "parent_scope": parent["Scope"]})
            note += (f" Clause scope {cl['Scope']} differs from parent scope {parent['Scope']}, "
                     "so the inherited verification strategy needs clause-level confirmation.")
        clause_rules[inherited["Rule_ID"]] += 1
        cl_rows.append(OrderedDict([
            ("Clause_ID", cl["Clause_ID"]),
            ("Parent_ID", cl["Parent_ID"]),
            ("Scope", cl["Scope"]),
            ("Capability_ID", inherited["Capability_ID"]),
            ("Subsystem", inherited["Subsystem"]),
            ("Component_ID", inherited["Component_ID"]),
            ("Interface_IDs", inherited["Interfaces"]),
            ("ADR_IDs", inherited["ADRs"]),
            ("Disposition", inherited["Disposition"]),
            ("Verification_Strategy", parent["Verification_method"]),
            ("Evidence_Plan", f"Scope {cl['Scope']}: clause evidence planned; parent gate {parent['Gate']} is contextual only; acceptance NOT RUN."),
            ("Review_Note", note),
        ]))

    capability_components = {c.strip() for row in capabilities
                             for c in row["Components"].split(";") if c.strip()}
    declared_interfaces = {i.strip() for row in components
                           for i in row["Interface_IDs"].split(";") if i.strip()}
    components_used = Counter(r["Component_ID"] for r in rows if r["Component_ID"] != "-")
    interfaces_used = Counter(i for r in rows for i in r["Interface_IDs"].split(";") if i != "-")
    stats = {
        "requirements": len(reqs),
        "clauses": len(clauses),
        "rows": len(rows),
        "clause_rows": len(cl_rows),
        "rules": len(rules),
        "used_rules": len(used_rules),
        "clause_rules": len(clause_rules),
        "by_disposition": Counter(r["Disposition"] for r in rows),
        "by_capability": Counter(r["Capability_ID"] for r in rows),
        "by_subsystem": Counter(r["Subsystem"] for r in rows),
        "by_scope": Counter(r["Scope"] for r in rows),
        "components_used": components_used,
        "interfaces_used": interfaces_used,
        "adrs_used": Counter(a for r in rows for a in r["ADR_IDs"].split(";") if a != "-"),
        "caps": caps,
        "comps": set(comps),
        "ints": ints,
        "unused_rules": sorted(set(r["Rule_ID"] for r in rules) - set(used_rules)),
        # Claims about retained components and interfaces are resolved against the
        # controlled registers instead of being asserted in the report text.
        "unused_component_claims": [(cid, cid in capability_components)
                                    for cid in sorted(set(comps) - set(components_used))],
        "unused_interface_claims": [(iid, iid in declared_interfaces)
                                    for iid in sorted(set(ints) - set(interfaces_used))],
        "multi_match": multi_match,
        "clause_findings": clause_findings,
        "scope_findings": scope_findings,
        "unallocated": unallocated,
        "verification": verification_states(),
        "errors": errors,
    }
    return rows, cl_rows, stats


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
        f"- Unallocated requirements/clauses: **{len(stats['unallocated'])}**"
        + (f" ({', '.join(stats['unallocated'])})" if stats["unallocated"] else ""),
        f"- Validation errors: **{len(stats['errors'])}**",
        f"- Allocation rules: {stats['rules']} (used by a requirement: {stats['used_rules']}; "
        f"by a clause: {stats['clause_rules']})",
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

    lines += [
        "",
        "## Allocation rule precedence",
        "",
        "A rule is selected by its declared priority. Rules sharing the highest priority are",
        "listed below; where they disagree the requirement is refused rather than decided by",
        "file order.",
        "",
    ]
    if stats["multi_match"]:
        lines += ["| Requirement | Selected rule | Equally ranked rule |", "| --- | --- | --- |"]
        for entry in stats["multi_match"]:
            lines.append(f"| {entry['id']} | {entry['chosen']} | {', '.join(entry['also'])} |")
        lines.append("")
        lines.append("Equal-precedence rules that disagree with the selection: "
                     f"{sum(1 for e in stats['errors'] if 'equal-precedence' in e)}. "
                     "No allocation in this report is decided by row order.")
    else:
        lines.append("No requirement has two equally ranked matching rules.")

    lines += [
        "",
        "## Clause allocation",
        "",
        "Each clause is matched against its own obligation text. The controlled clause register",
        "carries no component or verification-method column, so the parent allocation and the",
        "parent verification strategy remain the recorded values; a clause whose own text selects",
        "a different rule is listed here for accountable disposition instead of being switched",
        "to another keyword match.",
        "",
    ]
    if stats["clause_findings"]:
        lines += ["| Clause | Own text selects | Recorded (inherited) |", "| --- | --- | --- |"]
        lines += [f"| {e['id']} | {e['own']} | {e['inherited']} |" for e in stats["clause_findings"]]
    else:
        lines.append("Every clause's own text selects its parent's recorded rule.")
    lines += ["", "Clauses whose verification scope differs from the parent requirement:", ""]
    if stats["scope_findings"]:
        lines += ["| Clause | Clause scope | Parent scope |", "| --- | --- | --- |"]
        lines += [f"| {e['id']} | {e['scope']} | {e['parent_scope']} |"
                  for e in stats["scope_findings"]]
        lines += ["", "The clause register records no separate verification method, so the inherited",
                  "strategy is retained and flagged for clause-level confirmation."]
    else:
        lines.append("None: every clause shares its parent's scope.")

    unused_caps = sorted(stats["caps"] - set(stats["by_capability"]))
    lines += [
        "",
        "## Orphan and gap analysis",
        "",
        f"- Capabilities with no allocated requirement: {', '.join(unused_caps) if unused_caps else 'none'}",
        f"- Components with no allocated requirement: {', '.join(c for c, _ in stats['unused_component_claims']) or 'none'}",
        f"- Interfaces not referenced by any requirement: {', '.join(i for i, _ in stats['unused_interface_claims']) or 'none'}",
        f"- Allocation rules never matched: {', '.join(stats['unused_rules']) if stats['unused_rules'] else 'none'}",
        "",
        "Retention of a listed identity is supported only by what the registers record:",
        "",
    ]
    for identifier, claimed in stats["unused_component_claims"]:
        lines.append(f"- {identifier}: named in a capability's component list: "
                     f"{'yes' if claimed else 'no'}")
    for identifier, claimed in stats["unused_interface_claims"]:
        lines.append(f"- {identifier}: declared by a component: {'yes' if claimed else 'no'}")
    if not stats["unused_component_claims"] and not stats["unused_interface_claims"]:
        lines.append("- Nothing is retained without a requirement allocation.")

    states = stats["verification"]
    lines += [
        "",
        "## Duplicate and conflict checks",
        "",
        "- Duplicate requirement, clause, rule, component, interface and capability identities are",
        "  rejected before any row is written.",
        "- Register headers, row widths and padded values are validated on read.",
        "- Each ADR identity must resolve to exactly one decision record.",
        "- Equal-precedence rules that disagree are reported as errors, never resolved by order.",
        "- Conflicting or infeasible requirements are tracked separately in `../24-change-requests.md`.",
        "",
        "## Verification status",
        "",
        "This report describes plans only; it records no execution and no acceptance. The controlled",
        "`docs/requirements/5.0.0/trace.csv` states the execution evidence:",
        "",
    ]
    lines += [f"- `{key}`: {value} row(s)" for key, value in sorted(states.items())]
    lines += [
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


def csv_bytes(header: list[str], rows: list[dict]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=header, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def write_all(files: list[tuple[Path, bytes]]) -> None:
    """Render every payload first, then replace each file atomically.

    A failure while rendering leaves the controlled documents untouched; each
    replacement is atomic, so no reader sees a half-written table.
    """
    staged = []
    for path, content in files:
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_bytes(content)
        staged.append((temporary, path))
    for temporary, path in staged:
        os.replace(temporary, path)


def head_commit() -> str:
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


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

    # Inputs are read only after the revision they must match is established, and
    # the revision is re-checked before anything controlled is replaced.
    commit = None
    if args.apply:
        if not tracked_checkout_is_clean():
            print("REFUSED: --apply writes controlled documents only from a clean tracked checkout; "
                  "use the dry-run output under build/", file=sys.stderr)
            return 2
        commit = head_commit()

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
        if not tracked_checkout_is_clean() or head_commit() != commit:
            print("REFUSED: the checkout changed while the tables were generated", file=sys.stderr)
            return 2
        write_all([(OUT, csv_bytes(TRACE_HEADER, rows)),
                   (CL_OUT, csv_bytes(CL_HEADER, cl_rows)),
                   (report_path, report_text.encode("utf-8"))])
        print(f"Applied at {commit[:12]}: wrote {len(rows)} requirement rows and {len(cl_rows)} clause "
              f"rows to the controlled tables and the report to "
              f"{report_path.relative_to(ROOT).as_posix()}.")
        print("Disposition:", dict(sorted(stats["by_disposition"].items())))
        return 0

    out_dir.mkdir(parents=True, exist_ok=True)
    write_all([(out_dir / OUT.name, csv_bytes(TRACE_HEADER, rows)),
               (out_dir / CL_OUT.name, csv_bytes(CL_HEADER, cl_rows)),
               (report_path if args.report else out_dir / REPORT.name, report_text.encode("utf-8"))])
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
