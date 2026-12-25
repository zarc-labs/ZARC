"""Reconcile independently staged technical review batches without modifying the registry."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import tempfile
import shutil
from pathlib import Path

from engineering.output_policy import resolve_report_path
# [Z2-007] One shared duplicate-key rejection contract for the `tooling` package: this hook is
# built by engineering.local_exchange.serialization.duplicate_key_rejector in source_quality, and
# refuses `ValueError("duplicate JSON field: " + key)` on the first repeated key -- the identical
# text and type this module raised from its own body before the copy was removed.
from engineering.tooling.verification.source_quality import strict_object

SCHEMA = "zarc.implementation-assessments/2"


def load_document(path):
    raw = Path(path).read_bytes()
    return json.loads(raw, object_pairs_hook=strict_object), hashlib.sha256(raw).hexdigest()


def record_index(document):
    if not isinstance(document, dict) or set(document) != {"schema", "records"} or document["schema"] != SCHEMA:
        raise ValueError("unsupported assessment batch schema")
    if not isinstance(document["records"], list):
        raise ValueError("records must be a list")
    result = {}
    for record in document["records"]:
        if not isinstance(record, dict):
            raise ValueError("records[i]: invalid assessment record; expected a JSON object carrying a "
                             "requirement_id, got " + type(record).__name__)
        identity = record.get("requirement_id")
        if not isinstance(identity, str) or not identity or identity in result:
            raise ValueError(f"duplicate or missing review identity: {identity}")
        result[identity] = record
    return result


def record_digest(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def merge_batches(register, current, batches, blobs, validate, supersede=(), ancestry=None):
    """Use the canonical validator; never overwrite a different prior disposition."""
    existing = record_index(current)
    merged = dict(existing)
    current_states = validate(register, current, blobs)
    if set(current_states) != set(existing):
        raise ValueError("canonical validation result identity mismatch")
    added, repeated = [], []
    authorized = set(supersede)
    if len(authorized) != len(supersede):
        raise ValueError("--supersede: duplicate supersession identity; expected each requirement id to "
                         "be authorised for supersession exactly once")
    replaced = {}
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
                if identity not in authorized or identity not in existing or identity in replaced:
                    raise ValueError(f"conflicting review requires accountable disposition: {identity}")
                before, after = merged[identity].get("reviewed_base"), record.get("reviewed_base")
                if not before or not after or before == after or ancestry is None or not ancestry(before, after):
                    raise ValueError(f"superseding review must name a later descendant revision: {identity}")
                replaced[identity] = {"prior_record": merged[identity], "prior_sha256": record_digest(merged[identity]),
                                      "replacement_sha256": record_digest(record)}
                merged[identity] = record
            else:
                merged[identity] = record
                added.append(identity)
    if authorized != set(replaced):
        raise ValueError("supersession did not identify a differing prior record")
    candidate = {"schema": SCHEMA, "records": [merged[key] for key in sorted(merged)]}
    final_states = validate(register, candidate, blobs)
    if set(final_states) != set(merged):
        raise ValueError("merged validation result identity mismatch")
    if any(final_states[key]["review_status"] != "RECORDED" for key in [*added, *replaced]):
        raise ValueError("merged incoming review invalidated")
    return candidate, {"added": sorted(added), "identical_repeats": sorted(set(repeated)),
                       "preserved_prior": len(existing) - len(replaced), "superseded": replaced, "total": len(merged),
                       "stale_preserved": sorted(key for key in existing
                                                 if final_states[key]["review_status"] != "RECORDED"),
                       "acceptance": "NOT RUN"}


def main():
    from .assess_implementation import ASSESSMENT_PATH, reviewed_rows, tracked_blobs, review_trees
    # Absolute targets for the two pipeline modules: neither exists in this package, and the only
    # import of them in this directory is already absolute (assess_implementation.py:13). Measured
    # before this change, `python -m <this module> --help` raised ModuleNotFoundError for
    # engineering.tooling.pipeline.generate_implementation_register on the first of them.
    from engineering.pipeline.generate_implementation_register import make
    from engineering.pipeline.record_unit_execution import checkout_identity

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--supersede", action="append", default=[], metavar="IDENTITY")
    args = parser.parse_args()
    root = Path.cwd().resolve()
    out = resolve_report_path(args.out, Path(__file__).resolve().parents[4],
                              phrase="draft output must be under build/", usage=parser.error)
    revision = checkout_identity(root)
    current, current_digest = load_document(root / ASSESSMENT_PATH)
    inputs = [load_document(path) for path in args.batch]
    trees = review_trees(root, {"records": [record for document in [current, *[item[0] for item in inputs]]
                                             for record in document["records"]]})
    def validate(register, document, blobs):
        return reviewed_rows(register, document, blobs, trees)
    def ancestry(before, after):
        return subprocess.run(["git", "merge-base", "--is-ancestor", before, after], cwd=root,
                              capture_output=True, check=False).returncode == 0
    result, report = merge_batches(make(root), current, [item[0] for item in inputs],
                                   tracked_blobs(root), validate, supersede=args.supersede, ancestry=ancestry)
    if checkout_identity(root) != revision or load_document(root / ASSESSMENT_PATH)[1] != current_digest:
        raise ValueError("checkout or registry changed during reconciliation")
    report.update(source_commit=revision, prior_sha256=current_digest,
                  batch_sha256=[item[1] for item in inputs])
    if out.exists():
        raise FileExistsError(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".assessment-batch-", dir=out.parent))
    try:
        for name, value in [("implementation-assessments.json", result), ("merge-report.json", report)]:
            with (stage / name).open("x", encoding="utf-8") as handle:
                json.dump(value, handle, indent=2, sort_keys=True, ensure_ascii=False)
                handle.write("\n")
        if out.exists():
            raise FileExistsError(out)
        stage.rename(out)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
