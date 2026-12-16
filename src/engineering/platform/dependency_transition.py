# SPDX-License-Identifier: Apache-2.0
"""Deterministic dependency discontinuation disposition from pinned review inputs."""
from datetime import date
import re
from engineering.local_exchange.serialization import sha256_object
from engineering.services.composition import is_valid_identifier, validate_exact_fields

MAX_ITEMS = 128
PIN = re.compile(r"[0-9a-f]{64}")
DEPENDENCY = re.compile(r"DEP-[0-9]{3}")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def pin(value):
    return isinstance(value, str) and PIN.fullmatch(value) is not None


def identifier(value):
    return is_valid_identifier(value)


def text(value):
    return isinstance(value, str) and 1 <= len(value) <= 512 and value.isprintable() and bool(value.strip())


def day(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value), "invalid date")
    return date.fromisoformat(value)


def identities(items, *, nonempty=False):
    return (type(items) is list and (not nonempty or bool(items)) and len(items) <= MAX_ITEMS
            and all(identifier(item) for item in items) and len(set(items)) == len(items))


def dependency_transition(inventory, notice, plans, *, expected_inventory_sha256,
                          expected_notice_sha256, expected_plans_sha256, as_of):
    """Report a review candidate; never approve a dependency or release.

    Configurations declare direct dependency and configuration-to-configuration
    edges. Transitive consumers are retained even if their own direct dependency
    inventory omits the withdrawn provider. External pins bind input identity,
    not authenticity, support contracts, independence, or commercial approval.
    """
    now = day(as_of)
    for value, expected in ((inventory, expected_inventory_sha256),
                            (notice, expected_notice_sha256), (plans, expected_plans_sha256)):
        require(pin(expected) and sha256_object(value) == expected, "input fingerprint mismatch")
    validate_exact_fields(inventory, ("schema", "dependencies", "configurations"))
    require(inventory["schema"] == "zarc.dependency-transition-inventory/1", "invalid inventory schema")
    deps = inventory["dependencies"]
    configs = inventory["configurations"]
    require(type(deps) is dict and 1 <= len(deps) <= MAX_ITEMS
            and type(configs) is dict and 1 <= len(configs) <= MAX_ITEMS, "invalid inventory bounds")
    for key, row in deps.items():
        validate_exact_fields(row, ("version", "owner", "critical", "support", "evidence_sha256"))
        require(isinstance(key, str) and DEPENDENCY.fullmatch(key) and text(row["version"])
                and identifier(row["owner"]) and type(row["critical"]) is bool
                and row["support"] in ("SUPPORTED", "ENDED", "UNAVAILABLE", "UNKNOWN")
                and pin(row["evidence_sha256"]), "invalid dependency allocation")
    for key, row in configs.items():
        validate_exact_fields(row, ("owner", "depends_on", "providers", "maintenance", "verification"))
        require(identifier(key) and identifier(row["owner"]) and identities(row["depends_on"])
                and set(row["depends_on"]) <= set(configs) - {key}
                and identities(row["providers"]) and set(row["providers"]) <= set(deps)
                and text(row["maintenance"]) and identities(row["verification"], nonempty=True),
                "invalid configuration allocation")
    done = []
    while len(done) < len(configs):
        ready = sorted(key for key, row in configs.items() if key not in done and set(row["depends_on"]) <= set(done))
        require(bool(ready), "cyclic configuration dependencies")
        done.extend(ready)
    validate_exact_fields(notice, ("schema", "dependency", "version", "event", "effective",
                                  "source_sha256", "owner", "decision_due"))
    target = notice["dependency"]
    require(notice["schema"] == "zarc.dependency-discontinuation/1"
            and isinstance(target, str) and target in deps and deps[target]["critical"]
            and notice["version"] == deps[target]["version"] and notice["owner"] == deps[target]["owner"]
            and notice["event"] in ("SUPPORT_ENDED", "UNAVAILABLE")
            and pin(notice["source_sha256"]), "unallocated discontinuation")
    effective, due = day(notice["effective"]), day(notice["decision_due"])
    require(effective <= now and due >= effective, "invalid discontinuation dates")
    affected = set()
    for key in done:
        row = configs[key]
        if target in row["providers"] or affected.intersection(row["depends_on"]):
            affected.add(key)
    require(bool(affected), "no allocated affected configurations; inventory review required")
    require(type(plans) is dict and set(plans) <= affected, "unexpected disposition inventory")
    rows = []
    for key in sorted(affected):
        config = configs[key]
        row = {"configuration": key, "owner": config["owner"], "due": notice["decision_due"],
               "maintenance": config["maintenance"], "required_verification": sorted(config["verification"]),
               "direct": target in config["providers"],
               "affected_dependencies": sorted(affected.intersection(config["depends_on"])),
               "status": "HOLD", "reasons": [], "plan": None}
        reasons = row["reasons"]
        if now > due:
            reasons.append("DECISION_OVERDUE")
        plan = plans.get(key)
        if plan is None:
            reasons.append("MISSING_TRANSITION_PLAN")
        else:
            validate_exact_fields(plan, ("alternative", "migration_path", "verification", "customer_responsibility",
                                         "residual_risk", "feasibility_sha256", "owner"))
            require(plan["alternative"] is None or (isinstance(plan["alternative"], str)
                    and plan["alternative"] in deps and plan["alternative"] != target),
                    "invalid alternative provider")
            require(plan["owner"] == config["owner"] and text(plan["migration_path"])
                    and identities(plan["verification"]) and text(plan["residual_risk"])
                    and (plan["customer_responsibility"] is None or text(plan["customer_responsibility"]))
                    and (plan["feasibility_sha256"] is None or pin(plan["feasibility_sha256"])),
                    "invalid transition plan")
            row["plan"] = {**plan, "verification": sorted(plan["verification"])}
            alternative = plan["alternative"]
            if alternative is None or deps[alternative]["support"] != "SUPPORTED":
                reasons.append("ALTERNATIVE_UNAVAILABLE")
            if plan["feasibility_sha256"] is None:
                reasons.append("FEASIBILITY_UNVERIFIED")
            if not set(config["verification"]) <= set(plan["verification"]):
                reasons.append("REVERIFICATION_INCOMPLETE")
            if plan["customer_responsibility"] is None:
                reasons.append("CUSTOMER_RESPONSIBILITY_UNRESOLVED")
        if not reasons:
            row["status"] = "REVIEW_CANDIDATE"
        rows.append(row)
    report = {"schema": "zarc.dependency-transition-disposition/1", "as_of": as_of,
              "inventory_sha256": expected_inventory_sha256, "notice_sha256": expected_notice_sha256,
              "plans_sha256": expected_plans_sha256, "dependency": target,
              "dependency_owner": notice["owner"], "event": notice["event"],
              "affected_configurations": rows, "unaffected_configurations": sorted(set(configs)-affected),
              "decision": "HOLD" if any(r["status"] == "HOLD" for r in rows) else "REVIEW_CANDIDATE",
              "release_approved": False, "acceptance": "NOT RUN"}
    return {"record": report, "record_sha256": sha256_object(report)}
