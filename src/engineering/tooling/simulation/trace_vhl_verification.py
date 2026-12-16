"""Report controlled SRS scenario context without inferring acceptance."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import csv
import json
from pathlib import Path
import re

CONTROLLED = Path("docs/requirements/5.0.0")

def read_ids(path, key):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        values = [r[key] for r in csv.DictReader(stream)]
    if not values or len(set(values)) != len(values) or any(not v for v in values):
        raise ValueError(f"Missing or duplicate controlled identifiers: {path}")
    return set(values)

def assess(scenarios_dir, requirements, clauses):
    known = read_ids(requirements, "ID")
    clause_ids = read_ids(clauses, "Clause_ID")
    if known & clause_ids:
        raise ValueError("Duplicate parent and clause IDs")
    obligations = known | clause_ids
    rows = []
    errors = []
    seen = set()
    referenced = set()
    if not scenarios_dir.is_dir():
        errors.append("Scenario directory missing")
    for path in sorted(scenarios_dir.glob("*.json")):
        if path.name == "scenario-schema.json":
            continue
        scenario = json.loads(path.read_text(encoding="utf-8"))
        sid = scenario.get("id")
        refs = scenario.get("requirements")
        status = scenario.get("status", "DEFINED")
        if not isinstance(sid, str) or not re.fullmatch(r"SCN-[A-Z]+-\d{3}", sid) or sid in seen:
            errors.append(f"{path.name}: missing or duplicate scenario ID")
            continue
        seen.add(sid)
        if not isinstance(refs, list) or not refs or any(not isinstance(r, str) for r in refs) or len(set(refs)) != len(refs):
            errors.append(f"{sid}: missing or duplicate requirement context")
            continue
        unknown = set(refs) - obligations
        if unknown:
            errors.append(f"{sid}: unknown identifiers: {sorted(unknown)}")
        referenced.update(set(refs) & obligations)
        if status not in {"DEFINED", "IMPLEMENTED", "PASS", "FAIL", "BLOCKED"}:
            errors.append(f"{sid}: invalid scenario state")
        # A declaration of PASS is not a trusted runner verdict or an
        # independent disposition of the complete acceptance criterion.
        if status == "PASS":
            errors.append(f"{sid}: declared PASS requires independently admitted execution evidence")
        # A boolean criterion asserts satisfaction. Dispositions come from retained
        # observations, so a definition may only state the criterion as unresolved.
        criteria = scenario.get("pass_criteria", {})
        if not isinstance(criteria, dict) or any(not isinstance(v, str) for v in criteria.values()):
            errors.append(f"{sid}: pass criteria must state dispositions, not boolean claims")
        rows.append({"id": sid, "name": scenario.get("name"), "requirements": refs,
                     "declared_status": status, "verification_disposition": "NOT RUN"})
    if not rows:
        errors.append("No scenario definitions")
    return {"schema": "zarc.vhl-verification-traceability/2",
            "valid": not errors, "errors": errors,
            "scenarios_defined": len(rows), "scenarios_passed": 0,
            "controlled_requirements": len(known), "controlled_clauses": len(clause_ids),
            "controlled_obligations": len(obligations),
            "requirements_referenced": len(referenced), "requirements_covered": 0,
            # Scenario context is a declaration, not an executed disposition, so nothing
            # is covered. 'requirements_uncovered' therefore counts the obligations no
            # scenario names, matching 'without_scenario_context'. Obligations that are
            # named but unexecuted remain in 'without_admitted_coverage'.
            "requirements_uncovered": sorted(obligations - referenced),
            "without_admitted_coverage": sorted(obligations),
            "without_scenario_context": sorted(obligations - referenced),
            "scenarios": rows, "acceptance": "NOT RUN"}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenarios", type=Path, required=True)
    parser.add_argument("--requirements", type=Path, default=CONTROLLED / "requirements.csv")
    parser.add_argument("--clauses", type=Path, default=CONTROLLED / "clauses.csv")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = assess(args.scenarios, args.requirements, args.clauses)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Scenario context validation: {'PASS' if report['valid'] else 'FAIL'}; acceptance NOT RUN")
    return 0 if report["valid"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
