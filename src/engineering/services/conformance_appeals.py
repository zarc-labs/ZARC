# SPDX-License-Identifier: Apache-2.0
"""Immutable conformance observation / appeal / reassessment chain (STD-038).

This is a governance record projection, not assessor qualification or a test
runner. Trusted pins, scheme versions and assessor allocations are supplied
by the accountable external owner.
"""
import re
from engineering.local_exchange.serialization import sha256_object

MAX_RECORDS = 4096
MAX_TICK = (1 << 63) - 1
VERDICTS = ("PASS", "FAIL", "INCONCLUSIVE", "NOT RUN")
SCHEME_FIELDS = {"schema", "specification", "harness", "oracle", "case",
                 "qualification_policy"}
FIELDS = {"schema", "kind", "case", "configuration", "scheme", "actor",
          "tick", "previous", "result", "observation", "rationale"}


def _pin(value):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def _id(value):
    return type(value) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value) is not None


def project_appeals(records, *, expected_head, schemes, assessors, appellants):
    if (type(records) is not list or not 1 <= len(records) <= MAX_RECORDS
            or not _pin(expected_head) or type(schemes) is not dict
            or not 1 <= len(schemes) <= 128
            or type(assessors) is not frozenset or type(appellants) is not frozenset
            or not 1 <= len(assessors) <= 128 or not 1 <= len(appellants) <= 128
            or not all(_id(x) for x in assessors | appellants)):
        raise ValueError("invalid externally allocated review scope")
    for pin, scheme in schemes.items():
        if (not _pin(pin) or type(scheme) is not dict or set(scheme) != SCHEME_FIELDS
                or scheme["schema"] != "zarc.conformance-scheme/1"
                or not all(_pin(scheme[key]) for key in SCHEME_FIELDS - {"schema"})
                or sha256_object(scheme) != pin):
            raise ValueError("scheme identity or edition mismatch")
    history = []
    previous, prior_tick, active = None, -1, None
    dispute, scope, specification = None, None, None
    for record in records:
        if (type(record) is not dict or set(record) != FIELDS
                or record["schema"] != "zarc.conformance-review/1"
                or not _id(record["case"]) or not _pin(record["configuration"])
                or not _pin(record["scheme"]) or record["scheme"] not in schemes
                or not _id(record["actor"]) or record["previous"] != previous
                or type(record["tick"]) is not int
                or not 0 <= record["tick"] <= MAX_TICK or record["tick"] < prior_tick
                or type(record["rationale"]) is not str
                or not 1 <= len(record["rationale"]) <= 1024
                or not record["rationale"].strip()):
            raise ValueError("invalid conformance review history")
        kind = record["kind"]
        this_scope = record["case"], record["configuration"]
        this_spec = schemes[record["scheme"]]["specification"]
        if scope is None:
            scope, specification = this_scope, this_spec
        if this_scope != scope or this_spec != specification:
            raise ValueError("different case, configuration or specification")
        if kind in ("OBSERVE", "REASSESS"):
            if (record["actor"] not in assessors or record["result"] not in VERDICTS
                    or not _pin(record["observation"])):
                raise ValueError("unallocated assessor or missing raw observation pin")
            if kind == "OBSERVE":
                if history:
                    raise ValueError("initial observation already recorded")
            elif (dispute is None or active is None
                  or record["actor"] == active["actor"]
                  or record["observation"] == active["observation"]):
                raise ValueError("reassessment requires open dispute and distinct assessor and evidence")
            active = dict(record)
            dispute = None
        elif kind == "APPEAL":
            if (active is None or dispute is not None or record["actor"] not in appellants
                    or record["scheme"] != active["scheme"] or record["result"] is not None
                    or record["observation"] != sha256_object(active)):
                raise ValueError("appeal must identify current observation")
            dispute = dict(record)
        elif kind == "WITHDRAW":
            if (active is None or record["actor"] not in assessors
                    or record["scheme"] != active["scheme"] or record["result"] is not None
                    or record["observation"] != sha256_object(active)):
                raise ValueError("withdrawal must identify current observation")
            active, dispute = None, None
        else:
            raise ValueError("unknown review action")
        previous, prior_tick = sha256_object(record), record["tick"]
        history.append(dict(record))
    if previous != expected_head:
        raise ValueError("review history differs from trusted head")
    status = "WITHDRAWN" if active is None else "DISPUTED" if dispute else "CURRENT"
    return {"status": status, "current": active, "appeal": dispute,
            "history": history, "head": previous, "acceptance": "NOT RUN",
            "assessor_qualification": "EXTERNAL", "recognition_authority": False}
