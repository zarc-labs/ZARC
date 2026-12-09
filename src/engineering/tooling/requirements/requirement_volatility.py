"""Measure controlled register changes between two pinned snapshots."""
# SPDX-License-Identifier: MIT
import argparse
import csv
import hashlib
import io
import json
import re
from pathlib import Path

REQUIREMENT_FIELDS = (
    "ID", "Parent", "Scope", "Gate", "Owner", "Profile", "Applicability",
    "Claim_scope", "Requirement", "Acceptance", "Verification_method",
    "Stakeholder_needs", "Status", "Evidence",
)
CLAUSE_FIELDS = ("Clause_ID", "Parent_ID", "Scope", "Requirement", "Acceptance")
# A requirement identity and a clause identity are different formats. Accepting one
# in the other register would let a scoped obligation pass as a parent requirement.
REQUIREMENT_ID = r"ZARC-[A-Z0-9]+(?:-[A-Z0-9]+)+"
CLAUSE_ID = rf"{REQUIREMENT_ID}\.[1-9][0-9]*"
ADMINISTRATIVE = {"Status", "Evidence"}
MAX_BYTES = 16 * 1024 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse_register(raw, digest, fields, identifier_pattern):
    require(isinstance(raw, bytes) and len(raw) <= MAX_BYTES, "invalid register size")
    require(isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest), "invalid digest")
    require(hashlib.sha256(raw).hexdigest() == digest, "register digest mismatch")
    reader = csv.reader(io.StringIO(raw.decode("utf-8"), newline=""), strict=True)
    require(tuple(next(reader, ())) == fields, "unexpected register header")
    rows = {}
    for values in reader:
        # Padded cells are a formatting defect, not content: they would compare
        # unequal to the same value read by another tool.
        require(len(values) == len(fields) and all(v and v == v.strip() for v in values),
                "invalid register row")
        identifier = values[0]
        require(re.fullmatch(identifier_pattern, identifier), "invalid identifier")
        require(identifier not in rows, "duplicate identifier")
        rows[identifier] = dict(zip(fields, values))
    require(rows, "empty register")
    return rows


def snapshot(revision, requirements, clauses, requirements_digest, clauses_digest):
    require(isinstance(revision, str) and re.fullmatch(r"[0-9a-f]{40}", revision), "invalid revision")
    parents = parse_register(requirements, requirements_digest, REQUIREMENT_FIELDS, REQUIREMENT_ID)
    children = parse_register(clauses, clauses_digest, CLAUSE_FIELDS, CLAUSE_ID)
    require(not set(parents) & set(children), "overlapping identifiers")
    for identifier, row in children.items():
        parent = row["Parent_ID"]
        require(parent in parents and re.fullmatch(rf"{re.escape(parent)}\.[1-9][0-9]*", identifier),
                "orphan or mismatched clause")
    return dict(revision=revision, requirements_sha256=requirements_digest,
                clauses_sha256=clauses_digest, requirements=parents, clauses=children)


def changes(previous, current):
    added = sorted(set(current) - set(previous))
    removed = sorted(set(previous) - set(current))
    modified = []
    administrative_only = []
    for identifier in sorted(set(previous) & set(current)):
        fields = sorted(key for key in previous[identifier]
                        if previous[identifier][key] != current[identifier][key])
        if fields:
            record = dict(id=identifier, changed_fields=fields)
            (administrative_only if set(fields) <= ADMINISTRATIVE else modified).append(record)
    unchanged = len(set(previous) & set(current)) - len(modified) - len(administrative_only)
    return dict(previous_count=len(previous), current_count=len(current), added=added,
                removed=removed, modified=modified, administrative_only=administrative_only,
                unchanged=unchanged, controlled_change_count=len(added) + len(removed) + len(modified))


def compare(previous, current):
    require(previous["revision"] != current["revision"], "distinct revisions required")
    identity = lambda item: {k: item[k] for k in ("revision", "requirements_sha256", "clauses_sha256")}
    return dict(previous=identity(previous), current=identity(current),
                requirements=changes(previous["requirements"], current["requirements"]),
                clauses=changes(previous["clauses"], current["clauses"]),
                approval_verified=False, acceptance_verified=False,
                limitation="Caller-pinned snapshots; textual changes do not establish semantic impact or approval.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for prefix in ("previous", "current"):
        parser.add_argument(f"--{prefix}-revision", required=True)
        for register in ("requirements", "clauses"):
            parser.add_argument(f"--{prefix}-{register}", type=Path, required=True)
            parser.add_argument(f"--{prefix}-{register}-sha256", required=True)
    args = vars(parser.parse_args())
    snapshots = []
    for prefix in ("previous", "current"):
        def read(register):
            with args[f"{prefix}_{register}"].open("rb") as stream:
                return stream.read(MAX_BYTES + 1)
        snapshots.append(snapshot(args[f"{prefix}_revision"], read("requirements"), read("clauses"),
                                  args[f"{prefix}_requirements_sha256"], args[f"{prefix}_clauses_sha256"]))
    print(json.dumps(compare(*snapshots), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
