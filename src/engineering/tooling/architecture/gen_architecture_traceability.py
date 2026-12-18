#!/usr/bin/env python3
"""Generate and check architecture traceability for the ZARC 5.0.0 register.

The generator never changes requirement content. It applies reviewed allocation
rules to every requirement and clause and writes deterministic CSV/report files.
Each row records which rule won and whether that rule matched a keyword or was a
blanket family catch-all, so allocation provenance is visible without re-deriving
it. The controlled tables are written only with an explicit --apply from a clean
tracked checkout; the default run is a dry run that writes the same artefacts
under build/.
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
VERIFICATION = ROOT / "docs" / "requirements" / "5.0.0" / "trace.csv"
RULES = BASE / "traceability" / "allocation-rules.csv"
OUT = BASE / "traceability" / "requirements-traceability.csv"
CL_OUT = BASE / "traceability" / "clause-traceability.csv"
REPORT = BASE / "traceability" / "traceability-report.md"
ALLOCATION_REVIEWS = BASE / "review" / "allocation-review.csv"
DRY_RUN_OUT = Path("build") / "architecture-traceability"

# How a winning rule earned the allocation. A rule with an empty Any_Keyword
# matches its whole family, so it decides by identity prefix and nothing else.
SEMANTIC_KEYWORD = "SEMANTIC_KEYWORD"
BLANKET_DEFAULT = "BLANKET_DEFAULT"

INPUT_HEADERS = {
    "requirements.csv": ("ID", "Parent", "Scope", "Gate", "Owner", "Profile",
                         "Applicability", "Claim_scope", "Requirement", "Acceptance",
                         "Verification_method", "Stakeholder_needs", "Status", "Evidence"),
    "clauses.csv": ("Clause_ID", "Parent_ID", "Scope", "Requirement", "Acceptance"),
    "trace.csv": ("Requirement_ID", "Verification_ID", "Method", "Evidence"),
    "allocation-rules.csv": ("Rule_ID", "Priority", "Family", "Any_Keyword",
                             "Capability_ID", "Subsystem", "Component_ID", "Interfaces",
                             "ADRs", "Disposition", "Note"),
    "capabilities.csv": ("Capability_ID", "Name", "Description", "Owner_Subsystem",
                         "Components", "Primary_Requirements", "Gate_Profiles"),
    "components.csv": ("Component_ID", "Name", "Subsystem", "Type", "Responsibility",
                       "Capability_IDs", "Interface_IDs", "Applicable_Profiles", "Decision",
                       "Implementation_Status", "Delegation_Qualifier"),
    "interfaces.csv": ("Interface_ID", "Name", "Provider", "Consumer", "Purpose", "Data_Content",
                       "Protocol_Binding", "Interaction_Pattern", "Timing", "Error_Behaviour",
                       "Security", "Compatibility", "Availability", "Verification",
                       "Requirements", "ICD_Ref"),
}
ALLOCATION_FIELDS = ("Capability_ID", "Subsystem", "Component_ID", "Interfaces", "ADRs", "Disposition")

TRACE_HEADER = [
    "Requirement_ID", "Scope", "Gate", "Profile", "Capability_ID", "Subsystem",
    "Component_ID", "Interface_IDs", "ADR_IDs", "Disposition",
    "Verification_Strategy", "Evidence_Plan", "Review_Note",
    "Allocation_Rule_ID", "Allocation_Basis",
]
CL_HEADER = [
    "Clause_ID", "Parent_ID", "Scope", "Capability_ID", "Subsystem", "Component_ID",
    "Interface_IDs", "ADR_IDs", "Disposition", "Verification_Strategy",
    "Evidence_Plan", "Review_Note", "Allocation_Rule_ID", "Allocation_Basis",
]

# One review record per blanket-allocated requirement. `Reviewed_Basis` binds the
# sign-off to the requirement text and the allocation it was written against, so a
# rule or requirement change invalidates the sign-off instead of leaving it stale.
REVIEW_HEADER = [
    "Requirement_ID", "Winning_Rule_ID", "Rule_Family", "Allocation_Basis", "Blanket_Kind",
    "Disposition", "Component_ID", "Reviewed_Basis", "Review_Disposition",
    "Reviewer", "Review_Date", "Change_Request", "Review_Note",
]
UNREVIEWED = "UNREVIEWED"
FAMILY_DEFAULT = "FAMILY_DEFAULT"
IDENTITY_DEFAULT = "IDENTITY_DEFAULT"
REVIEWED_DISPOSITIONS = ("CONFIRMED_BY_SEMANTIC_REVIEW", "DEFERRED_CHANGE_REQUEST")


def blanket_kind(rule: dict, requirement_id: str) -> str:
    """Whether the catch-all covers a family or only names this one requirement."""
    return IDENTITY_DEFAULT if rule["Family"] == requirement_id else FAMILY_DEFAULT


def read_csv(path: Path, header=None) -> list[dict]:
    expected = header if header is not None else INPUT_HEADERS[path.name]
    with path.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh, strict=True)
        if tuple(reader.fieldnames or ()) != tuple(expected):
            raise ValueError(f"{path.name}: unexpected header")
        rows = list(reader)
    if not rows:
        raise ValueError(f"{path.name}: empty register")
    for row in rows:
        if None in row or any(v is None for v in row.values()):
            raise ValueError(f"{path.name}: incorrect row width")
        if any(v != v.strip() for v in row.values()):
            raise ValueError(f"{path.name}: padded field")
    return rows


def index(rows, key, label):
    result = {}
    for row in rows:
        identity = row[key]
        if not identity or identity in result:
            raise ValueError(f"{label}: empty or duplicate identity {identity!r}")
        result[identity] = row
    return result


def load_ids(path: Path, key: str) -> set[str]:
    return set(index(read_csv(path), key, path.name))


def adr_exists(adr: str) -> bool:
    return len(list((BASE / "adr").glob(f"{adr}-*.md"))) == 1


def keywords(rule: dict) -> list[str]:
    """The literal Any_Keyword terms of a rule; empty means a family catch-all."""
    return [k.strip().lower() for k in rule["Any_Keyword"].split(";") if k.strip()]


def is_blanket(rule: dict) -> bool:
    """True when the rule carries no keyword, so it allocates every family member."""
    return not keywords(rule)


def keyword_matches(rule: dict, req: dict) -> list[str]:
    """Keywords of `rule` that actually occur in `req`; never infers from the Note."""
    text = req["Requirement"].lower()
    hits = []
    for kw in keywords(rule):
        if kw.startswith("profile:"):
            if kw[len("profile:"):].replace(" ", "") in req["Profile"].lower().replace(" ", ""):
                hits.append(kw)
        elif len(kw) <= 3 and kw.isalnum():
            if re.search(rf"\b{re.escape(kw)}\b", text):
                hits.append(kw)
        elif kw in text:
            hits.append(kw)
    return hits


def match_basis(rule: dict) -> str:
    return BLANKET_DEFAULT if is_blanket(rule) else SEMANTIC_KEYWORD


def matches(rule: dict, req: dict) -> bool:
    rid = req["ID"]
    family = rule["Family"]
    if not (rid == family or rid.startswith(family + "-")):
        return False
    if is_blanket(rule):
        return True
    return bool(keyword_matches(rule, req))


def choose_rule(rules: list[dict], req: dict) -> dict | None:
    eligible = [rule for rule in rules if matches(rule, req)]
    if not eligible:
        return None
    highest = max(int(rule["Priority"]) for rule in eligible)
    winners = [rule for rule in eligible if int(rule["Priority"]) == highest]
    allocations = {tuple(rule[field] for field in ALLOCATION_FIELDS) for rule in winners}
    if len(allocations) != 1:
        raise ValueError(f"{req['ID']}: conflicting equal-priority allocation rules "
                         + ", ".join(rule["Rule_ID"] for rule in winners))
    # Equal-priority rules with identical allocation preserve the existing
    # documented rule order and Review_Note; no semantic ambiguity.
    return winners[0]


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
        ("Allocation_Rule_ID", rule["Rule_ID"]),
        ("Allocation_Basis", match_basis(rule)),
    ])


def build() -> tuple[list[dict], list[dict], dict]:
    reqs = read_csv(REQ)
    clauses = read_csv(CLAUSES)
    rules = read_csv(RULES)
    caps = load_ids(BASE / "capabilities.csv", "Capability_ID")
    comps = index(read_csv(BASE / "components.csv"), "Component_ID", "components.csv")
    ints = load_ids(BASE / "interfaces.csv", "Interface_ID")

    errors: list[str] = []
    rows: list[dict] = []
    used_rules: Counter = Counter()
    req_by_id = index(reqs, "ID", "requirements.csv")
    index(clauses, "Clause_ID", "clauses.csv")
    index(rules, "Rule_ID", "allocation-rules.csv")
    verification = index(read_csv(VERIFICATION), "Requirement_ID", "trace.csv")
    if set(verification) != set(req_by_id):
        raise ValueError("verification inventory differs from requirement identities")
    for identity, req in req_by_id.items():
        row = verification[identity]
        if (row["Verification_ID"] != "V-" + identity
                or row["Method"] != req["Verification_method"]
                or row["Evidence"] != "NOT RUN" or req["Evidence"] != "NOT RUN"):
            raise ValueError(f"{identity}: verification plan or evidence drift")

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
                errors.append(f"{req['ID']}: missing or ambiguous ADR {adr}")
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
            ("Allocation_Rule_ID", rule["Rule_ID"]),
            ("Allocation_Basis", match_basis(rule)),
        ]))

    blanket_rows = [r for r in rows if r["Allocation_Basis"] == BLANKET_DEFAULT]
    blanket_clause_rows = [r for r in cl_rows if r["Allocation_Basis"] == BLANKET_DEFAULT]
    blanket_wins = Counter(r["Allocation_Rule_ID"] for r in blanket_rows)
    # A keyword-free rule whose Family is the requirement itself still decides with
    # no textual evidence, but it is an identity default, not a family catch-all.
    rule_of_id = {rule["Rule_ID"]: rule for rule in rules}
    blanket_singleton = sum(
        1 for r in blanket_rows
        if blanket_kind(rule_of_id[r["Allocation_Rule_ID"]], r["Requirement_ID"]) == IDENTITY_DEFAULT)
    stats = {
        "requirements": len(reqs),
        "clauses": len(clauses),
        "rows": len(rows),
        "clause_rows": len(cl_rows),
        "rules": len(rules),
        "blanket_rules": sum(1 for rule in rules if is_blanket(rule)),
        "blanket_rows": len(blanket_rows),
        "blanket_clause_rows": len(blanket_clause_rows),
        "blanket_component_rows": sum(1 for r in blanket_rows if r["Disposition"] == "COMPONENT"),
        "blanket_singleton": blanket_singleton,
        "blanket_family": len(blanket_rows) - blanket_singleton,
        "blanket_ids": [r["Requirement_ID"] for r in blanket_rows],
        "blanket_by_rule": blanket_wins,
        "blanket_rule_detail": sorted(
            ((rule["Rule_ID"], rule["Family"], blanket_wins[rule["Rule_ID"]])
             for rule in rules if is_blanket(rule) and blanket_wins[rule["Rule_ID"]]),
            key=lambda item: (-item[2], item[0])),
        "review_dispositions": Counter(
            r["Review_Disposition"] for r in read_csv(ALLOCATION_REVIEWS, REVIEW_HEADER)
        ) if ALLOCATION_REVIEWS.is_file() else Counter(),
        "review_delegated": sum(
            1 for r in (read_csv(ALLOCATION_REVIEWS, REVIEW_HEADER)
                        if ALLOCATION_REVIEWS.is_file() else []) if reviewer_is_delegated(r)),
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


def reviewer_is_delegated(row: dict) -> bool:
    """True when the recorded reviewer identity discloses delegation to an agent.

    The marker is read from the row itself, never assumed: a disposition that does not
    disclose delegation is reported as non-delegated, and neither class is an
    independent human review.
    """
    text = " ".join((row.get("Reviewer") or "", row.get("Review_Note") or "")).lower()
    return "delegat" in text or "agent" in text


def render_report(stats: dict) -> str:
    semantic_rows = stats["rows"] - stats["blanket_rows"]
    semantic_clauses = stats["clause_rows"] - stats["blanket_clause_rows"]
    reviewed = sum(v for k, v in stats["review_dispositions"].items() if k != UNREVIEWED)
    unreviewed = stats["review_dispositions"].get(UNREVIEWED, 0)
    delegated = stats["review_delegated"]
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
        "## Allocation provenance",
        "",
        "Two classes of allocation are reported separately. `SEMANTIC_KEYWORD` means a",
        "`Any_Keyword` term of the winning rule actually occurred in the requirement text",
        "or profile. `BLANKET_DEFAULT` means the winning rule carries no keyword at all, so",
        "it decided the allocation from the requirement identity alone. A BLANKET_DEFAULT",
        "row is **not** evidence that the allocation matches the requirement's semantics.",
        "",
        "| Basis | Requirements | Clauses |",
        "| --- | --- | --- |",
        f"| SEMANTIC_KEYWORD | {semantic_rows} | {semantic_clauses} |",
        f"| BLANKET_DEFAULT | {stats['blanket_rows']} | {stats['blanket_clause_rows']} |",
        "",
        f"- Keyword-free rules in `allocation-rules.csv`: **{stats['blanket_rules']} of {stats['rules']}**",
        f"- Blanket-allocated requirements with `Disposition=COMPONENT`: **{stats['blanket_component_rows']}**",
        f"- Of the blanket rows, **{stats['blanket_family']}** come from a family default (the rule's `Family` covers several requirements) and **{stats['blanket_singleton']}** come from an identity default (`Family` names that one requirement). Neither reads the requirement text.",
        f"- Blanket-allocated requirements needing a recorded review disposition: **{stats['blanket_rows']}** "
        f"(dispositions recorded: {reviewed}, of which delegated owner / agent-executed: {delegated}, "
        f"UNREVIEWED: {unreviewed})",
        f"- A recorded disposition is not an independent human review: **{reviewed - delegated}** of "
        f"{reviewed} record a non-delegated reviewer identity. Independent review of the blanket "
        f"allocations remains **OPEN**; see `../review/independence-declaration.md` (unsigned template).",
        "",
        "Review records live in `../review/allocation-review.csv` and are enforced by",
        "`python -m engineering architecture verify-allocation-review`.",
        "",
        "### Catch-all rules that decided an allocation",
        "",
        "| Rule | Family | Requirements decided |",
        "| --- | --- | --- |",
    ]
    lines += [
        f"| {rule_id} | {family} | {count} |"
        for rule_id, family, count in stats["blanket_rule_detail"]
    ]
    lines += [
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


def render_basis_summary(stats: dict) -> str:
    return (f"Allocation basis: semantic {stats['rows'] - stats['blanket_rows']}, "
            f"blanket catch-all {stats['blanket_rows']} "
            f"(family default {stats['blanket_family']}, identity default "
            f"{stats['blanket_singleton']}; of which COMPONENT "
            f"{stats['blanket_component_rows']}); "
            f"keyword-free rules {stats['blanket_rules']}/{stats['rules']}.")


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

    try:
        rows, cl_rows, stats = build()
    except (OSError, ValueError, csv.Error) as error:
        print("ERROR:", error, file=sys.stderr)
        return 1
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
        print(render_basis_summary(stats))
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
        print(render_basis_summary(stats))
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
    print(render_basis_summary(stats))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
