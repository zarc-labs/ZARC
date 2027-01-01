"""Evaluate independently authored Genesis virtual-bench checkpoints.

This consumes the retained report contract from ZARC #1734, not a simulator.
A matching report is a scenario observation result, not product acceptance,
runtime authenticity, physical GPIO readback, synchronized time or safety.
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROLES = ("front-left", "front-right", "rear-left", "rear-right", "cabin")
SCENARIO = "zarc.genesis-scenario/1"
CAPTURE = "zarc.genesis-native-capture/1"
MAX_SCENARIO = 256 * 1024
MAX_REPORT = 8 * 1024 * 1024
MAX_ROUNDS = 3600
MAX_CHECKS = 1000
SHA = re.compile(r"[0-9a-f]{64}")
IDENTIFIER = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}")
GLOBAL_FIELDS = ("warning", "all-zones-observed")
ZONE_FIELDS = ("button", "quality", "led-command", "led-acknowledged")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def is_sha(value):
    return type(value) is str and SHA.fullmatch(value) is not None


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON member: " + key)
        result[key] = value
    return result


def nonfinite(value):
    raise ValueError("nonfinite JSON value: " + value)


def load(raw, expected, maximum):
    require(type(raw) is bytes and 0 < len(raw) <= maximum, "bounded JSON bytes required")
    require(is_sha(expected) and digest(raw) == expected, f"pinned input_sha256 {expected!r} is not sha256 of the {len(raw) if type(raw) is bytes else 0} bytes read: input SHA-256 mismatch; expected the 64-hex digest of exactly these bytes")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=nonfinite)
    except (UnicodeError, RecursionError) as error:
        raise ValueError("invalid bounded UTF-8 JSON") from error


def exact(value, fields, label):
    require(type(value) is dict and set(value) == set(fields), "invalid " + label + " fields")


def bit(value):
    return type(value) is int and value in (0, 1)


def expected_value(field, value):
    if field in GLOBAL_FIELDS:
        return type(value) is bool
    if field == "quality":
        return type(value) is str and value in ("valid", "unavailable")
    if field in ("button", "led-command"):
        return value is None or bit(value)
    return value is None or type(value) is bool


def scenario(raw, sha):
    value = load(raw, sha, MAX_SCENARIO)
    exact(value, ("schema", "id", "checks"), "scenario")
    require(value["schema"] == SCENARIO and type(value["id"]) is str
            and IDENTIFIER.fullmatch(value["id"]), f"scenario.schema {value.get('schema')!r} and scenario.id {value.get('id')!r}: unsupported scenario identity; expected {SCENARIO!r} and an IDENTIFIER id")
    checks = value["checks"]
    require(type(checks) is list and 0 < len(checks) <= MAX_CHECKS, f"scenario.checks is {type(checks).__name__} of {len(checks) if type(checks) is list else 0} items: bounded checks required; expected a list of 1..{MAX_CHECKS} checkpoints")
    seen = set()
    for check in checks:
        exact(check, ("sequence", "zone", "field", "expected"), "checkpoint")
        seq, zone, field = check["sequence"], check["zone"], check["field"]
        require(type(seq) is int and 1 <= seq <= MAX_ROUNDS, f"scenario.checks[].sequence {seq!r}: invalid checkpoint sequence; expected an int in 1..{MAX_ROUNDS}")
        require((zone is None and field in GLOBAL_FIELDS) or (zone in ROLES and field in ZONE_FIELDS),
                f"scenario.checks[].zone {zone!r} with field {field!r}: unsupported checkpoint selector; expected a global field of {GLOBAL_FIELDS} with zone null, or a zone field of {ZONE_FIELDS} for one of {ROLES}")
        key = (seq, zone, field)
        require(key not in seen, f"scenario.checks[] selector (sequence, zone, field) = {key}: duplicate checkpoint selector; expected each selector once per scenario")
        seen.add(key)
        require(expected_value(field, check["expected"]), f"scenario.checks[].expected for field {field!r}: invalid expectation type; expected the type the retained report carries for that field, got {type(check['expected']).__name__}")
    return value


def report(raw, sha, capture_sha):
    value = load(raw, sha, MAX_REPORT)
    exact(value, ("schema", "capture_sha256", "rounds", "completed_rounds", "trailing_round_incomplete",
                  "observed_scope", "producer_authenticity", "clock_order", "acceptance"), "capture report")
    require(value["schema"] == CAPTURE and is_sha(capture_sha)
            and value["capture_sha256"] == capture_sha, f"report.schema {value.get('schema')!r} and report.capture_sha256 {value.get('capture_sha256')!r}: capture identity mismatch; expected {CAPTURE!r} and the pinned 64-hex raw capture digest")
    require(value["observed_scope"] == "CAPTURED_CENTRAL_UDP_REPORTS_NOT_INDEPENDENT_GPIO_READBACK"
            and value["producer_authenticity"] == "NOT_ESTABLISHED"
            and value["clock_order"] == "SEQUENCE_ONLY" and value["acceptance"] == "NOT RUN",
            "unsupported observation or authority scope")
    rounds = value["rounds"]
    require(type(rounds) is list and len(rounds) <= MAX_ROUNDS and type(value["completed_rounds"]) is int
            and len(rounds) == value["completed_rounds"]
            and type(value["trailing_round_incomplete"]) is bool, f"report.rounds/completed_rounds/trailing_round_incomplete: invalid round inventory; expected a list of at most {MAX_ROUNDS} rounds whose length equals completed_rounds, plus a bool trailing_round_incomplete")
    for seq, row in enumerate(rounds, 1):
        exact(row, ("sequence", "all_zones_observed", "warning", "zones"), "round")
        require(type(row["sequence"]) is int and row["sequence"] == seq
                and type(row["all_zones_observed"]) is bool and type(row["warning"]) is bool,
                "invalid round sequence or summary")
        zones = row["zones"]
        require(type(zones) is list and len(zones) == len(ROLES), f"round[{seq}].zones is {type(zones).__name__} of {len(zones) if type(zones) is list else 0} entries: invalid zone inventory; expected one zone per ROLES position ({len(ROLES)})")
        for role, zone in zip(ROLES, zones):
            exact(zone, ("id", "button", "quality", "led"), "zone")
            require(zone["id"] == role and zone["quality"] in ("valid", "unavailable"), "invalid zone identity or quality")
            if zone["quality"] == "unavailable":
                require(zone["button"] is None and zone["led"] is None, "unavailable zone carried values")
            else:
                require(bit(zone["button"]), f"round[{seq}].zones[{role}].button {zone['button']!r}: invalid button sample; expected 0 or 1 while the zone quality is valid")
                exact(zone["led"], ("command", "acknowledged"), "LED report")
                require(bit(zone["led"]["command"]) and type(zone["led"]["acknowledged"]) is bool,
                        f"round[{seq}].zones[{role}].led.command/led.acknowledged: invalid LED report; expected led.command of 0 or 1 and a bool led.acknowledged")
        complete = all(zone["quality"] == "valid" for zone in zones)
        warning = complete and bool(zones[0]["button"] or zones[1]["button"])
        require(row["all_zones_observed"] == complete and row["warning"] == warning,
                f"round[{seq}].all_zones_observed/warning: contradictory capture summary; expected both to follow from the zone qualities and button values")
        for zone in zones:
            if zone["led"] is not None:
                command = int(warning) if zone["id"] == "cabin" else zone["button"]
                require(zone["led"]["command"] == (command if complete else 0), f"round[{seq}].zones[zone.id].led.command: contradictory LED command; expected the warning bit for cabin, the zone button elsewhere, and 0 while any zone is unavailable")
    return value


def observed(row, zone, field):
    if zone is None:
        return row[field.replace("-", "_")]
    value = row["zones"][ROLES.index(zone)]
    if field in ("button", "quality"):
        return value[field]
    return None if value["led"] is None else value["led"][field.removeprefix("led-")]


def evaluate(scenario_bytes, scenario_sha, report_bytes, report_sha, capture_sha):
    plan = scenario(scenario_bytes, scenario_sha)
    capture = report(report_bytes, report_sha, capture_sha)
    results = []
    for check in plan["checks"]:
        seq = check["sequence"]
        if seq > len(capture["rounds"]):
            result = {"status": "NOT_OBSERVED", "actual": None, "observed": False, "report_pointer": None}
        else:
            row = capture["rounds"][seq - 1]
            zone, field = check["zone"], check["field"]
            actual = observed(row, zone, field)
            pointer = "/rounds/" + str(seq - 1)
            if zone is None:
                pointer += "/" + field.replace("-", "_")
            else:
                pointer += "/zones/" + str(ROLES.index(zone))
                pointer += ("/" + field if field in ("button", "quality")
                            else "/led" if row["zones"][ROLES.index(zone)]["led"] is None
                            else "/led/" + field.removeprefix("led-"))
            expected = check["expected"]
            result = {"status": "MATCH" if type(actual) is type(expected) and actual == expected else "MISMATCH",
                      "actual": actual, "observed": True, "report_pointer": pointer}
        results.append({**check, **result})
    counts = {status: sum(item["status"] == status for item in results)
              for status in ("MATCH", "MISMATCH", "NOT_OBSERVED")}
    verdict = "MISMATCH" if counts["MISMATCH"] else "INCOMPLETE" if counts["NOT_OBSERVED"] else "MATCH"
    return {"schema": "zarc.genesis-scenario-result/1", "scenario_id": plan["id"],
            "scenario_sha256": scenario_sha, "report_sha256": report_sha,
            "reported_capture_sha256": capture_sha, "verdict": verdict, "counts": counts,
            "checks": results, "scope": "PINNED_REPORT_CHECKPOINT_COMPARISON_ONLY",
            "raw_capture_parity": "NOT_ESTABLISHED", "producer_authenticity": "NOT_ESTABLISHED",
            "clock_order": "SEQUENCE_ONLY", "acceptance": "NOT RUN"}


def read(path, maximum):
    require(path.is_file() and not path.is_symlink(), "regular input file required")
    with path.open("rb") as stream:
        return stream.read(maximum + 1)


def main():
    parser = argparse.ArgumentParser(prog=__name__, description=__doc__)
    parser.add_argument("--scenario", type=Path, required=True)
    parser.add_argument("--scenario-sha256", required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--report-sha256", required=True)
    parser.add_argument("--capture-sha256", required=True, help="independently obtained raw capture identity")
    args = parser.parse_args()
    try:
        result = evaluate(read(args.scenario, MAX_SCENARIO), args.scenario_sha256,
                          read(args.report, MAX_REPORT), args.report_sha256, args.capture_sha256)
        print(json.dumps(result, sort_keys=True, allow_nan=False))
        return 0 if result["verdict"] == "MATCH" else 2
    except (ValueError, OSError, TypeError) as error:
        print("Genesis scenario refused: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
