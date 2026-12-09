"""Generate dated risk and change review worklists, without granting approval."""
import argparse
import datetime as dt
import hashlib
import json
import re
from pathlib import Path


# Candidate links for owner review, not approved traceability or closure.
RISK_LINKS = {
    1: ([356, 370], [21, 24]), 2: ([361, 370], [33, 49]),
    3: ([371, 319], [35, 49]), 4: ([374, 367], [41, 43]),
    5: ([410, 374], [31, 39]), 6: ([374, 370], [47]),
    7: ([319, 368], [50]), 8: ([372], [40, 43]),
    9: ([318, 319, 364], [49, 50]), 10: ([318, 374], [43]),
    11: ([372, 356], [4, 24]), 12: ([364, 374], [43, 49]),
    13: ([354, 367], [1, 49]), 14: ([368, 367], [1, 50]),
    15: ([356, 370], [5, 24]), 16: ([374, 363], [42]),
    17: ([377, 385], [49]), 18: ([319, 371], [48, 50]),
    19: ([318, 374], [43, 50]), 20: ([356, 368], [4, 5]),
    21: ([318, 364], [43]), 22: ([373, 371], [49, 50]),
    23: ([367, 374], [43, 47]),
}
CR_LINKS = {
    1: ([318, 374], [43]), 2: ([370, 356], [24, 49]),
    3: ([359, 360], [2, 33]), 4: ([359, 362], [13]),
    5: ([359, 367], [25, 26]), 6: ([374, 367], [17, 43]),
    7: ([374, 359], [41]), 8: ([360, 367], [2, 43]),
    9: ([374, 373], [43, 50]), 10: ([319, 368], [50]),
    11: ([371, 368], [48]), 12: ([356, 362], [49]),
    13: ([319, 371], [48, 50]), 14: ([356, 360], [19]),
    15: ([356, 374], [34, 35]), 16: ([374, 367], [41, 43]),
    17: ([374, 367], [43, 47]),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse_date(value):
    require(isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value), "invalid date")
    return dt.date.fromisoformat(value)


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, "duplicate JSON key")
        obj[key] = value
    return obj


def read_register(text, kind):
    require(kind in {"RISK", "CR"}, "unknown register kind")
    result = {}
    width = 8 if kind == "RISK" else 9
    for line in text.splitlines():
        if not line.startswith("| " + kind + "-"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        require(len(cells) == width and all(cells), "malformed register row")
        key = cells[0]
        require(re.fullmatch(kind + r"-\d{3}", key) and key not in result, "invalid or duplicate ID")
        if kind == "RISK":
            require(cells[2] in "HML" and cells[3] in "HML" and len(cells[2]) == len(cells[3]) == 1,
                    "invalid risk rating")
            result[key] = dict(description=cells[1], probability=cells[2], impact=cells[3],
                               mitigation=cells[4], trigger=cells[5], owner_role=cells[6], anchor=cells[7])
        else:
            require(cells[8] in {"Open", "Proposed", "Dispositioned", "Withdrawn"}, "invalid CR status")
            result[key] = dict(description=cells[3], affected=cells[2], evidence=cells[4], impact=cells[5],
                               proposal=cells[6], owner_role=cells[7], register_status=cells[8])
    require(result, "empty register")
    return result


def worklist(risk_bytes, cr_bytes, records, revision, as_of, cadence_days=30):
    require(isinstance(revision, str) and re.fullmatch(r"[0-9a-f]{40}", revision), "invalid revision")
    require(type(cadence_days) is int and 1 <= cadence_days <= 90, "invalid cadence")
    digests = {kind: hashlib.sha256(raw).hexdigest() for kind, raw in (("RISK", risk_bytes), ("CR", cr_bytes))}
    rows = {**read_register(risk_bytes.decode("utf-8"), "RISK"), **read_register(cr_bytes.decode("utf-8"), "CR")}
    require(isinstance(records, list), "records must be a list")
    indexed = {}
    fields = {"id", "revision", "register_sha256", "date", "owner_role", "evidence_sha256", "finding"}
    for record in records:
        require(isinstance(record, dict) and set(record) == fields, "invalid review fields")
        require(all(isinstance(value, str) and value.strip() for value in record.values()), "invalid review value")
        key = record["id"]
        require(key in rows and key not in indexed, "unknown or duplicate review ID")
        require(re.fullmatch(r"[0-9a-f]{40}", record["revision"]), "invalid review revision")
        for field in ("register_sha256", "evidence_sha256"):
            require(re.fullmatch(r"[0-9a-f]{64}", record[field]), "invalid digest")
        require(parse_date(record["date"]) <= as_of, "future review date")
        indexed[key] = record
    output = []
    for key, row in sorted(rows.items()):
        kind, number = key.rsplit("-", 1)
        mapping = (RISK_LINKS if kind == "RISK" else CR_LINKS).get(int(number))
        reasons = []
        if mapping is None:
            reasons.append("candidate links absent")
        record = indexed.get(key)
        if record is None:
            reasons.append("review evidence missing")
        else:
            if record["revision"] != revision or record["register_sha256"] != digests[kind]:
                reasons.append("review inputs changed")
            if record["owner_role"] != row["owner_role"]:
                reasons.append("review role mismatch")
            if (as_of - parse_date(record["date"])).days >= cadence_days:
                reasons.append("review due")
        output.append(dict(id=key, **row, candidate_issues=mapping[0] if mapping else [],
                           candidate_work_packages=[f"WP{n:02}" for n in mapping[1]] if mapping else [],
                           review=record, status="HOLD" if reasons else "REVIEW_INPUT_PRESENT", reasons=reasons,
                           authorized_decision_verified=False))
    return dict(revision=revision, as_of=as_of.isoformat(), cadence_days=cadence_days,
                register_sha256=digests, holds=sum(row["status"] == "HOLD" for row in output),
                acceptance_verified=False, records=output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("risks", "changes", "reviews", "revision", "as-of", "output"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    paths = [Path(p).resolve() for p in (args.risks, args.changes, args.reviews, args.output)]
    require(len(set(paths)) == 4, "input/output paths must be distinct")
    risk_bytes, cr_bytes, reviews = (path.read_bytes() for path in paths[:3])
    report = worklist(risk_bytes, cr_bytes, json.loads(reviews, object_pairs_hook=unique_object),
                      args.revision, parse_date(args.as_of))
    report["review_input_sha256"] = hashlib.sha256(reviews).hexdigest()
    paths[3].write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 1 if report["holds"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
