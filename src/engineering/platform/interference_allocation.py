"""Declared freedom-from-interference allocation review for mixed-criticality partitions."""
# SPDX-License-Identifier: Apache-2.0

SCHEMA = "zarc.interference-allocation/1"
RESOURCES = ("timing", "memory", "dma_channel", "accelerator", "power", "reset")
CRITICALITY = ("QM", "ASIL_A", "ASIL_B", "ASIL_C", "ASIL_D")
SHARED_RESOURCES = ("power", "reset")
MODES = ("EXCLUSIVE", "SHARED", "ARBITRATED")
MAX_PARTITIONS = 32


def _rank(value):
    return CRITICALITY.index(value) if value in CRITICALITY else -1


def review_interference(partitions, *, policy, now_ms):
    """Review declared resource partitions for exclusive, timing and arbitration conflicts.

    Partitions, criticality ranks and budgets are caller-declared; this module
    performs no scheduling, no measurement on target hardware and grants no
    freedom-from-interference claim. An independent analysis must accept or exclude
    the configuration, which stays with ZARC-ASR-002.
    """
    if not isinstance(policy, dict) or set(policy) != {
            "schema", "policy_ref", "criticality_order", "required_coverage", "max_partitions"}:
        raise ValueError("invalid interference policy fields")
    if (policy["schema"] != "zarc.interference-policy/1"
            or not isinstance(policy["policy_ref"], str) or not policy["policy_ref"].strip()
            or not isinstance(policy["criticality_order"], list)
            or not all(isinstance(v, str) and v in CRITICALITY for v in policy["criticality_order"])
            or len(set(policy["criticality_order"])) != len(policy["criticality_order"])
            or not isinstance(policy["required_coverage"], list)
            or not all(isinstance(v, str) and v in CRITICALITY for v in policy["required_coverage"])
            or type(policy["max_partitions"]) is not int
            or not 1 <= policy["max_partitions"] <= MAX_PARTITIONS
            or type(now_ms) is not int or now_ms < 0):
        raise ValueError("invalid interference policy")
    if not isinstance(partitions, list) or not 1 <= len(partitions) <= policy["max_partitions"]:
        raise ValueError("partition list outside the declared budget")
    reasons, claims, deadlines, seen = [], {}, [], set()
    for partition in partitions:
        if not isinstance(partition, dict) or set(partition) != {
                "partition_ref", "criticality", "allocations"}:
            raise ValueError("invalid partition fields")
        if (not isinstance(partition["partition_ref"], str) or not partition["partition_ref"].strip()
                or partition["partition_ref"] in seen
                or partition["criticality"] not in CRITICALITY
                or not isinstance(partition["allocations"], dict) or not partition["allocations"]):
            raise ValueError("invalid partition entry")
        seen.add(partition["partition_ref"])
        rank = _rank(partition["criticality"])
        for resource, allocation in partition["allocations"].items():
            if (not isinstance(allocation, dict)
                    or set(allocation) != {"mode", "budget", "deadline_ms"}
                    or resource not in RESOURCES or allocation["mode"] not in MODES
                    or type(allocation["budget"]) is not int or allocation["budget"] < 0
                    or allocation["deadline_ms"] is not None
                    and (type(allocation["deadline_ms"]) is not int or allocation["deadline_ms"] < 0)):
                raise ValueError("invalid resource allocation")
            if allocation["mode"] == "EXCLUSIVE":
                owner = claims.setdefault(resource, (rank, partition["partition_ref"]))
                if owner[0] != rank or owner[1] != partition["partition_ref"]:
                    reasons.append({"finding": "EXCLUSIVE_CONFLICT", "resource": resource,
                                    "partitions": sorted({owner[1], partition["partition_ref"]})})
            elif resource in SHARED_RESOURCES and allocation["mode"] == "SHARED":
                reasons.append({"finding": "SHARED_RESOURCE_WITHOUT_ARBITRATION",
                                "resource": resource, "partitions": [partition["partition_ref"]]})
            if resource == "timing" and allocation["mode"] in ("SHARED", "ARBITRATED") \
                    and allocation["deadline_ms"] is None:
                reasons.append({"finding": "SHARED_TIMING_UNDECLARED", "resource": resource,
                                "partitions": [partition["partition_ref"]]})
            if resource == "timing" and allocation["deadline_ms"] is not None:
                deadlines.append((rank, allocation["deadline_ms"], partition["partition_ref"]))
    for lower in deadlines:
        for higher in deadlines:
            if lower[0] < higher[0] and lower[1] < higher[1]:
                reasons.append({"finding": "TIMING_INVERSION", "resource": "timing",
                                "partitions": sorted({lower[2], higher[2]})})
    missing = sorted(set(policy["required_coverage"]) - {entry["criticality"] for entry in partitions})
    findings = sorted({(row["finding"], row["resource"]) for row in reasons})
    if reasons:
        state = "ARBITRATION_UNDECLARED" if all(
            row["finding"] == "SHARED_RESOURCE_WITHOUT_ARBITRATION" for row in reasons) else (
            "INTERFERENCE_DETECTED" if any(row["finding"] != "SHARED_TIMING_UNDECLARED"
                                           for row in reasons) else "TIMING_UNDECLARED")
    elif missing:
        state = "COVERAGE_INCOMPLETE"
    else:
        state = "ALLOCATED_NO_INTERFERENCE"
    return {"schema": SCHEMA, "policy_ref": policy["policy_ref"], "partition_count": len(partitions),
            "partitions": [dict(entry, allocations={name: dict(rule)
                                                    for name, rule in entry["allocations"].items()})
                           for entry in partitions],
            "findings": reasons, "finding_kinds": [list(kind) for kind in findings],
            "missing_criticality": missing, "state": state,
            "freedom_from_interference_demonstrated": False, "independent_analysis": "NOT RUN",
            "on_target_measurement": "NOT RUN", "physical_authority": False,
            "execution_authority": False, "deployment_authority": False, "acceptance": "NOT RUN"}
