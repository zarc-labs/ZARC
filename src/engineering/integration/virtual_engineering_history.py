# SPDX-License-Identifier: Apache-2.0
"""Versioned offline project history and immutable experiment record bookkeeping.

History is authored evidence metadata. It neither establishes external authority
nor carries acceptance forward from one project revision to another.
"""
from __future__ import annotations

from copy import deepcopy

from ..local_exchange.serialization import canonical_bytes, sha256_object
from .virtual_engineering_project import (
    OAIF_EDITION, _decode, _fields, _index, _require, _size,
    compare_projects, validate_experiment, validate_project,
)

HISTORY = "zarc.virtual-engineering-history/1"


def create_history(projects, experiments, schemas):
    """Build a portable history from ordered authored revisions and result records."""
    _require(type(projects) is list and 1 <= len(projects) <= 256, "project history length")
    revisions = []
    by_digest = {}
    for source in projects:
        project = validate_project(source)
        digest = sha256_object(project)
        _require(digest not in by_digest, "repeated project revision")
        _require(not revisions or project["id"] == revisions[0]["project"]["id"], "different project identities")
        before = revisions[-1] if revisions else None
        revisions.append({"ordinal": len(revisions), "digest": digest, "project": project,
                          "previousDigest": before["digest"] if before else None,
                          "changes": compare_projects(before["project"], project) if before else None})
        by_digest[digest] = project

    records = _index(experiments, "history experiments")
    stored = []
    for record in records.values():
        identity = record.get("projectDigest")
        _require(type(identity) is str and identity in by_digest, "experiment project revision not in history")
        result = validate_experiment(by_digest[identity], record, schemas)
        stored.append({"digest": sha256_object(result), "experiment": result})

    current = revisions[-1]["digest"]
    summary = []
    for revision in revisions:
        digest = revision["digest"]
        linked = [item for item in stored if item["experiment"]["projectDigest"] == digest]
        counts = dict.fromkeys(("complete", "failed", "not-run"), 0)
        for item in linked:
            counts[item["experiment"]["outcome"]] += 1
        summary.append({"projectDigest": digest, "experimentIds": [item["experiment"]["id"] for item in linked],
                        "counts": counts, "revisionState": "current" if digest == current else "historical",
                        "evidenceApplicability": "NOT ASSESSED"})
    history = {"format": HISTORY, "oaifEdition": OAIF_EDITION, "revisions": revisions,
               "currentDigest": current, "experiments": stored, "summary": summary,
               "externalQualification": "NOT RUN"}
    _size(history)
    return history


def validate_history(history, schemas):
    """Recompute derived identities, changes and counts from admitted records."""
    _fields(history, "format oaifEdition revisions currentDigest experiments summary externalQualification", "history")
    _require(history["format"] == HISTORY and history["oaifEdition"] == OAIF_EDITION, "history version")
    _require(type(history["revisions"]) is list and 1 <= len(history["revisions"]) <= 256, "history revisions")
    _require(type(history["experiments"]) is list and len(history["experiments"]) <= 4096, "history experiments")
    for row in history["revisions"]:
        _fields(row, "ordinal digest project previousDigest changes", "history revision")
    for row in history["experiments"]:
        _fields(row, "digest experiment", "history experiment")
    rebuilt = create_history([r["project"] for r in history["revisions"]],
                             [r["experiment"] for r in history["experiments"]], schemas)
    _require(canonical_bytes(history) == canonical_bytes(rebuilt), "history derived records disagree")
    return rebuilt


def append_project_revision(history, project, schemas):
    """Append an authored revision without mutating retained historical results."""
    checked = validate_history(history, schemas)
    return create_history([r["project"] for r in checked["revisions"]] + [project],
                          [r["experiment"] for r in checked["experiments"]], schemas)


def append_experiment(history, experiment, schemas):
    """Append a new result identity; replacing an existing id is not permitted."""
    checked = validate_history(history, schemas)
    return create_history([r["project"] for r in checked["revisions"]],
                          [r["experiment"] for r in checked["experiments"]] + [experiment], schemas)


def resolve_historical_experiment(history, experiment_id, schemas):
    """Return the admitted experiment and its exact original project, not the current one."""
    checked = validate_history(history, schemas)
    records = {r["experiment"]["id"]: r["experiment"] for r in checked["experiments"]}
    _require(type(experiment_id) is str and experiment_id in records, "unknown historical experiment")
    experiment = records[experiment_id]
    project = next(r["project"] for r in checked["revisions"] if r["digest"] == experiment["projectDigest"])
    return {"project": deepcopy(project), "experiment": deepcopy(experiment),
            "isCurrentRevision": experiment["projectDigest"] == checked["currentDigest"],
            "evidenceApplicability": "NOT ASSESSED"}


def export_history(history, schemas):
    return canonical_bytes(validate_history(history, schemas))


def import_history(data, schemas):
    return validate_history(_decode(data), schemas)
