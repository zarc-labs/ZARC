# SPDX-License-Identifier: Apache-2.0
"""ZARC-ENG-030: assess declared portfolio changes before baseline admission.

Input is supplied by the program owner. This checks review metadata and
completeness, not source authenticity, reviewer authority or approval.
"""
import argparse
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

TRIGGERS = ("PROVIDER_OBSOLESCENCE", "STANDARD_CHANGE", "STAKEHOLDER_REQUIREMENT")
DECISIONS = ("REUSE", "DEFER", "DEVELOP")
LIMIT = 1024
ARTIFACT_FIELDS = ("current_baseline", "proposed_baseline", "current_core", "proposed_core")


def _check(condition, reason):
    if not condition:
        raise ValueError(reason)


def _fields(value, names):
    _check(isinstance(value, dict) and set(value) == set(names.split()), "invalid fields")


def _text(value):
    _check(isinstance(value, str) and 0 < len(value.strip()) <= 4096 and len(value) <= 4096,
           "invalid text")
    return value


def _digest(value):
    _check(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value), "invalid digest")
    return value


def _date(value):
    _check(isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value), "invalid date")
    return dt.date.fromisoformat(value)


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        _check(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def assess_changes(proposal, reviews, as_of):
    """Report missing, stale or incomplete review inputs without approving changes."""
    _fields(proposal, "schema current_baseline proposed_baseline current_core proposed_core changes")
    _check(proposal["schema"] == "zarc.technology-change-proposal/1", "unknown proposal schema")
    for field in ARTIFACT_FIELDS:
        _digest(proposal[field])
    _check(type(as_of) is dt.date, "invalid assessment date")
    changes = proposal["changes"]
    _check(isinstance(changes, list) and len(changes) <= LIMIT, "invalid changes")
    indexed = {}
    for change in changes:
        _fields(change, "id trigger source_ref source_sha256 source_date summary")
        key = _text(change["id"])
        _check(key not in indexed, "duplicate change")
        _check(change["trigger"] in TRIGGERS, "unknown trigger")
        _text(change["source_ref"])
        _digest(change["source_sha256"])
        _check(_date(change["source_date"]) <= as_of, "future source")
        _text(change["summary"])
        indexed[key] = change
    proposal_digest = hashlib.sha256(json.dumps(proposal, sort_keys=True, ensure_ascii=False,
                                                separators=(",", ":")).encode("utf-8")).hexdigest()
    changed = (proposal["current_baseline"] != proposal["proposed_baseline"]
               or proposal["current_core"] != proposal["proposed_core"])
    _check(isinstance(reviews, list) and len(reviews) <= LIMIT, "invalid reviews")
    by_id = {}
    for review in reviews:
        _fields(review, "change_id proposal_sha256 reviewer organization review_date impact core_impact alternatives decision rationale evidence_sha256")
        key = _text(review["change_id"])
        _check(key in indexed and key not in by_id, "unknown or duplicate review")
        _digest(review["proposal_sha256"])
        _digest(review["evidence_sha256"])
        _check(_date(review["review_date"]) <= as_of, "future review")
        for field in ("reviewer", "organization", "impact", "core_impact", "rationale"):
            _text(review[field])
        _check(review["decision"] in DECISIONS, "invalid decision")
        alternatives = review["alternatives"]
        _check(isinstance(alternatives, dict) and set(alternatives) == set(DECISIONS),
               "all disposition alternatives required")
        for value in alternatives.values():
            _text(value)
        by_id[key] = review
    rows = []
    for key, change in sorted(indexed.items()):
        review = by_id.get(key)
        reasons = []
        if review is None:
            reasons.append("review missing")
        else:
            if review["proposal_sha256"] != proposal_digest:
                reasons.append("proposal identity changed")
            if _date(review["review_date"]) < _date(change["source_date"]):
                reasons.append("review predates source")
        rows.append({"change": change, "review": review, "status": "HOLD" if reasons else "REVIEW_INPUT_PRESENT",
                     "reasons": reasons})
    global_reasons = ["baseline or core change has no declared trigger"] if changed and not indexed else []
    holds = len(global_reasons) + sum(row["status"] == "HOLD" for row in rows)
    return {"schema": "zarc.technology-change-assessment/1", "requirement_id": "ZARC-ENG-030",
            "proposal_sha256": proposal_digest, "as_of": as_of.isoformat(), "baseline_or_core_changed": changed,
            "status": "HOLD" if holds else "REVIEW_INPUT_PRESENT" if rows else "NO_DECLARED_CHANGE",
            "holds": holds, "reasons": global_reasons, "records": rows,
            "authorized_decision_verified": False, "acceptance": "NOT RUN"}


def verify_artifacts(proposal, artifacts):
    """Bind declared identities to the actual supplied snapshot bytes."""
    _fields(artifacts, " ".join(ARTIFACT_FIELDS))
    verified = {}
    for field in ARTIFACT_FIELDS:
        digest = hashlib.sha256()
        path = Path(artifacts[field])
        _check(path.is_file(), "artifact must be a regular file: " + field)
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(65536), b""):
                digest.update(block)
        actual = digest.hexdigest()
        _check(actual == _digest(proposal[field]), "artifact digest mismatch: " + field)
        verified[field] = actual
    return verified


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("proposal", "reviews", "as-of", "output"):
        parser.add_argument("--" + name, required=True)
    for field in ARTIFACT_FIELDS:
        parser.add_argument("--" + field.replace("_", "-"))
    args = parser.parse_args()
    paths = [Path(p).resolve() for p in (args.proposal, args.reviews, args.output)]
    _check(len(set(paths)) == 3, "input and output paths must be distinct")
    proposal, reviews = (json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_pairs)
                         for path in paths[:2])
    report = assess_changes(proposal, reviews, _date(args.as_of))
    artifacts = {field: getattr(args, field) for field in ARTIFACT_FIELDS
                 if getattr(args, field) is not None}
    report["verified_artifact_sha256"] = verify_artifacts(proposal, artifacts) if artifacts else None
    # Exclusive creation preserves existing records and prevents hard-link aliases.
    with paths[2].open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return 1 if report["holds"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
