"""Trace virtual lab scenarios to SRS requirements."""
# SPDX-License-Identifier: MIT
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenarios", type=Path, required=True,
                        help="Scenario definitions directory")
    parser.add_argument("--requirements", type=Path,
                        help="SRS requirements JSON (optional)")
    parser.add_argument("--out", type=Path, required=True,
                        help="Output traceability report JSON")
    args = parser.parse_args()

    scenarios = []
    if args.scenarios.exists():
        for path in sorted(args.scenarios.glob("*.json")):
            scenario = json.loads(path.read_text(encoding="utf-8"))
            scenarios.append({
                "id": scenario.get("id"),
                "name": scenario.get("name"),
                "requirements": scenario.get("requirements", []),
                "status": scenario.get("status", "DEFINED")
            })

    total_requirements = set()
    covered_requirements = set()

    for scenario in scenarios:
        for req_id in scenario.get("requirements", []):
            total_requirements.add(req_id)
            if scenario.get("status") == "PASS":
                covered_requirements.add(req_id)

    report = {
        "schema": "zarc.vhl-verification-traceability/1",
        "scenarios_defined": len(scenarios),
        "scenarios_passed": sum(1 for s in scenarios if s.get("status") == "PASS"),
        "requirements_referenced": len(total_requirements),
        "requirements_covered": len(covered_requirements),
        "requirements_uncovered": sorted(total_requirements - covered_requirements),
        "scenarios": scenarios,
        "acceptance": "NOT RUN"
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Traceability: {report['scenarios_passed']}/{report['scenarios_defined']} scenarios passed, "
          f"{report['requirements_covered']}/{report['requirements_referenced']} requirements covered")


if __name__ == "__main__":
    main()
