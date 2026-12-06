"""Reconcile independently staged technical review batches without modifying the registry."""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

SCHEMA = "zarc.implementation-assessments/2"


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


def merge_batches(register, current, batches, blobs, validate):
    """Use the canonical validator; never overwrite a different prior disposition."""
    existing = record_index(current)
    merged = dict(existing)
    current_states = validate(register, current, blobs)
    if set(current_states) != set(existing):
        raise ValueError("canonical validation result identity mismatch")
    added, repeated = [], []
    for batch in batches:
        incoming = record_index(batch)
        states = validate(register, batch, blobs)
        if set(states) != set(incoming):
            raise ValueError("batch validation result identity mismatch")
        for identity, record in incoming.items():
            if states[identity]["review_status"] != "RECORDED":
                raise ValueError(f"incoming review is stale or unrecorded: {identity}")
            if identity in merged:
                if merged[identity] != record:
                    raise ValueError(f"conflicting review requires accountable disposition: {identity}")
                repeated.append(identity)
            else:
                merged[identity] = record
                added.append(identity)
    candidate = {"schema": SCHEMA, "records": [merged[key] for key in sorted(merged)]}
    final_states = validate(register, candidate, blobs)
    if set(final_states) != set(merged):
        raise ValueError("merged validation result identity mismatch")
    if any(final_states[key]["review_status"] != "RECORDED" for key in added):
        raise ValueError("merged incoming review invalidated")
    return candidate, {"added": sorted(added), "identical_repeats": sorted(set(repeated)),
                       "preserved_prior": len(existing), "total": len(merged),
                       "stale_preserved": sorted(key for key in existing
                                                 if final_states[key]["review_status"] != "RECORDED"),
                       "acceptance": "NOT RUN"}


def main():
    from .assess_implementation import ASSESSMENT_PATH, reviewed_rows, tracked_blobs
    from .generate_implementation_register import make
    from .record_unit_execution import checkout_identity

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    out = args.out.resolve()
    if not out.is_relative_to(root / "build"):
        parser.error("draft output must be under build/")
    revision = checkout_identity(root)
    current, current_digest = load_document(root / ASSESSMENT_PATH)
    inputs = [load_document(path) for path in args.batch]
    result, report = merge_batches(make(root), current, [item[0] for item in inputs],
                                   tracked_blobs(root), reviewed_rows)
    if checkout_identity(root) != revision or load_document(root / ASSESSMENT_PATH)[1] != current_digest:
        raise ValueError("checkout or registry changed during reconciliation")
    report.update(source_commit=revision, prior_sha256=current_digest,
                  batch_sha256=[item[1] for item in inputs])
    out.mkdir(parents=True, exist_ok=False)
    for name, value in [("implementation-assessments.json", result), ("merge-report.json", report)]:
        with (out / name).open("x", encoding="utf-8") as handle:
            json.dump(value, handle, indent=2, sort_keys=True, ensure_ascii=False)
            handle.write("\n")
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
