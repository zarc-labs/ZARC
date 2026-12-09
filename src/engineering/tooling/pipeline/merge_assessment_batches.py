"""Reconcile independently staged technical review batches without modifying the registry.

A differing prior record is refused by default. It may only be replaced through an
explicit --supersede of that identity, and only by a record whose reviewed revision is
a descendant of the prior one; the prior record's identity, base and digest are then
kept in the report. The controlled register is never written here: this tool produces
a draft under build/ whose complete output set is published in one rename.
"""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

SCHEMA = "zarc.implementation-assessments/3"


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field: {key}")
        result[key] = value
    return result


def load_document(path):
    raw = Path(path).read_bytes()
    return json.loads(raw, object_pairs_hook=unique_fields), hashlib.sha256(raw).hexdigest()


def record_digest(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True, ensure_ascii=False)
                          .encode("utf-8")).hexdigest()


def record_index(document):
    if not isinstance(document, dict) or set(document) != {"schema", "records"} or document["schema"] != SCHEMA:
        raise ValueError("unsupported assessment batch schema")
    if not isinstance(document["records"], list):
        raise ValueError("records must be a list")
    result = {}
    for record in document["records"]:
        if not isinstance(record, dict):
            raise ValueError("invalid assessment record")
        identity = record.get("requirement_id")
        if not isinstance(identity, str) or not identity or identity in result:
            raise ValueError(f"duplicate or missing review identity: {identity}")
        result[identity] = record
    return result


def descendant(ancestry):
    """A superseding review must inspect a revision that contains the prior one."""
    def check(identity, prior, incoming):
        before, after = prior.get("reviewed_base"), incoming.get("reviewed_base")
        if not isinstance(before, str) or not isinstance(after, str) or before == after:
            raise ValueError(f"a superseding review must name a later revision: {identity}")
        if not ancestry(before, after):
            raise ValueError(f"a superseding review must descend from the prior revision: {identity}")
    return check


def merge_batches(register, current, batches, blobs, validate, supersede=(), may_supersede=None):
    """Use the canonical validator; never overwrite a different prior disposition silently."""
    existing = record_index(current)
    merged = dict(existing)
    current_states = validate(register, current, blobs)
    if set(current_states) != set(existing):
        raise ValueError("canonical validation result identity mismatch")
    allowed = set(supersede)
    check = may_supersede or descendant(lambda before, after: False)
    added, repeated, superseded = [], [], {}
    for batch in batches:
        incoming = record_index(batch)
        states = validate(register, batch, blobs)
        if set(states) != set(incoming):
            raise ValueError("batch validation result identity mismatch")
        for identity, record in incoming.items():
            if states[identity]["review_status"] != "RECORDED":
                raise ValueError(f"incoming review is stale or unrecorded: {identity}")
            if identity in merged:
                if merged[identity] == record:
                    repeated.append(identity)
                    continue
                if identity not in allowed:
                    raise ValueError(f"conflicting review requires accountable disposition: {identity}")
                check(identity, merged[identity], record)
                prior = merged[identity]
                superseded[identity] = {"prior_review_digest": record_digest(prior),
                                        "prior_disposition": prior.get("disposition"),
                                        "prior_reviewed_base": prior.get("reviewed_base"),
                                        "prior_review_depth": prior.get("review_depth"),
                                        "superseding_reviewed_base": record.get("reviewed_base"),
                                        "superseding_disposition": record.get("disposition")}
                merged[identity] = record
            else:
                merged[identity] = record
                added.append(identity)
    unapplied = sorted(allowed - set(superseded))
    if unapplied:
        raise ValueError("supersession names no differing incoming review: " + ", ".join(unapplied))
    candidate = {"schema": SCHEMA, "records": [merged[key] for key in sorted(merged)]}
    final_states = validate(register, candidate, blobs)
    if set(final_states) != set(merged):
        raise ValueError("merged validation result identity mismatch")
    if any(final_states[key]["review_status"] != "RECORDED" for key in added):
        raise ValueError("merged incoming review invalidated")
    return candidate, {"added": sorted(added), "identical_repeats": sorted(set(repeated)),
                       "preserved_prior": len(existing), "total": len(merged),
                       "superseded": superseded,
                       "stale_preserved": sorted(key for key in existing
                                                 if final_states[key]["review_status"] != "RECORDED"),
                       "acceptance": "NOT RUN"}


def main():
    from engineering.pipeline.generate_independent_review_pack import publish

    from .assess_implementation import ASSESSMENT_PATH, review_trees, reviewed_rows, tracked_blobs
    from .generate_implementation_register import make
    from .record_unit_execution import checkout_identity

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--supersede", action="append", default=[], metavar="IDENTITY",
                        help="replace a differing prior review from a later reviewed revision; "
                             "the prior record is preserved in the merge report")
    args = parser.parse_args()
    root = Path.cwd().resolve()
    out = args.out.resolve()
    if not out.is_relative_to(root / "build"):
        parser.error("draft output must be under build/")
    revision = checkout_identity(root)
    current, current_digest = load_document(root / ASSESSMENT_PATH)
    inputs = [load_document(path) for path in args.batch]
    documents = [current, *[item[0] for item in inputs]]
    trees = review_trees(root, {"records": [record for document in documents
                                            for record in document["records"]]})

    def validate(register, document, blobs):
        return reviewed_rows(register, document, blobs, trees)

    def ancestry(before, after):
        result = subprocess_ancestry(root, before, after)
        return result

    result, report = merge_batches(make(root), current, [item[0] for item in inputs],
                                   tracked_blobs(root), validate, supersede=args.supersede,
                                   may_supersede=descendant(ancestry))
    if checkout_identity(root) != revision or load_document(root / ASSESSMENT_PATH)[1] != current_digest:
        raise ValueError("checkout or registry changed during reconciliation")
    report.update(source_commit=revision, prior_sha256=current_digest,
                  batch_sha256=[item[1] for item in inputs])
    publish(out, [("implementation-assessments.json",
                   json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False) + "\n", "utf-8"),
                  ("merge-report.json",
                   json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n", "utf-8")])
    print(json.dumps(report, sort_keys=True))
    return 0


def subprocess_ancestry(root, before, after):
    """True only when Git confirms the prior revision is an ancestor of the later one."""
    import subprocess
    resolved = subprocess.run(["git", "merge-base", "--is-ancestor", before, after], cwd=root)
    if resolved.returncode not in {0, 1}:
        raise ValueError("could not establish the review revision ancestry")
    return resolved.returncode == 0


if __name__ == "__main__":
    raise SystemExit(main())
