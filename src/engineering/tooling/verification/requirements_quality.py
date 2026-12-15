"""Deterministic requirements-quality triage; flags are review prompts, not verdicts."""
# SPDX-License-Identifier: Apache-2.0
import csv
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
PATTERNS = {
    "CONTEXT_QUALIFIER": r"\b(?:appropriate|adequate|reasonable|sufficient|where applicable|as applicable|as needed|where required)\b",
    "CONFIGURATION_OR_AUTHORITY_REFERENCE": r"\b(?:allocated|declared|approved|selected|supported|applicable|agreed|predefined|configured|named)\b",
}


def signals(acceptance):
    flags = [key for key, pattern in PATTERNS.items() if re.search(pattern, acceptance, re.I)]
    if len(acceptance.split()) < 12:
        flags.append("SHORT_ACCEPTANCE")
    return flags


def analyze(rows):
    seen = set()
    statements = {}
    records = []
    for identity, kind, statement, acceptance in rows:
        if not all(isinstance(v, str) and v.strip() for v in (identity, kind, statement, acceptance)):
            raise ValueError("empty quality input")
        if identity in seen:
            raise ValueError("duplicate identity: " + identity)
        seen.add(identity)
        key = (kind, " ".join(statement.lower().split()))
        if key in statements:
            raise ValueError("exact duplicate statement: " + statements[key] + ", " + identity)
        statements[key] = identity
        records.append({"id": identity, "kind": kind, "signals": signals(acceptance)})
    if not records:
        raise ValueError("empty quality inventory")
    counts = Counter(flag for row in records for flag in row["signals"])
    return {"records": records, "counts": dict(sorted(counts.items())),
            "semantic_review": "REQUIRED", "acceptance": "NOT RUN"}


def read_rows():
    directory = ROOT / "docs/requirements/5.0.0"
    for filename, kind, key in (("requirements.csv", "requirement", "ID"),
                                ("clauses.csv", "clause", "Clause_ID")):
        with (directory / filename).open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream, strict=True):
                yield row[key], kind, row["Requirement"], row["Acceptance"]


def main():
    print(json.dumps(analyze(read_rows()), indent=2))


if __name__ == "__main__":
    main()
