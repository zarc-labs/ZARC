"""Check completeness and identity of the candidate semantic review, not its approval."""
# SPDX-License-Identifier: MIT
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
ARCH = ROOT / "docs/architecture/5.0.0"
REGISTER_COUNT = 380


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def main():
    requirements = read(ROOT / "docs/requirements/5.0.0/requirements.csv")
    ids = {row["ID"] for row in requirements}
    trace = {row["Requirement_ID"]: row["Component_ID"]
             for row in read(ARCH / "traceability/requirements-traceability.csv")}
    components = {row["Component_ID"] for row in read(ARCH / "components.csv")}
    paths = sorted((ARCH / "review").glob("requirements-*.csv"))
    rows = [row for path in paths for row in read(path)]
    errors = []
    actual = [row["Requirement_ID"] for row in rows]
    if (len(requirements) != REGISTER_COUNT or len(ids) != REGISTER_COUNT
            or len(rows) != REGISTER_COUNT or len(set(actual)) != REGISTER_COUNT
            or set(actual) != ids):
        errors.append(
            f"Coverage mismatch: requirements={len(ids)}, records={len(rows)}, "
            f"unique={len(set(actual))}, missing={sorted(ids - set(actual))}, "
            f"extra={sorted(set(actual) - ids)}")
    if set(trace) != ids:
        errors.append("Traceability ID coverage differs from active requirements")
    for row in rows:
        rid = row["Requirement_ID"]
        if row["Existing_Primary"] != trace.get(rid):
            errors.append(f"{rid}: recorded existing primary differs from generated trace")
        supporting = row["Proposed_Support"].split(";")
        if not supporting or any(ref not in components for ref in supporting):
            errors.append(f"{rid}: unknown supporting component")
        if not row["Candidate_Review_Finding"].strip():
            errors.append(f"{rid}: missing individualized review finding")
        if row["Review_Status"] != "AI_ASSISTED_CANDIDATE_REVIEW; OWNER_DISPOSITION_PENDING":
            errors.append(f"{rid}: unauthorized status promotion")
        if row["Acceptance"] != "NOT RUN":
            errors.append(f"{rid}: unauthorized acceptance promotion")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"PASS: {len(rows)} exact requirement review records across {len(paths)} files. "
          "Candidate findings only; owner disposition and independent acceptance remain open.")


if __name__ == "__main__":
    main()
