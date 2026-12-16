# SPDX-License-Identifier: Apache-2.0
"""Candidate public comment disposition and ballot-readiness records (STD-003)."""
from datetime import date
from hashlib import sha256
import json
import re


def require(condition, message):
    if not condition:
        raise ValueError(message)


def record(value, fields):
    require(type(value) is dict and set(value) == set(fields.split()), "invalid record fields")


def text(value):
    require(type(value) is str and bool(value.strip()) and value == value.strip(), "invalid text")
    return value


def identity(value):
    require(type(value) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", value), "invalid identity")
    return value


def digest(value):
    require(type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value), "invalid SHA-256")
    return value


def day(value):
    require(type(value) is str and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value), "invalid date")
    return date.fromisoformat(value)


def index(rows, fields):
    require(type(rows) is list, "records must be a list")
    result = {}
    for row in rows:
        record(row, fields)
        key = identity(row["id"])
        require(key not in result, "duplicate record ID")
        result[key] = row
    return result


def evaluate(cycle, comments, dispositions, appeals, *, as_of):
    """Return a deterministic public review register; never authorize a ballot."""
    record(cycle, "id draft_sha256 opened closed ballot_date")
    identity(cycle["id"])
    draft = digest(cycle["draft_sha256"])
    opened, closed, ballot, now = map(day, (cycle["opened"], cycle["closed"], cycle["ballot_date"], as_of))
    require(opened < closed <= ballot, "invalid review chronology")
    cm = index(comments, "id draft_sha256 received commenter statement substantive classification_rationale")
    ds = index(dispositions, "id draft_sha256 reviewer decision rationale date evidence_sha256")
    ap = index(appeals, "id draft_sha256 raised appellant rationale reviewer outcome decision_rationale decided evidence_sha256")
    require(set(ds) <= set(cm) and set(ap) <= set(cm), "unknown comment reference")
    rows = []
    holds = []
    if now < closed:
        holds.append("REVIEW_WINDOW_OPEN")
    for key, comment in sorted(cm.items()):
        require(digest(comment["draft_sha256"]) == draft, "comment draft mismatch")
        received = day(comment["received"])
        require(opened <= received <= min(closed, now), "comment outside review window")
        identity(comment["commenter"])
        text(comment["statement"])
        require(type(comment["substantive"]) is bool, "explicit classification required")
        text(comment["classification_rationale"])
        reasons = []
        disposition = ds.get(key)
        appeal = ap.get(key)
        if disposition is None:
            if comment["substantive"]:
                reasons.append("DISPOSITION_MISSING")
            require(appeal is None, "appeal requires original disposition")
        else:
            require(digest(disposition["draft_sha256"]) == draft, "disposition draft mismatch")
            reviewer = identity(disposition["reviewer"])
            require(reviewer != comment["commenter"], "self disposition")
            require(disposition["decision"] in ("ACCEPTED", "REJECTED", "PARTIAL", "ESCALATED"), "unknown disposition")
            text(disposition["rationale"])
            digest(disposition["evidence_sha256"])
            decided = day(disposition["date"])
            require(received <= decided <= now, "invalid disposition date")
            if decided > ballot:
                reasons.append("DISPOSITION_AFTER_BALLOT")
            if disposition["decision"] == "ESCALATED" and appeal is None:
                reasons.append("ESCALATION_UNRESOLVED")
            if appeal is not None:
                require(digest(appeal["draft_sha256"]) == draft, "appeal draft mismatch")
                raised = day(appeal["raised"])
                require(decided <= raised <= now, "invalid appeal date")
                appellant = identity(appeal["appellant"])
                text(appeal["rationale"])
                if appeal["outcome"] == "OPEN":
                    require(all(appeal[k] is None for k in ("reviewer", "decision_rationale", "decided", "evidence_sha256")), "open appeal contains decision")
                    reasons.append("APPEAL_OPEN")
                else:
                    require(appeal["outcome"] in ("UPHELD", "OVERTURNED", "REMANDED"), "unknown appeal outcome")
                    require(identity(appeal["reviewer"]) not in (reviewer, appellant, comment["commenter"]), "appeal reviewer conflict")
                    text(appeal["decision_rationale"])
                    digest(appeal["evidence_sha256"])
                    resolved = day(appeal["decided"])
                    require(raised <= resolved <= now, "invalid appeal resolution date")
                    if resolved > ballot:
                        reasons.append("APPEAL_AFTER_BALLOT")
                    if appeal["outcome"] == "REMANDED":
                        reasons.append("REMAND_REQUIRES_NEW_DISPOSITION")
        holds.extend(f"{key}:{reason}" for reason in reasons)
        rows.append(dict(comment=dict(comment), disposition=None if disposition is None else dict(disposition),
                         appeal=None if appeal is None else dict(appeal), reasons=reasons))
    payload = dict(cycle=dict(cycle), records=rows, holds=holds,
                   status="HOLD" if holds else "REVIEW_RECORDS_READY", as_of=as_of)
    payload["register_sha256"] = sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
    return dict(payload, authorization_verified=False, acceptance="NOT RUN")
