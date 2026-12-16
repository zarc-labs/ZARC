"""Exact-configuration capability evidence reconciliation (PL-010)."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import re

GATES = ("software", "simulation", "physical", "independent")
STATES = ("PASS", "FAIL", "UNAVAILABLE", "NOT RUN")
IDENTITY = ("family", "board", "board_revision", "profile", "transport", "os",
            "os_version", "toolchain", "toolchain_version", "capability",
            "source_commit", "configuration_sha256", "image_sha256",
            "driver_sha256", "application_sha256")
MAX_RECORDS = 4096


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                    ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def _fields(value, expected):
    if type(value) is not dict or set(value) != set(expected):
        raise ValueError("unexpected record fields")


def _hex(value, size=64):
    if type(value) is not str or re.fullmatch(r"[a-f0-9]{%d}" % size, value) is None:
        raise ValueError("invalid digest")


def _name(value):
    if type(value) is not str or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+/-]{0,119}", value) is None:
        raise ValueError("invalid identity")


def _identity(value):
    _fields(value, IDENTITY)
    for field in IDENTITY:
        if field == "source_commit":
            _hex(value[field], 40)
        elif field.endswith("_sha256"):
            _hex(value[field])
        else:
            _name(value[field])
    return tuple(value[field] for field in IDENTITY)


def reconcile_capabilities(plan, evidence, *, plan_sha256, evidence_sha256):
    """Match only exact configurations, preserving separate declared gate states.

    Pins bind supplied records, not the authority of their producer. This
    reconciler deliberately grants neither publication nor qualification.
    """
    _fields(plan, ("schema", "release", "targets"))
    _fields(evidence, ("schema", "records"))
    if (plan["schema"] != "zarc.capability-plan/1"
            or evidence["schema"] != "zarc.capability-evidence/1"):
        raise ValueError("unsupported schema")
    _name(plan["release"])
    _hex(plan_sha256)
    _hex(evidence_sha256)
    if (type(plan["targets"]) is not list or not 1 <= len(plan["targets"]) <= MAX_RECORDS
            or type(evidence["records"]) is not list
            or len(evidence["records"]) > MAX_RECORDS * len(GATES)):
        raise ValueError("invalid inventory size")
    targets = {}
    for target in plan["targets"]:
        _fields(target, ("identity", "required_gates"))
        key = _identity(target["identity"])
        required = target["required_gates"]
        if (type(required) is not list or not required or len(required) > len(GATES)
                or any(type(g) is not str or g not in GATES for g in required)
                or len(set(required)) != len(required) or "software" not in required
                or key in targets):
            raise ValueError("invalid or duplicate target allocation")
        targets[key] = target

    records = {}
    for record in evidence["records"]:
        _fields(record, ("identity", "gate", "verdict", "evidence_sha256", "origin"))
        key = _identity(record["identity"])
        gate, state = record["gate"], record["verdict"]
        if gate not in GATES or state not in STATES or key not in targets:
            raise ValueError("unallocated configuration or invalid gate")
        _name(record["origin"])
        if state in ("PASS", "FAIL"):
            _hex(record["evidence_sha256"])
        elif record["evidence_sha256"] is not None:
            raise ValueError("unexecuted gate cannot cite execution verdict")
        if (key, gate) in records:
            raise ValueError("duplicate exact gate record")
        records[key, gate] = record
    if digest(plan) != plan_sha256 or digest(evidence) != evidence_sha256:
        raise ValueError("input pin mismatch")

    rows = []
    for key, target in sorted(targets.items()):
        gates = {}
        for gate in GATES:
            record = records.get((key, gate))
            gates[gate] = ({"reported_verdict": "NOT RUN", "evidence_sha256": None,
                            "origin": None} if record is None else
                           {"reported_verdict": record["verdict"],
                            "evidence_sha256": record["evidence_sha256"],
                            "origin": record["origin"]})
        gaps = [gate for gate in GATES if gate in target["required_gates"]
                and gates[gate]["reported_verdict"] != "PASS"]
        rows.append({"identity": dict(target["identity"]),
                     "required_gates": [g for g in GATES if g in target["required_gates"]],
                     "gates": gates, "open_required_gates": gaps,
                     "reported_state": "HOLD" if gaps else "REPORTED_GATES_PASS",
                     "authority_verified": False, "publication_authority": False,
                     "acceptance": "NOT RUN"})
    report = {"schema": "zarc.capability-maturity-report/1", "release": plan["release"],
              "plan_sha256": plan_sha256, "evidence_sha256": evidence_sha256,
              "rows": rows, "result": "HOLD" if any(r["open_required_gates"] for r in rows)
              else "REPORTED_GATES_PASS",
              "authority_verified": False, "publication_authority": False,
              "acceptance": "NOT RUN"}
    return {"record": report, "record_sha256": digest(report)}
