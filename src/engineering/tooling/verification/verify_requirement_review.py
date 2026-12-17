"""Check completeness and identity of the requirement review, not its acceptance."""
# SPDX-License-Identifier: Apache-2.0
import csv
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
ARCH = ROOT / "docs/architecture/5.0.0"
# The register amendment adopting ZARC-SEC-002 and ZARC-SAF-002 raises the census
# from 380 to 382; this pin refreshes upward only with a register amendment.
REGISTER_COUNT = 382
REVIEW_HEADER = ("Requirement_ID", "Existing_Primary", "Proposed_Support",
                 "Candidate_Review_Finding", "Reviewed_Basis", "Review_Status", "Acceptance")
BOUND_FIELDS = ("Scope", "Requirement", "Acceptance")
# Owner dispositions recorded under the 2026-12-17 delegation (provenance anchor:
# docs/governance/owner-delegation-2026-12-17.md). The provenance token is mandatory:
# it discloses owner-delegated / agent-executed review and forbids implying a
# named-human personal review. Undispositioned or promoted statuses are refused.
DELEGATED_DISPOSITIONS = ("OWNER_ACCEPTED; DELEGATED_AGENT_EXECUTED_2026-12-17",
                          "OWNER_ACCEPTED_WITH_NOTE; DELEGATED_AGENT_EXECUTED_2026-12-17",
                          "OWNER_REJECTED; DELEGATED_AGENT_EXECUTED_2026-12-17")


def read(path, header=None):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        if header is not None and tuple(reader.fieldnames or ()) != header:
            raise ValueError(f"{path.name}: unexpected review header")
        rows = list(reader)
    if any(None in row or any(value is None for value in row.values()) for row in rows):
        raise ValueError(f"{path.name}: incorrect row width")
    return rows


def basis(row):
    """Bind the candidate finding to the historically reviewed normative fields."""
    return hashlib.sha256("\0".join(row[name] for name in BOUND_FIELDS).encode("utf-8")).hexdigest()


def main():
    requirements = read(ROOT / "docs/requirements/5.0.0/requirements.csv")
    by_id = {row["ID"]: row for row in requirements}
    ids = set(by_id)
    trace_rows = read(ARCH / "traceability/requirements-traceability.csv")
    trace = {row["Requirement_ID"]: row["Component_ID"] for row in trace_rows}
    components = {row["Component_ID"] for row in read(ARCH / "components.csv")}
    paths = sorted((ARCH / "review").glob("requirements-*.csv"))
    rows = [row for path in paths for row in read(path, REVIEW_HEADER)]
    errors = []
    actual = [row["Requirement_ID"] for row in rows]
    if (len(requirements) != REGISTER_COUNT or len(ids) != REGISTER_COUNT
            or len(rows) != REGISTER_COUNT or len(set(actual)) != REGISTER_COUNT
            or set(actual) != ids):
        errors.append(
            f"Coverage mismatch: requirements={len(ids)}, records={len(rows)}, "
            f"unique={len(set(actual))}, missing={sorted(ids - set(actual))}, "
            f"extra={sorted(set(actual) - ids)}")
    if len(trace_rows) != REGISTER_COUNT or set(trace) != ids:
        errors.append("Traceability ID coverage differs from active requirements")
    for row in rows:
        rid = row["Requirement_ID"]
        if row["Existing_Primary"] != trace.get(rid):
            errors.append(f"{rid}: recorded existing primary differs from generated trace")
        supporting = row["Proposed_Support"].split(";")
        if not all(supporting) or len(set(supporting)) != len(supporting) or any(ref not in components for ref in supporting):
            errors.append(f"{rid}: unknown supporting component")
        if not row["Candidate_Review_Finding"].strip():
            errors.append(f"{rid}: missing individualized review finding")
        if rid in by_id and row["Reviewed_Basis"] != basis(by_id[rid]):
            errors.append(f"{rid}: review is not bound to the current requirement text and acceptance criterion")
        if row["Review_Status"] not in DELEGATED_DISPOSITIONS:
            errors.append(f"{rid}: unauthorized status promotion "
                          "(not a recorded delegated-owner disposition)")
        if row["Acceptance"] != "NOT RUN":
            errors.append(f"{rid}: unauthorized acceptance promotion")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"PASS: {len(rows)} exact requirement review records bound to the reviewed text across {len(paths)} files. "
          "Owner dispositions recorded under delegated authority (2026-12-17); independent acceptance NOT RUN.")


if __name__ == "__main__":
    main()
