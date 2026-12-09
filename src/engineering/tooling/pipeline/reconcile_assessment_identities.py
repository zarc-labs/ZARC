"""Reconcile historical assessment content digests to the Git blob identity of the reviewed revision.

The assessment register recorded SHA-256 content digests. That format cannot be
compared with a Git blob identity, so every record was permanently stale and no
record could establish that the content it names is the content it inspected.

This tool re-encodes each recorded digest as the Git blob identity of the same
content at the record's own reviewed revision, and only after reproducing the
recorded digest from that revision's bytes (a CRLF text-mode check-out of the same
blob is reproduced as well). A digest that is not reproduced is never replaced: the
whole migration is refused and the register is left byte-for-byte unchanged.

What this tool never does: move a review base, change a disposition, finding,
review method or path, or record a new review. It also records an explicit review
depth, classified once from the recorded method and shown in the report for review;
afterwards the depth is read from the record, never from prose.

The default run is a dry run that writes only under build/. The controlled register
is written only with --apply from a clean tracked checkout whose revision does not
change during the run.
"""
# SPDX-License-Identifier: MIT
import argparse
from collections import Counter
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
ASSESSMENTS_REL = "docs/design/engineering-services/implementation-assessments.json"
DEFAULT_OUT = Path("build") / "reconcile-assessment-identities"
SCHEMA = "zarc.implementation-assessments/3"
COMMIT_ID = re.compile(r"[a-f0-9]{40}")
DEPTHS = {"EVIDENCE_GAP_ONLY", "DISCOVERY_ONLY", "SOURCE_INSPECTION_ONLY", "TECHNICAL_REVIEW_RECORDED"}
# The reviewer recorded the digest of a check-out, so a text-mode CRLF form of the
# same blob is the same content. Binary content has no such variant.
TEXT_LIMIT = 8 * 1024 * 1024


def load_json(path):
    """Controlled evidence: duplicate fields would silently discard a recorded value."""
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON field {key!r}: {path}")
            result[key] = value
        return result
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)


def git_text(root, *args):
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True)
    return result.stdout


def current_head(root):
    head = git_text(root, "rev-parse", "HEAD").strip()
    if not COMMIT_ID.fullmatch(head):
        raise ValueError("git rev-parse HEAD did not return a commit ID: " + repr(head))
    return head


def tracked_checkout_is_clean(root):
    return not git_text(root, "status", "--porcelain", "--untracked-files=no").strip()


def tree_identities(root, revision):
    """Blob identities of a revision's tree, the only identity a review can pin."""
    identities = {}
    for entry in subprocess.check_output(
            ["git", "ls-tree", "-r", "-z", "--full-tree", revision], cwd=root).decode("utf-8").split("\0"):
        if not entry:
            continue
        metadata, path = entry.split("\t", 1)
        mode, kind, digest = metadata.split()
        if kind != "blob":
            continue
        if path in identities:
            raise ValueError("duplicate tree entry: " + path)
        if mode in {"100644", "100755"}:
            identities[path] = digest
    return identities


class BlobReader:
    """One long-lived cat-file process; the working tree is never read."""

    def __init__(self, root):
        self.process = subprocess.Popen(["git", "cat-file", "--batch"], cwd=root,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def read(self, revision, path):
        self.process.stdin.write(f"{revision}:{path}\n".encode())
        self.process.stdin.flush()
        header = self.process.stdout.readline().decode().strip()
        if header.endswith("missing"):
            return None
        size = int(header.split()[2])
        payload = self.process.stdout.read(size)
        self.process.stdout.read(1)
        return payload

    def close(self):
        self.process.stdin.close()
        self.process.stdout.close()
        if self.process.wait() != 0:
            raise ValueError("git cat-file failed while reading reviewed content")


def reproduced(recorded, content):
    """The recorded digest must be reproduced by the blob, or by its text-mode check-out."""
    if content is None:
        return None
    if hashlib.sha256(content).hexdigest() == recorded:
        return "BLOB_CONTENT"
    if b"\0" not in content and len(content) <= TEXT_LIMIT:
        if hashlib.sha256(content.replace(b"\n", b"\r\n")).hexdigest() == recorded:
            return "BLOB_CONTENT_TEXT_MODE"
    return None


def classify_depth(method):
    """One recorded classification of the reviewer's prose; the register keeps the result."""
    if not isinstance(method, str) or not method.strip():
        raise ValueError("missing review method")
    if method.startswith("Evidence adequacy review"):
        return "EVIDENCE_GAP_ONLY"
    if method.startswith("Targeted tracked-source and evidence discovery"):
        return "DISCOVERY_ONLY"
    if method.startswith("AI-assisted"):
        # An inspection that records no execution and no independent review is not a
        # recorded technical review, whatever the record's disposition says.
        return "SOURCE_INSPECTION_ONLY"
    return "TECHNICAL_REVIEW_RECORDED"


def plan(records, trees, read):
    """Every pin must be established against its own revision before anything is written."""
    pin_states = Counter()
    details = []
    depths = Counter()
    pending = []
    for record in records:
        rid = record.get("requirement_id")
        base = record.get("reviewed_base")
        tree = trees.get(base)
        if tree is None:
            raise ValueError(f"review revision of {rid} is not an established commit: {base}")
        if record.get("allocation_review_base") not in trees:
            raise ValueError(f"allocation review revision of {rid} is not an established commit")
        pins = record.get("reviewed_files")
        if not isinstance(pins, dict) or not pins:
            raise ValueError(f"missing reviewed file identities: {rid}")
        converted = {}
        for path, recorded in sorted(pins.items()):
            blob = tree.get(path)
            if blob is None:
                state, identity = "ABSENT_AT_REVIEWED_BASE", recorded
            elif recorded == blob:
                state, identity = "ALREADY_BLOB_IDENTITY", blob
            elif COMMIT_ID.fullmatch(recorded):
                state, identity = "BLOB_IDENTITY_MISMATCH", recorded
            else:
                state = reproduced(recorded, read(base, path))
                identity = blob if state else recorded
            if state is None:
                state = "NOT_REPRODUCED"
            pin_states[state] += 1
            converted[path] = identity
            if identity != recorded:
                details.append({"requirement_id": rid, "path": path, "state": state,
                                "recorded_identity": recorded, "converted_identity": identity})
            if state in {"ABSENT_AT_REVIEWED_BASE", "BLOB_IDENTITY_MISMATCH", "NOT_REPRODUCED"}:
                pending.append({"requirement_id": rid, "path": path, "state": state})
        kept = record.get("review_depth")
        if kept is not None and kept not in DEPTHS:
            raise ValueError(f"invalid recorded review depth of {rid}: {kept!r}")
        depth = kept or classify_depth(record.get("review_method"))
        depths[depth] += 1
        converted_record = {}
        for key, value in record.items():
            converted_record[key] = converted if key == "reviewed_files" else value
            if key == "review_method" and "review_depth" not in record:
                converted_record["review_depth"] = depth
        record.clear()
        record.update(converted_record)
    return {"pin_states": dict(pin_states), "conversions": details,
            "review_depth_counts": dict(sorted(depths.items())),
            "unreconciled": pending, "pins": sum(pin_states.values())}


def reconcile(root, payload, read, trees=None):
    """Return the migrated payload and its report; the input object is not retained."""
    records = payload.get("records")
    if not isinstance(records, list) or not records:
        raise ValueError("invalid assessment records")
    if len({record.get("requirement_id") for record in records}) != len(records):
        raise ValueError("duplicate assessment identity")
    revisions = sorted({record.get("reviewed_base") for record in records}
                       | {record.get("allocation_review_base") for record in records})
    for revision in revisions:
        if not isinstance(revision, str) or not COMMIT_ID.fullmatch(revision):
            raise ValueError("invalid review revision: " + repr(revision))
    if trees is None:
        trees = {}
        for revision in revisions:
            resolved = subprocess.run(["git", "rev-parse", "--verify", "--quiet", revision + "^{commit}"],
                                      cwd=root, capture_output=True, text=True)
            if resolved.returncode != 0 or resolved.stdout.strip() != revision:
                raise ValueError("review revision does not name a commit in this repository: " + revision)
            trees[revision] = tree_identities(root, revision)
    summary = plan(records, trees, read)
    payload["schema"] = SCHEMA
    summary["review_revisions"] = revisions
    return payload, summary


def publish(out, files):
    """Render every payload, then rename the complete set into place."""
    staging = out.with_name(out.name + ".staging")
    if out.exists() or staging.exists():
        raise FileExistsError(f"{out}: report already exists; a new observation needs a new directory")
    staging.mkdir(parents=True)
    try:
        for name, payload in files:
            (staging / name).write_bytes(payload)
        os.replace(staging, out)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true",
                        help="write the controlled assessment register; requires a clean tracked checkout "
                             "and a fully reproducible pin set")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT,
                        help="report directory, under build/ (default: build/reconcile-assessment-identities)")
    args = parser.parse_args(argv)
    root = REPO_ROOT
    out = (root / args.out).resolve()
    if not out.is_relative_to((root / "build").resolve()):
        parser.error("output must be under build/")
    if out.exists() or out.with_name(out.name + ".staging").exists():
        print(f"REFUSED: {out} already exists; a new observation needs a new directory", file=sys.stderr)
        return 2
    head = current_head(root)
    path = root / ASSESSMENTS_REL
    reader = BlobReader(root)
    try:
        payload, summary = reconcile(root, load_json(path), reader.read)
    finally:
        reader.close()
    report = {"schema": "zarc.assessment-identity-reconciliation/1", "source_commit": head,
              "controlled_document": ASSESSMENTS_REL, "mode": "apply" if args.apply else "dry-run",
              "records": len(payload["records"]), **summary,
              "controlled_writes": [],
              "limitations": ["Only content identity is re-encoded; every disposition, finding, method and base is preserved.",
                              "A reproduced digest establishes that the pin described the reviewed revision, not that the review was adequate.",
                              "Staleness is still computed against the current tree, so a changed reviewed file remains stale."]}

    def observe(action):
        report["action"] = action
        publish(out, [("identity-reconciliation-report.json",
                       (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))])

    if summary["unreconciled"]:
        print(f"REFUSED: {len(summary['unreconciled'])} recorded digests are not reproduced at their reviewed "
              "revision; the controlled register is unchanged.", file=sys.stderr)
        observe("refused: the register is unchanged until every recorded digest is reproduced")
        return 2
    print(f"{summary['pins']} pins established at {len(summary['review_revisions'])} reviewed revision(s); "
          + json.dumps(summary["pin_states"], sort_keys=True) + "; depth "
          + json.dumps(summary["review_depth_counts"], sort_keys=True))
    if not args.apply:
        observe("dry run: the controlled register is unchanged")
        print("Dry run: " + ASSESSMENTS_REL + " unchanged; report under "
              + out.relative_to(root).as_posix() + ". Re-run with --apply from a clean checkout.")
        return 0
    if not tracked_checkout_is_clean(root):
        observe("refused: --apply requires a clean tracked checkout")
        print("REFUSED: --apply writes a controlled document only from a clean tracked checkout.",
              file=sys.stderr)
        return 2
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    if current_head(root) != head:
        raise ValueError("the checkout revision changed while identities were reconciled")
    path.write_bytes(text.encode("utf-8"))
    report["controlled_writes"] = [ASSESSMENTS_REL]
    observe("applied: identities re-encoded at the recorded revisions")
    print(f"Applied: re-encoded {len(summary['conversions'])} pins in {ASSESSMENTS_REL}; "
          f"schema {SCHEMA}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
