"""Gate the revision-bound honesty of every assessment evidence pin.

The controlled assessment register records, per requirement, which file bytes a
reviewer looked at. A pin is a claim of the form "these exact bytes are what was
reviewed at this commit". Two independent properties follow from that claim and
this tool checks both of them:

* Identity. Each record declares exactly one digest algorithm (`pin_algorithm`) for
  its ``reviewed_files`` field, and every recorded pin must reproduce under that
  algorithm from the bytes committed at the record's own ``reviewed_base``. This is
  what makes a pin checkable at all: an undeclared, unknown or length-contradictory
  algorithm cannot be verified against anything, so ``HISTORICAL_IDENTITY_FORMAT_
  REQUIRES_REVIEW`` style ambiguity is refused instead of being quietly re-hashed.
* Drift accounting. Pins legitimately point at historical bytes, so most of them no
  longer match the current checkout. That divergence is enumerated in a checked-in
  ledger and recomputed on every run; any difference fails the gate. The ledger is an
  inventory of current content nobody has reviewed, never a pass.

Refreshing a pin records which bytes were reviewed. It is NOT a re-test, a
re-qualification or a re-verification of any behaviour, and this tool never rewrites
a pin or a ``reviewed_base``. Where a pin cannot be reproduced at its declared base,
the record must carry an explicit ``pin_validation`` declaration saying so and stating
the identity actually present at the base; an undeclared mismatch fails, and so does a
declaration covering a pin that does reproduce.

Nothing here asserts product readiness, requirement acceptance or certification.
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from engineering.output_policy import resolve_report_path
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
ASSESSMENT_PATH = Path("docs/design/engineering-services/implementation-assessments.json")
LEDGER_PATH = Path("docs/design/engineering-services/implementation-assessment-pin-drift.json")
ASSESSMENT_SCHEMA = "zarc.implementation-assessments/2"
LEDGER_SCHEMA = "zarc.assessment-pin-drift-ledger/1"
# Exactly one digest algorithm per ``reviewed_files`` field. The hex length is a
# cross-check on the declaration, never a substitute for it.
PIN_ALGORITHMS = {"git-blob-sha1": 40, "sha256-blob-bytes": 64}
FILE_MODES = {"100644", "100755"}
COMMIT_ID = re.compile(r"[a-f0-9]{40}")
HEX = re.compile(r"[0-9a-f]+")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
MAX_BLOB = 64 * 1024 * 1024
REQUIRED_FIELDS = ("requirement_id", "reviewed_base", "pin_algorithm", "reviewed_files")
VALIDATION_FIELDS = {"status", "reported_at", "reason", "non_validating_pins"}
PIN_DETAIL_FIELDS = {"recorded_identity", "identity_at_reviewed_base", "explanation"}
VALIDATION_STATUSES = {"NOT_VALIDATING"}
VALIDATION_REASONS = {"PIN_DIGEST_HASHED_CRLF_WORKING_COPY_BYTES"}


def command(root, *args):
    """Run Git and let any failure raise; a swallowed status would hide a missing revision."""
    return subprocess.run(["git", *args], cwd=str(root), capture_output=True, check=True).stdout


def head_commit(root):
    revision = command(root, "rev-parse", "HEAD").decode("ascii").strip()
    if not COMMIT_ID.fullmatch(revision):
        raise ValueError("git rev-parse HEAD did not return a commit ID")
    return revision


def clean_checkout(root):
    return not command(root, "status", "--porcelain", "--untracked-files=no").decode("utf-8").strip()


def tree_at(root, revision):
    """Blob identities committed at a revision; the working copy is never substituted."""
    if not isinstance(revision, str) or not COMMIT_ID.fullmatch(revision):
        raise ValueError("review revision is not an exact commit ID: " + repr(revision))
    resolved = subprocess.run(["git", "rev-parse", "--verify", revision + "^{commit}"],
                              cwd=str(root), capture_output=True, check=False)
    if resolved.returncode != 0 or resolved.stdout.decode().strip() != revision:
        raise ValueError("reviewed base does not name an exact commit: " + revision)
    tree = {}
    for entry in command(root, "ls-tree", "-r", "-z", "--full-tree", revision).split(b"\0"):
        if not entry:
            continue
        metadata, raw_path = entry.split(b"\t", 1)
        mode, kind, blob = metadata.decode("ascii").split()
        if kind != "blob" or mode not in FILE_MODES:
            continue
        path = raw_path.decode("utf-8")
        if path in tree or not COMMIT_ID.fullmatch(blob):
            raise ValueError("duplicate or invalid tree identity at " + revision)
        tree[path] = blob
    return tree


def blob_digests(root, oids):
    """SHA-256 of committed blob bytes, in a single cat-file process."""
    wanted = sorted(set(oids))
    if not wanted:
        return {}
    payload = ("\n".join(wanted) + "\n").encode("ascii")
    proc = subprocess.run(["git", "cat-file", "--batch"], cwd=str(root), input=payload,
                          capture_output=True, check=True)
    buffer, digests, index = proc.stdout, {}, 0
    while index < len(buffer):
        newline = buffer.index(b"\n", index)
        header = buffer[index:newline].decode("ascii", "replace").split()
        index = newline + 1
        if len(header) == 2 and header[1] == "missing":
            raise ValueError("committed blob is not in the object store: " + header[0])
        oid, size = header[0], int(header[2])
        if size > MAX_BLOB:
            raise ValueError("pinned blob exceeds the digest size limit: " + oid)
        content = buffer[index:index + size]
        if len(content) != size:
            raise ValueError("incomplete blob output for " + oid)
        digests[oid] = hashlib.sha256(content).hexdigest()
        index += size + 1
    missing = [oid for oid in wanted if oid not in digests]
    if missing:
        raise ValueError(f"{len(missing)} pinned blob(s) were not returned by cat-file")
    return digests


def declared_algorithm(record):
    """Require one explicit algorithm per pin field; infer nothing silently."""
    algorithm = record.get("pin_algorithm")
    if not isinstance(algorithm, str) or algorithm not in PIN_ALGORITHMS:
        raise ValueError("undeclared or unknown pin algorithm: " + str(record.get("requirement_id")))
    return algorithm


def check_records(records):
    """Structural validation of the register itself: identity, algorithm, base shape."""
    seen = set()
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("records[i]: invalid assessment record; expected a JSON object, got "
                             + type(record).__name__)
        for key in REQUIRED_FIELDS:
            if key not in record:
                raise ValueError("assessment record omits " + key + ": " + str(record.get("requirement_id")))
        rid = record["requirement_id"]
        if not isinstance(rid, str) or not rid or rid in seen:
            raise ValueError("missing or duplicate assessment identity")
        seen.add(rid)
        for key in ("reviewed_base", "allocation_review_base"):
            if key in record and (not isinstance(record[key], str) or not COMMIT_ID.fullmatch(record[key])):
                raise ValueError(f"invalid {key}: {rid}")
        algorithm = declared_algorithm(record)
        pins = record["reviewed_files"]
        if not isinstance(pins, dict) or not pins:
            raise ValueError("missing reviewed file identities: " + rid)
        lengths = {len(digest) if isinstance(digest, str) and HEX.fullmatch(digest) else None
                   for digest in pins.values()}
        if lengths != {PIN_ALGORITHMS[algorithm]}:
            # A mixed or wrong-length pin field does not describe one algorithm, so no
            # partial verdict is honest here.
            raise ValueError(f"pin identities {sorted(str(v) for v in lengths)} contradict declared "
                             f"algorithm {algorithm} for {rid}")
        declared_non_validating(record)
    return seen


def declared_non_validating(record):
    """Read the explicit not-validating declaration, refusing a malformed or evasive one."""
    block = record.get("pin_validation")
    if block is None:
        return []
    rid = record["requirement_id"]
    if not isinstance(block, dict) or set(block) != VALIDATION_FIELDS:
        raise ValueError("invalid pin_validation fields: " + rid)
    if block["status"] not in VALIDATION_STATUSES or block["reason"] not in VALIDATION_REASONS:
        raise ValueError("unrecognized pin_validation status or reason: " + rid)
    if not DATE.fullmatch(str(block["reported_at"])):
        raise ValueError("pin_validation reported_at must be a YYYY-MM-DD date: " + rid)
    pins = block["non_validating_pins"]
    if not isinstance(pins, dict) or not pins:
        raise ValueError("pin_validation declares no pins: " + rid)
    result = []
    for path, detail in sorted(pins.items()):
        if not isinstance(detail, dict) or set(detail) != PIN_DETAIL_FIELDS:
            raise ValueError("invalid non-validating pin detail: " + rid + " " + path)
        explanation = detail["explanation"]
        if not isinstance(explanation, str) or len(explanation.strip()) < 40:
            raise ValueError("non-validating pin needs a substantive explanation: " + rid + " " + path)
        if path not in record["reviewed_files"]:
            raise ValueError("pin_validation names an unpinned path: " + rid + " " + path)
        if detail["recorded_identity"] != record["reviewed_files"][path]:
            raise ValueError("pin_validation does not quote the recorded pin: " + rid + " " + path)
        result.append({"requirement_id": rid, "path": path,
                       "recorded_identity": detail["recorded_identity"],
                       "identity_at_reviewed_base": detail["identity_at_reviewed_base"],
                       "reason": block["reason"]})
    return result


def identity_failures(root, records, trees=None):
    """Compare each pin against the bytes committed at the record's own declared base."""
    trees = {} if trees is None else trees
    pending = set()
    for record in records:
        base = record["reviewed_base"]
        if base not in trees:
            trees[base] = tree_at(root, base)
        if record["pin_algorithm"] == "sha256-blob-bytes":
            pending.update(blob for path, _ in record["reviewed_files"].items()
                           if (blob := trees[base].get(path)) is not None)
    digests = blob_digests(root, pending)
    failures = []
    for record in records:
        tree = trees[record["reviewed_base"]]
        algorithm = record["pin_algorithm"]
        for path, digest in sorted(record["reviewed_files"].items()):
            blob = tree.get(path)
            if blob is None:
                failures.append({"requirement_id": record["requirement_id"], "path": path,
                                 "state": "ABSENT_AT_REVIEWED_BASE", "recorded_identity": digest,
                                 "identity_at_reviewed_base": None})
                continue
            actual = blob if algorithm == "git-blob-sha1" else digests[blob]
            if actual != digest:
                failures.append({"requirement_id": record["requirement_id"], "path": path,
                                 "state": "PIN_NOT_AT_REVIEWED_BASE", "recorded_identity": digest,
                                 "identity_at_reviewed_base": actual})
    return trees, failures


def declaration_findings(records, failures):
    """A mismatch is tolerated only where the record itself states it, and only exactly so."""
    declared = {}
    for record in records:
        for item in declared_non_validating(record):
            declared[(item["requirement_id"], item["path"])] = item
    actual = {(row["requirement_id"], row["path"]): row for row in failures}
    errors = []
    for key, item in sorted(declared.items()):
        if key not in actual:
            errors.append(f"declared non-validating pin reproduces at its declared base: "
                          f"{key[0]} {key[1]}")
        elif item["identity_at_reviewed_base"] != actual[key]["identity_at_reviewed_base"]:
            errors.append(f"declared identity at reviewed base is wrong: {key[0]} {key[1]}")
    for key, row in sorted(actual.items()):
        if key not in declared:
            errors.append(f"pin does not reproduce at its declared base and is not declared: "
                          f"{key[0]} {key[1]} ({row['state']})")
    return errors, declared


def drift_against_head(records, trees, head_tree):
    """Enumerate pins whose recorded content differs from the checkout under review."""
    rows = []
    for record in records:
        tree = trees[record["reviewed_base"]]
        for path in sorted(record["reviewed_files"]):
            current = head_tree.get(path)
            if current is None:
                state = "PATH_ABSENT_AT_HEAD"
            elif current != tree.get(path):
                state = "CONTENT_CHANGED_AT_HEAD"
            else:
                continue
            rows.append({"requirement_id": record["requirement_id"], "path": path, "state": state})
    return rows


def build_ledger(records, trees, head_tree):
    """The ledger holds only recomputable drift facts, so it is byte-stable per tree.

    It deliberately records no commit ID: the gate compares the ledger against the
    current tree, and an embedded revision would stale on every unrelated commit.
    """
    rows = drift_against_head(records, trees, head_tree)
    per_record = Counter(row["requirement_id"] for row in rows)
    manifest = "\n".join(f"{row['requirement_id']}|{row['path']}|{row['state']}"
                         for row in sorted(rows, key=lambda row: (row["requirement_id"],
                                                                  row["path"], row["state"])))
    return {
        "schema": LEDGER_SCHEMA,
        "meaning": ("Assessment pins whose recorded bytes differ from this commit. This is an "
                    "inventory of current content that has NOT been reviewed at these pins, not a "
                    "verification result, not a pass, and not evidence of readiness."),
        "not_evidence_of": ["re-test", "re-qualification", "re-verification", "acceptance", "certification"],
        "records": len(records),
        "pins": sum(len(record["reviewed_files"]) for record in records),
        "drifted_pins": len(rows),
        "drifted_records": len(per_record),
        "states": dict(sorted(Counter(row["state"] for row in rows).items())),
        "pin_algorithm_counts": dict(sorted(Counter(record["pin_algorithm"] for record in records).items())),
        "drift_by_record": dict(sorted(per_record.items())),
        "drift_manifest_sha256": hashlib.sha256(manifest.encode("utf-8")).hexdigest(),
        "acceptance": "NOT RUN",
    }


def ledger_findings(ledger, expected):
    """Any difference between the checked-in ledger and the recomputed drift is a finding."""
    if ledger.get("schema") != LEDGER_SCHEMA:
        return ["unsupported drift ledger schema: " + repr(ledger.get("schema"))]
    errors = []
    for field in ("records", "pins", "drifted_pins", "drifted_records", "states",
                  "pin_algorithm_counts", "drift_by_record", "drift_manifest_sha256"):
        if ledger.get(field) != expected[field]:
            observed = expected[field]
            recorded = ledger.get(field)
            if field == "drift_by_record":
                differing = sorted(rid for rid in set(recorded or {}) | set(observed)
                                   if (recorded or {}).get(rid) != observed.get(rid))
                errors.append(f"drift ledger per-record counts differ for {len(differing)} record(s): "
                              + ", ".join(differing[:8]))
                continue
            errors.append(f"drift ledger {field} differs: recorded {recorded!r}, observed {observed!r}")
    return errors


def load_records(path):
    raw = Path(path).read_bytes()
    if b"\r\n" in raw:
        raise ValueError("assessment register must not contain CRLF")
    document = json.loads(raw.decode("utf-8"))
    if document.get("schema") != ASSESSMENT_SCHEMA:
        raise ValueError("unsupported assessment register schema: " + repr(document.get("schema")))
    records = document.get("records")
    if not isinstance(records, list) or not records:
        raise ValueError("assessment register has no records")
    return records


def verify(root=ROOT):
    """Full gate: declared algorithm, base-side identity, and the drift ledger."""
    root = Path(root)
    records = load_records(root / ASSESSMENT_PATH)
    check_records(records)
    revision = head_commit(root)
    trees, failures = identity_failures(root, records)
    errors, declared = declaration_findings(records, failures)
    expected = build_ledger(records, trees, tree_at(root, revision))
    ledger_path = root / LEDGER_PATH
    if not ledger_path.is_file():
        raise ValueError("missing drift ledger: " + str(LEDGER_PATH))
    ledger_raw = ledger_path.read_bytes()
    if b"\r\n" in ledger_raw:
        raise ValueError("drift ledger must not contain CRLF")
    errors.extend(ledger_findings(json.loads(ledger_raw.decode("utf-8")), expected))
    return {"schema": "zarc.assessment-pin-verification/1", "source_commit": revision,
            "records": len(records), "pins": expected["pins"],
            "pin_algorithm_counts": expected["pin_algorithm_counts"],
            "identity_failures": len(failures),
            "declared_non_validating_pins": len(declared),
            "drifted_pins": expected["drifted_pins"], "drifted_records": expected["drifted_records"],
            "drift_states": expected["states"],
            "drift_manifest_sha256": expected["drift_manifest_sha256"],
            "findings": errors, "failures": failures, "acceptance": "NOT RUN"}


def write_ledger(root=ROOT):
    """Regenerate the drift ledger from a clean checkout; no assessment pin is rewritten."""
    root = Path(root)
    if not clean_checkout(root):
        raise ValueError("drift ledger regeneration requires a clean tracked checkout")
    records = load_records(root / ASSESSMENT_PATH)
    check_records(records)
    revision = head_commit(root)
    trees, _failures = identity_failures(root, records)
    ledger = build_ledger(records, trees, tree_at(root, revision))
    if head_commit(root) != revision:
        raise ValueError("checkout changed during ledger regeneration")
    text = (json.dumps(ledger, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    path = root / LEDGER_PATH
    if path.is_file() and path.read_bytes() == text:
        return ledger, False
    path.write_bytes(text)
    if b"\r\n" in path.read_bytes():
        raise ValueError("drift ledger write produced CRLF")
    return ledger, True


def main(argv=None):
    parser = argparse.ArgumentParser(description="Verify assessment evidence pins and their drift ledger.")
    parser.add_argument("--out", type=Path, help="write the full report below build/")
    parser.add_argument("--refresh-ledger", action="store_true",
                        help="rewrite the drift ledger from the current tree; no pin is rewritten")
    args = parser.parse_args(argv)
    if args.refresh_ledger:
        ledger, changed = write_ledger(ROOT)
        summary = {key: ledger[key] for key in ("records", "pins", "drifted_pins",
                                                "drifted_records", "drift_manifest_sha256")}
        summary["source_commit"] = head_commit(ROOT)
        summary["ledger_changed"] = changed
        print(json.dumps(summary, sort_keys=True))
        return 0
    result = verify(ROOT)
    for row in result["failures"]:
        print(f"PIN: {row['requirement_id']} {row['path']} {row['state']}")
    for message in result["findings"]:
        print("FINDING: " + message)
    print(json.dumps({key: value for key, value in result.items()
                     if key not in {"findings", "failures"}}, sort_keys=True))
    if args.out:
        out = resolve_report_path(args.out, ROOT, usage=parser.error)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes((json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False)
                         + "\n").encode("utf-8"))
    status = "PASS" if not result["findings"] else "REJECTED"
    print(f"{status}: {result['pins']} pin(s) reproduced against the bases they declare; "
          f"{result['drifted_pins']} differ from {result['source_commit'][:12]} and are enumerated as "
          "current content that has not been reviewed. No pin was refreshed and no behaviour was re-tested.")
    return int(bool(result["findings"]))


if __name__ == "__main__":
    sys.exit(main())
