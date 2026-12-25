# SPDX-License-Identifier: Apache-2.0
"""Reproduce assessment pins at their recorded Git revision; write candidates only."""
import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
from engineering.output_policy import resolve_report_path
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[4]
REGISTER = Path("docs/design/engineering-services/implementation-assessments.json")
SHA1 = re.compile(r"[0-9a-f]{40}")
SHA256 = re.compile(r"[0-9a-f]{64}")
MAX_BLOB = 64 * 1024 * 1024


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root)


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field {key!r}")
        result[key] = value
    return result


def reviewed_tree(root, revision):
    if not isinstance(revision, str) or not SHA1.fullmatch(revision):
        raise ValueError("reviewed_base: invalid review revision " + repr(revision)
                         + "; expected a 40-character lower-case commit id")
    if git(root, "rev-parse", "--verify", revision + "^{commit}").decode().strip() != revision:
        raise ValueError("review revision is not an exact commit")
    tree = {}
    for entry in git(root, "ls-tree", "-r", "-z", "--full-tree", revision).split(b"\0"):
        if not entry:
            continue
        metadata, raw_path = entry.split(b"\t", 1)
        mode, kind, blob = metadata.decode("ascii").split()
        if mode not in {"100644", "100755"} or kind != "blob":
            continue
        path = raw_path.decode("utf-8")
        if path in tree or not SHA1.fullmatch(blob):
            raise ValueError("invalid reviewed tree identity")
        tree[path] = blob
    return tree


def reproduce(digest, content):
    if hashlib.sha256(content).hexdigest() == digest:
        return "EXACT_BYTES"
    # A Git text checkout may have converted LF to CRLF. Never normalize
    # binary data or an already mixed/newline-converted blob.
    if b"\0" in content or b"\r" in content:
        return None
    try:
        content.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if hashlib.sha256(content.replace(b"\n", b"\r\n")).hexdigest() == digest:
        return "CRLF_TEXT_BYTES"
    return None


def reconcile(root, payload):
    if payload.get("schema") != "zarc.implementation-assessments/2":
        raise ValueError("unsupported controlled register schema")
    rows = payload.get("records")
    if not isinstance(rows, list) or not rows:
        raise ValueError("records: invalid assessment records; expected a non-empty JSON list, got "
                         + type(rows).__name__)
    candidate = deepcopy(payload)
    trees, cache, identities = {}, {}, set()
    counts, unresolved = Counter(), []
    for record in candidate["records"]:
        rid = record.get("requirement_id")
        if not isinstance(rid, str) or not rid or rid in identities:
            raise ValueError("invalid or duplicate assessment identity")
        identities.add(rid)
        for key in ("reviewed_base", "allocation_review_base"):
            rev = record.get(key)
            if not isinstance(rev, str) or not SHA1.fullmatch(rev):
                raise ValueError("records[].%s for %s: invalid review revision %r; expected a "
                                 "40-character lower-case commit id" % (key, rid, rev))
            if rev not in trees:
                trees[rev] = reviewed_tree(root, rev)
        tree = trees[record["reviewed_base"]]
        pins = record.get("reviewed_files")
        if not isinstance(pins, dict) or not pins:
            raise ValueError("missing reviewed file identities")
        for path, digest in sorted(pins.items()):
            if not isinstance(path, str) or not path or not isinstance(digest, str) or not (
                    SHA1.fullmatch(digest) or SHA256.fullmatch(digest)):
                raise ValueError("invalid reviewed file identity")
            blob = tree.get(path)
            if blob is None:
                state = "ABSENT_AT_REVIEWED_BASE"
            elif SHA1.fullmatch(digest):
                state = "ALREADY_BLOB_IDENTITY" if digest == blob else "BLOB_IDENTITY_MISMATCH"
            else:
                key = (blob, digest)
                if key not in cache:
                    size = int(git(root, "cat-file", "-s", blob))
                    if size > MAX_BLOB:
                        cache[key] = "BLOB_SIZE_LIMIT"
                    else:
                        content = git(root, "cat-file", "blob", blob)
                        if len(content) != size:
                            raise ValueError("git cat-file blob " + blob + ": incomplete reviewed blob; "
                                             "expected " + str(size) + " bytes, read " + str(len(content)))
                        cache[key] = reproduce(digest, content) or "NOT_REPRODUCED"
                state = cache[key]
            counts[state] += 1
            if state in {"EXACT_BYTES", "CRLF_TEXT_BYTES", "ALREADY_BLOB_IDENTITY"}:
                pins[path] = blob
                # The emitted pin is a Git blob identity, so the record must declare
                # the matching algorithm: verify_assessment_pins cross-checks the
                # declared pin_algorithm against the hex length of every pin and
                # refuses a 40-hex blob ID under a sha256 declaration.
                record["pin_algorithm"] = "git-blob-sha1"
            else:
                unresolved.append({"requirement_id": rid, "path": path, "state": state,
                                   "recorded_identity": digest})
    report = {"schema": "zarc.assessment-identity-reconciliation/1",
              "records": len(rows), "pins": sum(counts.values()), "pin_states": dict(counts),
              "review_revisions": sorted(trees), "unresolved": unresolved,
              "controlled_writes": [], "acceptance": "NOT RUN"}
    return (None if unresolved else candidate), report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    out = resolve_report_path(args.out, ROOT,
                              phrase="output must be a new directory below build/",
                              usage=parser.error)
    raw = (ROOT / REGISTER).read_bytes()
    head = git(ROOT, "rev-parse", "HEAD").decode().strip()
    candidate, report = reconcile(ROOT, json.loads(raw, object_pairs_hook=unique))
    if git(ROOT, "rev-parse", "HEAD").decode().strip() != head or (ROOT / REGISTER).read_bytes() != raw:
        raise ValueError("checkout or controlled register changed during reconciliation")
    report.update(source_commit=head, register_sha256=hashlib.sha256(raw).hexdigest())
    out.mkdir(parents=True, exist_ok=False)
    (out / "report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if candidate is not None:
        (out / "candidate.json").write_text(json.dumps(candidate, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "unresolved"}, sort_keys=True))
    print("Unresolved pin instances:", len(report["unresolved"]))
    return 0 if candidate is not None else 2


if __name__ == "__main__":
    raise SystemExit(main())
