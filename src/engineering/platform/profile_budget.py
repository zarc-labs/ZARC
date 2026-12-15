# SPDX-License-Identifier: Apache-2.0
"""Configuration-bound profile budget admission candidate (ZARC-ADOPT-053).

This evaluates declared, pinned inputs. It does not authenticate approvers,
calibrate instruments, prove provenance, or authorize product deployment.
"""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re

MAX = (1 << 63) - 1
METRICS = {
    "startup": ("ns", "MAX", True),
    "ram": ("bytes", "MAX", False),
    "flash": ("bytes", "MAX", False),
    "cpu": ("ppm", "MAX", False),
    "latency": ("ns", "MAX", True),
    "jitter": ("ns", "MAX", True),
    "energy": ("uJ", "MAX", True),
    "headroom": ("ppm", "MIN", False),
}
SIZE = ("ram", "flash")
ENVIRONMENTS = ("HOST", "SIL", "PHYSICAL")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(value):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def identity(value):
    return type(value) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}", value) is not None


def quantity(value, maximum=MAX):
    return type(value) is int and 0 <= value <= maximum


def fields(value, expected, message):
    require(type(value) is dict and set(value) == set(expected), message)


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=False, allow_nan=False).encode("utf-8")).hexdigest()


def read_pinned(path, pin):
    path = Path(path)
    require(digest(pin) and path.is_file() and not path.is_symlink(),
            "pinned regular input required")
    with path.open("rb") as stream:
        raw = stream.read(1024 * 1024 + 1)
    require(len(raw) <= 1024 * 1024 and sha256(raw).hexdigest() == pin,
            "budget input size or digest mismatch")
    def unique(pairs):
        obj = {}
        for key, value in pairs:
            require(key not in obj, "duplicate JSON field")
            obj[key] = value
        return obj
    return json.loads(raw, object_pairs_hook=unique)


def evaluate(plan, approval, measurements):
    """Return a detached, fail-closed candidate verdict without asserting acceptance."""
    fields(plan, ("schema", "profile", "target", "configuration_sha256",
                  "workload_sha256", "metrics"), "invalid budget plan")
    require(plan["schema"] == "zarc.profile-budget/1"
            and identity(plan["profile"]) and identity(plan["target"])
            and digest(plan["configuration_sha256"]) and digest(plan["workload_sha256"]),
            "invalid profile binding")
    plan_id = fingerprint(plan)
    require(type(plan["metrics"]) is dict and set(plan["metrics"]) <= set(METRICS),
            "unknown budget metric")
    for metric, budget in plan["metrics"].items():
        unit, direction, physical = METRICS[metric]
        require(type(budget) is dict and type(budget.get("applicable")) is bool,
                "explicit applicability required")
        if not budget["applicable"]:
            fields(budget, ("applicable", "owner", "reason"), "invalid exclusion")
            require(identity(budget["owner"]) and type(budget["reason"]) is str
                    and 1 <= len(budget["reason"].strip()) <= 512,
                    "exclusion requires accountable justification")
            continue
        required = {"applicable", "owner", "unit", "limit", "method"}
        if metric in SIZE:
            required.add("regression")
        fields(budget, required, "invalid budget allocation")
        maximum = 1000000 if unit == "ppm" else MAX
        require(budget["unit"] == unit and quantity(budget["limit"], maximum)
                and identity(budget["owner"]) and identity(budget["method"]),
                "invalid allocation quantity, unit, owner or method")
        if metric in SIZE:
            baseline = budget["regression"]
            fields(baseline, ("configuration_sha256", "artifact_sha256", "bytes",
                              "maximum_growth_bytes"), "invalid size regression baseline")
            require(digest(baseline["configuration_sha256"]) and digest(baseline["artifact_sha256"])
                    and quantity(baseline["bytes"]) and quantity(baseline["maximum_growth_bytes"])
                    and baseline["bytes"] + baseline["maximum_growth_bytes"] <= MAX,
                    "invalid size baseline")
    approved = False
    if approval is not None:
        fields(approval, ("schema", "plan_sha256", "decision", "approver", "record_id"),
               "invalid approval")
        require(approval["schema"] == "zarc.profile-budget-approval/1"
                and digest(approval["plan_sha256"])
                and approval["decision"] in ("APPROVED", "REJECTED")
                and identity(approval["approver"]) and identity(approval["record_id"]),
                "invalid declared approval")
        approved = approval["decision"] == "APPROVED" and approval["plan_sha256"] == plan_id
    by_metric = {}
    if measurements is not None:
        fields(measurements, ("schema", "plan_sha256", "configuration_sha256",
                              "workload_sha256", "target", "records"), "invalid measurements")
        require(measurements["schema"] == "zarc.profile-budget-measurements/1"
                and measurements["plan_sha256"] == plan_id
                and all(measurements[k] == plan[k] for k in
                        ("configuration_sha256", "workload_sha256", "target")),
                "measurement scope mismatch")
        require(type(measurements["records"]) is list and len(measurements["records"]) <= len(METRICS),
                "invalid measurement inventory")
        for row in measurements["records"]:
            fields(row, ("metric", "unit", "method", "environment", "artifact_sha256",
                         "lower", "upper"), "invalid measurement row")
            metric = row["metric"]
            require(type(metric) is str and metric in METRICS and metric not in by_metric
                    and metric in plan["metrics"] and plan["metrics"][metric]["applicable"],
                    "duplicate or unallocated measurement")
            budget = plan["metrics"][metric]
            maximum = 1000000 if budget["unit"] == "ppm" else MAX
            require(row["unit"] == budget["unit"] and row["method"] == budget["method"]
                    and row["environment"] in ENVIRONMENTS and digest(row["artifact_sha256"])
                    and quantity(row["lower"], maximum) and quantity(row["upper"], maximum)
                    and row["lower"] <= row["upper"], "measurement units, method or bounds mismatch")
            by_metric[metric] = row
    rows = []
    for metric, (unit, direction, physical) in METRICS.items():
        budget = plan["metrics"].get(metric)
        evidence = by_metric.get(metric)
        result = {"metric": metric, "unit": unit, "direction": direction,
                  "allocation": budget, "measurement": evidence,
                  "regression": "NOT APPLICABLE", "verdict": "MISSING_ALLOCATION"}
        if budget is not None:
            if not budget["applicable"]:
                result["verdict"] = "DECLARED_EXCLUDED" if approved else "UNAPPROVED_ALLOCATION"
            elif not approved:
                result["verdict"] = "UNAPPROVED_ALLOCATION"
            elif evidence is None:
                result["verdict"] = "MISSING_MEASUREMENT"
            else:
                lo, hi, limit = evidence["lower"], evidence["upper"], budget["limit"]
                exceeded = lo > limit if direction == "MAX" else hi < limit
                within = hi <= limit if direction == "MAX" else lo >= limit
                result["verdict"] = "EXCEEDED" if exceeded else "WITHIN" if within else "UNCERTAIN"
                if metric in SIZE:
                    baseline = budget["regression"]
                    allowed = baseline["bytes"] + baseline["maximum_growth_bytes"]
                    result["regression"] = ("EXCEEDED" if lo > allowed else
                                            "WITHIN" if hi <= allowed else "UNCERTAIN")
                    if result["regression"] == "EXCEEDED":
                        result["verdict"] = "EXCEEDED"
                    elif result["regression"] == "UNCERTAIN" and result["verdict"] == "WITHIN":
                        result["verdict"] = "UNCERTAIN"
                if physical and evidence["environment"] != "PHYSICAL" and result["verdict"] == "WITHIN":
                    result["verdict"] = "PHYSICAL_EVIDENCE_REQUIRED"
        rows.append(result)
    applicable = [row for row in rows if row["allocation"] is not None
                  and row["allocation"]["applicable"]]
    eligible = (approved and bool(applicable)
                and all(row["verdict"] in ("WITHIN", "DECLARED_EXCLUDED") for row in rows))
    status = "CANDIDATE_WITHIN_BUDGET" if eligible else (
        "EXCEEDED" if any(row["verdict"] == "EXCEEDED" for row in rows) else "BLOCKED")
    report = {"schema": "zarc.profile-budget-result/1", "requirement": "ZARC-ADOPT-053",
              "profile": plan["profile"], "target": plan["target"], "plan_sha256": plan_id,
              "configuration_sha256": plan["configuration_sha256"],
              "workload_sha256": plan["workload_sha256"],
              "declared_approval": approval, "approval_matches_plan": approved,
              "metrics": rows, "status": status, "approval_authentication": "NOT ASSERTED",
              "measurement_provenance": "NOT ASSERTED", "physical_qualification": "NOT RUN",
              "deployment_authority": False, "acceptance": "NOT RUN"}
    # Callers can reuse their input records; the returned digest binds this snapshot.
    report = deepcopy(report)
    return {"record": report, "sha256": fingerprint(report)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--plan-sha256", required=True)
    parser.add_argument("--approval", type=Path)
    parser.add_argument("--approval-sha256")
    parser.add_argument("--measurements", type=Path)
    parser.add_argument("--measurements-sha256")
    args = parser.parse_args()
    for path, pin in ((args.approval, args.approval_sha256),
                      (args.measurements, args.measurements_sha256)):
        if bool(path) != bool(pin):
            parser.error("optional input and its digest must be supplied together")
    try:
        result = evaluate(read_pinned(args.plan, args.plan_sha256),
                          read_pinned(args.approval, args.approval_sha256) if args.approval else None,
                          read_pinned(args.measurements, args.measurements_sha256) if args.measurements else None)
    except (ValueError, OSError, RecursionError, TypeError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    return 0 if result["record"]["status"] == "CANDIDATE_WITHIN_BUDGET" else 1


if __name__ == "__main__":
    raise SystemExit(main())
