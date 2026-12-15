# SPDX-License-Identifier: Apache-2.0
"""ZARC-ENG-029: versioned stakeholder evidence and explicit coverage gaps."""
import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import re
from pathlib import Path

KINDS = ("DOCUMENTED_PAIN", "BENCHMARK_INFERENCE", "ENGINEERING_HYPOTHESIS",
         "PARTNER_CONFIRMATION", "UNAVAILABLE")
ATTRIBUTIONS = ("SPECIFIC_STAKEHOLDER", "SURVEY_POPULATION", "PROGRAM_OBSERVATION")
MAX_ROWS = 10000


def check(ok, message):
    if not ok:
        raise ValueError(message)


def fields(row, expected):
    check(isinstance(row, dict) and set(row) == set(expected.split()), "invalid fields")


def string(value):
    check(isinstance(value, str) and 0 < len(value) <= 4096 and value == value.strip(),
          "invalid or empty string")
    return value


def digest(value):
    check(isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value), "invalid digest")
    return value


def date(value):
    check(isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value), "invalid date")
    return dt.date.fromisoformat(value)


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        check(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def dimension(row):
    return tuple(string(row[field]) for field in ("region", "sector", "role", "need_id"))


def validate_register(register, needs_bytes, as_of):
    """Validate metadata and gap coverage, not external confirmation authenticity."""
    fields(register, "schema revision needs_sha256 coverage evidence")
    check(register["schema"] == "zarc.stakeholder-evidence-register/1", "unknown schema")
    check(type(register["revision"]) is int and 1 <= register["revision"] <= 2**31-1,
          "invalid revision")
    check(type(as_of) is dt.date, "invalid assessment date")
    actual_digest = hashlib.sha256(needs_bytes).hexdigest()
    check(digest(register["needs_sha256"]) == actual_digest, "needs identity mismatch")
    reader = csv.DictReader(io.StringIO(needs_bytes.decode("utf-8-sig"), newline=""))
    check(reader.fieldnames == ["ID", "Need"], "unexpected need register schema")
    needs = set()
    for row in reader:
        fields(row, "ID Need")
        key = string(row["ID"])
        string(row["Need"])
        check(key not in needs, "duplicate controlled need")
        needs.add(key)
    check(needs, "empty need register")
    for field in ("coverage", "evidence"):
        check(isinstance(register[field], list) and len(register[field]) <= MAX_ROWS,
              "invalid register list")
    check(register["coverage"], "coverage selection required")
    coverage = {}
    for row in register["coverage"]:
        fields(row, "region sector role need_id owner next_evidence_step")
        key = dimension(row)
        check(key[3] in needs and key not in coverage, "unknown or duplicate coverage")
        string(row["owner"])
        string(row["next_evidence_step"])
        coverage[key] = row
    entries = {key: [] for key in coverage}
    seen = set()
    for row in register["evidence"]:
        fields(row, "id region sector role need_id kind attribution subject source_type source_ref source_sha256 source_date finding confidence_limit external_owner")
        key = dimension(row)
        identity = string(row["id"])
        check(key in coverage and identity not in seen, "unknown coverage or duplicate evidence")
        seen.add(identity)
        check(row["kind"] in KINDS and row["attribution"] in ATTRIBUTIONS, "invalid classification")
        for field in ("subject", "source_type", "finding", "confidence_limit", "external_owner"):
            string(row[field])
        if row["kind"] == "UNAVAILABLE":
            check(all(row[field] is None for field in ("source_ref", "source_sha256", "source_date")),
                  "unavailable evidence cannot claim a source")
        else:
            string(row["source_ref"])
            digest(row["source_sha256"])
            check(date(row["source_date"]) <= as_of, "future evidence date")
        if row["kind"] == "PARTNER_CONFIRMATION":
            check(row["attribution"] == "SPECIFIC_STAKEHOLDER"
                  and row["source_type"] == "PARTNER_RECORD", "partner record and attribution required")
        entries[key].append(row)
    report = []
    for key, planned in sorted(coverage.items()):
        observed = sorted(entries[key], key=lambda row: row["id"])
        available = [row for row in observed if row["kind"] != "UNAVAILABLE"]
        partner = [row for row in observed if row["kind"] == "PARTNER_CONFIRMATION"]
        report.append({"coverage": planned, "evidence": observed,
                       "state": "EVIDENCE_DECLARED" if available else "OPEN",
                       "partner_confirmation": "DECLARED_UNVERIFIED" if partner else "NOT RECORDED"})
    return {"schema": "zarc.stakeholder-evidence-report/1", "requirement_id": "ZARC-ENG-029",
            "revision": register["revision"], "needs_sha256": actual_digest,
            "register_sha256": hashlib.sha256(json.dumps(register, sort_keys=True, ensure_ascii=False,
                separators=(",", ":")).encode("utf-8")).hexdigest(),
            "as_of": as_of.isoformat(), "coverage": report,
            "open_gaps": sum(row["state"] == "OPEN" for row in report),
            "unselected_need_ids": sorted(needs - {key[3] for key in coverage}),
            "source_authenticity": "NOT ASSESSED", "stakeholder_validation": "NOT RUN",
            "acceptance": "NOT RUN"}


def compare_revisions(previous, current, needs_bytes, as_of):
    """Compare consecutive snapshots against the same controlled needs baseline."""
    old = validate_register(previous, needs_bytes, as_of)
    validate_register(current, needs_bytes, as_of)
    check(current["revision"] == previous["revision"] + 1,
          "register revisions must be consecutive")

    def changes(before, after, key):
        a = {key(row): row for row in before}
        b = {key(row): row for row in after}
        return {
            "added": sorted(b.keys() - a.keys()),
            "removed": sorted(a.keys() - b.keys()),
            "changed": sorted(k for k in a.keys() & b.keys() if a[k] != b[k]),
        }

    return {"previous_revision": previous["revision"],
            "previous_register_sha256": old["register_sha256"],
            "coverage_changes": changes(previous["coverage"], current["coverage"], dimension),
            "evidence_changes": changes(previous["evidence"], current["evidence"], lambda row: row["id"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("register", "needs", "as-of", "output"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--previous", help="previous register snapshot, required after revision 1")
    args = parser.parse_args()
    paths = [Path(p).resolve() for p in (args.register, args.needs, args.output)]
    previous_path = Path(args.previous).resolve() if args.previous else None
    all_paths = paths + ([previous_path] if previous_path else [])
    check(len(set(all_paths)) == len(all_paths), "input and output paths must be distinct")
    current = json.loads(paths[0].read_text(encoding="utf-8"), object_pairs_hook=unique_pairs)
    needs_bytes = paths[1].read_bytes()
    as_of = date(args.as_of)
    result = validate_register(current, needs_bytes, as_of)
    check((current["revision"] == 1) == (previous_path is None),
          "previous snapshot required after revision 1 and forbidden for revision 1")
    result["revision_history"] = None
    if previous_path:
        previous = json.loads(previous_path.read_text(encoding="utf-8"), object_pairs_hook=unique_pairs)
        result["revision_history"] = compare_revisions(previous, current, needs_bytes, as_of)
    paths[2].write_text(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    return 1 if result["open_gaps"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
