# SPDX-License-Identifier: Apache-2.0
"""Configuration-bound review inputs; never an independent safety decision."""
from copy import deepcopy
import hashlib
import json
import re

STAGES = ("reset", "startup", "update", "shutdown")
MAX_SLOTS = 512
MAX_BYTES = 16 * 1024 * 1024
MAX_TOTAL_BYTES = 64 * 1024 * 1024


def require(ok, message):
    if not ok:
        raise ValueError(message)


def exact(value, fields):
    require(type(value) is dict and set(value) == set(fields), "invalid fields")


def pin(value, length=64):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{%d}" % length, value) is not None


def identifier(value):
    return type(value) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value) is not None


def description(value):
    return type(value) is str and 0 < len(value) <= 4096 and bool(value.strip())


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def risks(value):
    require(type(value) is list and len(value) <= 64 and all(description(v) for v in value),
            "invalid unresolved risks")
    return bool(value)


def build(configuration, records, artifacts, *, source_commit, expected_configuration_sha256):
    """Resolve selected inventory slots and evidence bytes to exact configuration/revision.

    Inventory completeness, tool impact/detection decisions, substantive analysis,
    actual authorization and independence require accountable external review.
    No result from this evaluator authorizes a tool or vehicle function.
    """
    exact(configuration, ("id", "tools", "functions", "lifecycle_items"))
    require(identifier(configuration["id"]) and pin(source_commit, 40)
            and pin(expected_configuration_sha256), "invalid scope identity")
    slots = {}
    for kind, field, extra, stages in (
            ("tool", "tools", ("version", "tool_sha256"), ("assessment",)),
            ("function", "functions", ("kind",), ("assessment",)),
            ("lifecycle", "lifecycle_items", (), STAGES)):
        items = configuration[field]
        require(type(items) is list and len(items) <= MAX_SLOTS, "invalid inventory")
        for item in items:
            exact(item, ("id", "owner", "due_gate") + extra)
            require(all(identifier(item[k]) for k in ("id", "owner", "due_gate")),
                    "invalid allocation")
            if kind == "tool":
                require(description(item["version"]) and pin(item["tool_sha256"]), "invalid tool identity")
            if kind == "function":
                require(item["kind"] in ("sensing", "perception", "judgment"), "invalid function kind")
            for stage in stages:
                key = (kind, item["id"], stage)
                require(key not in slots and len(slots) < MAX_SLOTS, "duplicate or excessive inventory")
                slots[key] = item
    require(fingerprint(configuration) == expected_configuration_sha256, "configuration mismatch")
    require(type(artifacts) is dict and len(artifacts) <= 2 * len(slots)
            and all(pin(k) and type(v) is bytes and 0 < len(v) <= MAX_BYTES
                    for k, v in artifacts.items()), "invalid artifact inventory")
    require(sum(map(len, artifacts.values())) <= MAX_TOTAL_BYTES, "artifact budget exceeded")
    require(all(hashlib.sha256(v).hexdigest() == k for k, v in artifacts.items()), "artifact mismatch")
    require(type(records) is list and len(records) <= len(slots), "invalid record inventory")
    supplied, used = {}, set()

    def evidence(value):
        if value is None:
            return False
        require(pin(value) and value in artifacts, "unresolved artifact")
        used.add(value)
        return True

    for record in records:
        exact(record, ("kind", "id", "stage", "source_commit", "configuration_sha256", "details"))
        key = (record["kind"], record["id"], record["stage"])
        require(all(type(v) is str for v in key) and key in slots and key not in supplied,
                "unexpected or duplicate review slot")
        require(record["source_commit"] == source_commit
                and record["configuration_sha256"] == expected_configuration_sha256, "record scope mismatch")
        d = record["details"]
        if key[0] == "tool":
            exact(d, ("impact", "detection", "qualification", "rationale", "assessment_evidence",
                      "validation_result", "validation_evidence"))
            require(d["impact"] in ("POSSIBLE", "NO_IDENTIFIED_IMPACT", "UNDETERMINED")
                    and d["detection"] in ("SUPPORTED", "NOT_SUPPORTED", "UNDETERMINED")
                    and d["qualification"] in ("REQUIRED", "NOT_REQUIRED", "UNDETERMINED")
                    and d["validation_result"] in ("PASS", "FAIL", "NOT RUN", "NOT REQUIRED")
                    and description(d["rationale"]), "invalid tool assessment")
            assessment = evidence(d["assessment_evidence"])
            validation = evidence(d["validation_evidence"])
            require((d["validation_result"] in ("PASS", "FAIL")) == validation,
                    "validation result/evidence mismatch")
            clear = (assessment and "UNDETERMINED" not in (d["impact"], d["detection"], d["qualification"])
                     and ((d["qualification"] == "REQUIRED" and d["validation_result"] == "PASS")
                          or (d["qualification"] == "NOT_REQUIRED" and d["validation_result"] == "NOT REQUIRED"
                              and (d["impact"] == "NO_IDENTIFIED_IMPACT" or d["detection"] == "SUPPORTED"))))
        elif key[0] == "function":
            exact(d, ("operating_domain", "insufficiencies", "misuse_applicability", "misuse_rationale",
                      "interface_evidence", "diagnostic_evidence", "unresolved_risks"))
            require(all(description(d[k]) for k in ("operating_domain", "insufficiencies", "misuse_rationale"))
                    and d["misuse_applicability"] in ("APPLICABLE", "NOT_APPLICABLE", "UNDETERMINED"),
                    "invalid intended-functionality analysis")
            interface, diagnostic = evidence(d["interface_evidence"]), evidence(d["diagnostic_evidence"])
            opened = risks(d["unresolved_risks"])
            clear = interface and diagnostic and not opened and d["misuse_applicability"] != "UNDETERMINED"
        else:
            exact(d, ("hazard_analysis", "fault_response", "evidence", "unresolved_risks"))
            require(description(d["hazard_analysis"]) and description(d["fault_response"]),
                    "invalid lifecycle analysis")
            available, opened = evidence(d["evidence"]), risks(d["unresolved_risks"])
            clear = available and not opened
        supplied[key] = (deepcopy(d), "REVIEW_REQUIRED" if clear else "HOLD")
    require(used == set(artifacts), "unallocated artifact")
    rows = []
    for key, item in sorted(slots.items()):
        details, state = supplied.get(key, (None, "MISSING"))
        rows.append(dict(kind=key[0], id=key[1], stage=key[2], owner=item["owner"],
                         due_gate=item["due_gate"], details=details, state=state))
    summary = {}
    for kind in ("tool", "function", "lifecycle"):
        states = [r["state"] for r in rows if r["kind"] == kind]
        summary[kind] = ("NO_SCOPE_DECLARED" if not states else
                         "REVIEW_REQUIRED" if all(s == "REVIEW_REQUIRED" for s in states) else "HOLD")
    report = dict(schema="zarc.assurance-review/1", source_commit=source_commit,
                  configuration_sha256=expected_configuration_sha256, rows=rows, summary=summary,
                  independent_review="NOT RUN", acceptance="NOT RUN", authority_granted=False)
    return {**report, "report_sha256": fingerprint(report)}
