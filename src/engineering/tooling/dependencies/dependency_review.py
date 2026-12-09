"""Offline dependency review and draft attribution, not release approval."""
import argparse
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

FIELDS = {"id", "version", "owner", "checked", "latest", "advisories", "support",
          "license", "source", "evidence_sha256", "distribution", "notice", "change"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse_register(text):
    rows = {}
    for line in text.splitlines():
        if not line.startswith("| DEP-"):
            continue
        cells = [x.strip() for x in line.strip("|").split("|")]
        require(len(cells) == 8 and all(cells), "invalid register row")
        key = cells[0]
        require(re.fullmatch(r"DEP-[0-9]{3}", key) and key not in rows,
                "invalid or duplicate dependency ID")
        rows[key] = {"name": cells[1], "owner": cells[7], "registered_license": cells[3]}
    require(rows, "empty dependency register")
    return rows


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def date(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value),
            "invalid date")
    return dt.date.fromisoformat(value)


def evaluate(register, inventory, as_of, cadence_days=30):
    require(type(cadence_days) is int and 1 <= cadence_days <= 90, "invalid cadence")
    require(isinstance(inventory, list), "inventory must be a list")
    resolved = {}
    for item in inventory:
        require(isinstance(item, dict) and set(item) == FIELDS, "invalid inventory fields")
        require(all(isinstance(v, str) for v in item.values()), "invalid inventory value")
        key = item["id"]
        require(key in register and key not in resolved, "unknown or duplicate inventory ID")
        require(item["distribution"] in {"distributed", "not-distributed", "unknown"},
                "invalid distribution")
        require(item["advisories"] in {"none-reported", "open", "unknown"}, "invalid advisory state")
        require(item["support"] in {"supported", "ended", "unknown"}, "invalid support state")
        require(item["change"] in {"unchanged", "pending-review", "unknown"}, "invalid change state")
        require(re.fullmatch(r"[0-9a-f]{64}", item["evidence_sha256"]), "invalid evidence digest")
        require(all(item[k].strip() for k in ("version", "latest", "owner", "license", "source")),
                "missing inventory evidence")
        require(date(item["checked"]) <= as_of, "future review date")
        resolved[key] = item
    report, notices = [], []
    for key, baseline in sorted(register.items()):
        item = resolved.get(key)
        reasons = []
        if item is None:
            reasons.append("missing resolved inventory")
        else:
            if (as_of - date(item["checked"])).days >= cadence_days:
                reasons.append("review due")
            if item["owner"] != baseline["owner"]:
                reasons.append("owner mismatch")
            if item["version"] != item["latest"] or item["change"] != "unchanged":
                reasons.append("update or change impact review required")
            if item["advisories"] != "none-reported" or item["support"] != "supported":
                reasons.append("advisory or support review required")
            if item["license"] != baseline["registered_license"]:
                reasons.append("license reconciliation required")
            if item["distribution"] == "unknown":
                reasons.append("distribution unresolved")
            if item["distribution"] == "distributed":
                if not item["notice"].strip():
                    reasons.append("attribution missing")
                elif not reasons:
                    notices.append(f"{key} {baseline['name']} {item['version']}\n{item['notice'].strip()}")
        report.append({"id": key, **baseline, "review": item,
                       "status": "HOLD" if reasons else "REVIEW_INPUT_PRESENT", "reasons": reasons})
    hold = sum(row["status"] == "HOLD" for row in report)
    return {"as_of": as_of.isoformat(), "cadence_days": cadence_days, "hold": hold,
            "release_approved": False, "dependencies": report}, (
                "DRAFT ATTRIBUTION — incomplete until independently reviewed\n\n" +
                "\n\n".join(notices) + "\n")


def write_record(path, content):
    """A review is a dated snapshot; an earlier record is never replaced."""
    target = Path(path)
    try:
        with target.open("x", encoding="utf-8") as stream:
            stream.write(content)
    except FileExistsError:
        raise ValueError(f"{target}: existing review record is preserved, not overwritten") from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("register", "inventory", "as-of", "report", "notice"):
        parser.add_argument("--" + field, required=True)
    args = parser.parse_args(argv)
    raw_register = Path(args.register).read_bytes()
    raw_inventory = Path(args.inventory).read_bytes()
    report, notice = evaluate(parse_register(raw_register.decode("utf-8")),
                              json.loads(raw_inventory, object_pairs_hook=unique_object), date(args.as_of))
    report["register_sha256"] = hashlib.sha256(raw_register).hexdigest()
    report["inventory_sha256"] = hashlib.sha256(raw_inventory).hexdigest()
    paths = [Path(p).resolve() for p in (args.register, args.inventory, args.report, args.notice)]
    require(len(set(paths)) == 4, "input/output paths must be distinct")
    existing = [p for p in paths[2:] if p.exists()]
    require(not existing, "existing review record preserved: " + ", ".join(map(str, existing)))
    write_record(args.report, json.dumps(report, indent=2, sort_keys=True) + "\n")
    write_record(args.notice, notice)
    return 1 if report["hold"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
