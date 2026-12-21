"""Exact-configuration capability evidence reconciliation (PL-010)."""
# SPDX-License-Identifier: Apache-2.0
import re

from engineering.local_exchange.serialization import sha256_object

GATES = ("software", "simulation", "physical", "independent")
STATES = ("PASS", "FAIL", "UNAVAILABLE", "NOT RUN")
IDENTITY = ("family", "board", "board_revision", "profile", "transport", "os",
            "os_version", "toolchain", "toolchain_version", "capability",
            "source_commit", "configuration_sha256", "image_sha256",
            "driver_sha256", "application_sha256")
MAX_RECORDS = 4096


def digest(value):
    return sha256_object(value)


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


CLAIM_STATES = ("CANDIDATE", "SIMULATED", "PHYSICALLY_VALIDATED", "INDEPENDENTLY_QUALIFIED")
STATE_RANK = {state: index + 1 for index, state in enumerate(CLAIM_STATES)}
DEP_STATUSES = ("HOLD", "REVIEW_INPUT_PRESENT")


def _reported_state(row):
    """Highest gate state actually reported PASS, never an inherited claim."""
    if row["open_required_gates"] or any(
            gate["reported_verdict"] == "FAIL" for gate in row["gates"].values()):
        return "HOLD"
    state = "CANDIDATE"
    for gate, label in (("simulation", "SIMULATED"),
                        ("physical", "PHYSICALLY_VALIDATED"),
                        ("independent", "INDEPENDENTLY_QUALIFIED")):
        if row["gates"][gate]["reported_verdict"] == "PASS":
            state = label
    return state


def build_release_support_statement(maturity, dependency_review, partner_claims):
    """Reconcile exact-configuration maturity with dependency limitations and claims.

    The statement separates candidate, simulated, physically validated and
    independently qualified results per exact configuration, refuses any
    partner claim that exceeds the reported state or names an unallocated
    configuration, and carries held dependency limitations. It never grants
    publication authority: an authorized release statement remains an owner
    decision outside this module.
    """
    _fields(maturity, ("record", "record_sha256"))
    _hex(maturity["record_sha256"])
    report = maturity["record"]
    _fields(report, ("schema", "release", "plan_sha256", "evidence_sha256", "rows",
                     "result", "authority_verified", "publication_authority", "acceptance"))
    if (report["schema"] != "zarc.capability-maturity-report/1"
            or report["authority_verified"] is not False
            or report["publication_authority"] is not False
            or digest(report) != maturity["record_sha256"]):
        raise ValueError("invalid or stale maturity report")
    _name(report["release"])
    _hex(report["plan_sha256"])
    _hex(report["evidence_sha256"])
    if type(report["rows"]) is not list or not report["rows"]:
        raise ValueError("invalid maturity rows")
    _fields(dependency_review, ("dependencies",))
    if type(dependency_review["dependencies"]) is not list:
        raise ValueError("invalid dependency inventory")
    limitations = []
    for row in dependency_review["dependencies"]:
        _fields(row, ("id", "status"))
        _name(row["id"])
        if row["status"] not in DEP_STATUSES:
            raise ValueError("invalid dependency review status")
        if row["status"] == "HOLD":
            limitations.append(row["id"])
    if type(partner_claims) is not list:
        raise ValueError("invalid partner claim inventory")
    targets = {}
    for row in report["rows"]:
        _fields(row, ("identity", "required_gates", "gates", "open_required_gates",
                      "reported_state", "authority_verified", "publication_authority",
                      "acceptance"))
        key = _identity(row["identity"])
        if key in targets:
            raise ValueError("duplicate maturity target")
        targets[key] = {"identity": dict(row["identity"]),
                        "reported_state": _reported_state(row),
                        "open_required_gates": list(row["open_required_gates"])}
    claims, refused = [], 0
    for claim in partner_claims:
        _fields(claim, ("partner", "identity", "claimed_state"))
        _name(claim["partner"])
        if claim["claimed_state"] not in STATE_RANK:
            raise ValueError("invalid claimed state")
        key = _identity(claim["identity"])
        target = targets.get(key)
        entry = {"partner": claim["partner"], "identity": dict(claim["identity"]),
                 "claimed_state": claim["claimed_state"]}
        if target is None:
            entry["status"], entry["reason"] = "REFUSED", "unallocated configuration"
        elif target["reported_state"] == "HOLD":
            entry["status"], entry["reason"] = "REFUSED", "configuration held open"
        elif STATE_RANK[claim["claimed_state"]] > STATE_RANK[target["reported_state"]]:
            entry["status"], entry["reason"] = "REFUSED", "unsupported claim"
        else:
            entry["status"], entry["reason"] = "CONSISTENT", None
        if entry["status"] == "REFUSED":
            refused += 1
        claims.append(entry)
    held = any(target["reported_state"] == "HOLD" for target in targets.values())
    return {
        "schema": "zarc.release-support-statement/1",
        "release": report["release"],
        "plan_sha256": report["plan_sha256"],
        "evidence_sha256": report["evidence_sha256"],
        "maturity_record_sha256": maturity["record_sha256"],
        "targets": [targets[key] for key in sorted(targets)],
        "dependency_limitations": sorted(set(limitations)),
        "claims": claims,
        "refused_claims": refused,
        "statement_state": "HOLD" if held or limitations or refused else "RECONCILED",
        "evd002_partner_claim_consistency": "CHECKED",
        "publication_authority": False, "authority_verified": False,
        "acceptance": "NOT RUN",
        "limitations": ["Reconciles reported gate states only; it is not an authorized "
                        "release support statement and grants no publication authority.",
                        "Dependency limitations are caller-supplied review statuses, "
                        "not independently re-verified."],
    }
