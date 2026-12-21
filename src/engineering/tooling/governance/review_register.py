# SPDX-License-Identifier: Apache-2.0
"""Build the revision-bound every-file review register and police its currency.

Issue #1226 WP24 asks for an every-file review record bound to an exact revision.
``docs/governance/audit-snapshots/2026-12-16-exact-main-review-register.json`` was
complete for the commit it named — its 2456 rows reproduce that tree exactly — but no
gate read it, so it drifted. Measured against ``963d1cf8`` it lacks 221 tracked paths
and names 23 paths that no longer exist. A dated snapshot is an immutable historical
record, so the drift cannot be repaired inside the old file; this module derives a new
dated snapshot from ``git ls-tree`` and reports every way a published register has
fallen out of step with the tip it is checked against.

What a row is allowed to say:

* ``git_blob``, ``bytes`` and ``mode`` come from the tree object, never from prose;
* ``review_scope`` is inherited from the prior register only when the blob recorded
  there equals the blob at this revision, which is all "unchanged" means here. This
  module asserts no content review of its own: a path whose bytes changed, and a path
  that is new, is recorded ``METADATA_ONLY`` until someone reads it;
* ``semantic_review_complete`` is true only if every row carries a content scope.

The register carries no row for itself: a manifest cannot hold the digest of the object
that contains it, and the 2026-12-16 snapshot follows the same rule. Currency is
therefore "the rows equal the tip's tracked tree except this one file". A commit that
changes no path content owes no regeneration, because every recorded digest still
describes the bytes under review; a commit that adds, deletes, edits or re-modes a path
fails ``check`` until the register is regenerated.

Two bindings, because the binding above is what made a content commit and its register
two commits. A register states which it is in ``revision_binding``:

* ``COMMIT`` (the historical form, and the default when the field is absent): the rows
  reproduce ``source_commit``, a commit that must be an ancestor of the tip the register
  is read at. The register is therefore committed one commit after the revision it names.
* ``TREE``: the rows reproduce the tree of the commit that carries this file, apart from
  this file's own path. It names no commit, because none exists yet when it is written —
  ``--staged`` derives the rows from the index. One commit can then carry both the content
  change and its register. The gate reads the register out of a commit object either way
  (``load_record``), so a ``TREE`` register still describes committed bytes only: rows
  copied into a tree they do not describe fail as ``TRACKED_PATH_WITHOUT_ROW``,
  ``RECORDED_DIGEST_STALE`` or ``RECORDED_SHAPE_STALE`` exactly as before, and a
  ``TREE`` register that also claims a ``source_commit`` is a finding rather than a merge
  of the two forms.

Run from the repository root:
    PYTHONPATH=src python -m engineering.tooling.governance.review_register --check
    PYTHONPATH=src python -m engineering.tooling.governance.review_register --write \
        --revision <40-hex> --date <YYYY-MM-DD>

    # one commit for a change and its register: stage, publish, add, commit
    git add -A
    PYTHONPATH=src python -m engineering.tooling.governance.review_register --write \
        --staged --replace-existing --date <YYYY-MM-DD>
    git add <register> && git commit
    PYTHONPATH=src python -m engineering.tooling.governance.review_register --check

Exit status is 0 when the published register passes, 1 when it reports findings, and 2
when an input is missing or malformed so that nothing could be measured. A register is
review input: it records no approval, acceptance or reviewer disposition.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]

SCHEMA = "zarc.dated-source-review-supplement/1"
SCOPE = "NON_NORMATIVE_REVIEW_INPUT_NOT_ACCEPTANCE"
REPOSITORY = "zarc-labs/ZARC"
COLUMNS = ["path", "git_blob", "bytes", "mode", "delta_from_2026_12_16", "review_scope"]
UNCHANGED = "UNCHANGED"
CHANGED = "CHANGED"
ADDED = "ADDED"
DELTAS = (UNCHANGED, CHANGED, ADDED)
METADATA_ONLY = "METADATA_ONLY"
CONTENT_ACCESSED = "CONTENT_ACCESSED_TARGETED_REVIEW"
SCOPES = (METADATA_ONLY, CONTENT_ACCESSED)
FILE_MODES = ("100644", "100755")
APPROVAL = "PENDING"
MAX_REPORTED = 12
COMMIT_ID = re.compile(r"[0-9a-f]{40}")
DATE_ID = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
COMMIT_BINDING = "COMMIT"
TREE_BINDING = "TREE"
BINDINGS = (COMMIT_BINDING, TREE_BINDING)
STAGED = "STAGED"
SNAPSHOT_DIR = "docs/governance/audit-snapshots"
PRIOR_REGISTER = f"{SNAPSHOT_DIR}/2026-12-16-exact-main-review-register.json"
REGISTER = f"{SNAPSHOT_DIR}/2026-12-18-exact-revision-review-register.json"
CAMPAIGN = "tests/test_review_register_currency.py"
BASE_REVISION = "963d1cf80fe28f87cd00ff32fe1966e0c8151839"
MISSING_AT_BASE = 221
STALE_AT_BASE = 23


class Refused(Exception):
    """A required input is absent or malformed, so no register verdict exists."""


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], stdin=subprocess.DEVNULL,
                          capture_output=True, check=True).stdout


def resolve(root, revision, kind="commit"):
    """Exact object identity, so a register never names a moving ref.

    ``kind`` is ``"commit"`` for a revision-bound register and ``"tree"`` for a
    tree-bound one. Neither accepts a moving ref, and both require a full identity.
    """
    if kind not in ("commit", "tree"):
        raise Refused(f"no object identity of kind {kind!r} can be resolved")
    try:
        value = git(root, "rev-parse", "--verify", f"{revision}^{{{kind}}}").decode().strip()
    except (subprocess.CalledProcessError, UnicodeError) as error:
        raise Refused(f"revision {revision} does not resolve to a {kind}") from error
    if not COMMIT_ID.fullmatch(value):
        raise Refused(f"revision {revision} is not a full {kind} identity")
    return value


def tracked_tree(root, revision, kind="commit"):
    """(object, path -> (mode, blob, bytes), non-blob paths) at an exact commit or tree."""
    object_id = resolve(root, revision, kind)
    try:
        raw = git(root, "ls-tree", "-r", "-z", "-l", object_id)
    except subprocess.CalledProcessError as error:
        raise Refused(f"tracked tree unreadable at {object_id}") from error
    entries, special = {}, []
    for record in raw.split(b"\0"):
        if not record:
            continue
        metadata, path = record.split(b"\t", 1)
        mode, kind_name, blob, size = metadata.decode("ascii").split()
        name = path.decode("utf-8")
        if name in entries:
            raise Refused(f"tracked path reported twice at {object_id}: {name}")
        if kind_name != "blob":
            special.append(name)
            continue
        entries[name] = (mode, blob, None if size == "-" else int(size))
    if not entries:
        raise Refused(f"no tracked blobs reported at {object_id}")
    return object_id, entries, special


def staged_tree(root):
    """The index as one exact tree identity, so a register can precede its own commit.

    ``git write-tree`` refuses an unmerged index, so a half-merged tree never yields a
    register. The object it writes is the staged tree: the commit that follows carries the
    same entries apart from the register file this tool is about to rewrite.
    """
    try:
        value = git(root, "write-tree").decode().strip()
    except subprocess.CalledProcessError as error:
        raise Refused("the staged index does not form a tree (unmerged paths?)") from error
    if not COMMIT_ID.fullmatch(value):
        raise Refused("the staged index did not yield a full tree identity")
    return value



def load_record(root, revision, path):
    """Parse a dated register from the object store, so a dirty worktree cannot flatter it."""
    try:
        raw = git(root, "cat-file", "blob", f"{revision}:{path}")
    except subprocess.CalledProcessError as error:
        raise Refused(f"{path} is not readable at {revision}") from error
    try:
        document = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as error:
        raise Refused(f"{path} is not readable JSON: {error}") from error
    if not isinstance(document, dict) or not isinstance(document.get("files"), list):
        raise Refused(f"{path} is not a review register")
    return document


def resolve_blob(root, revision, path):
    try:
        return git(root, "rev-parse", f"{revision}:{path}").decode().strip()
    except subprocess.CalledProcessError as error:
        raise Refused(f"{path} is not tracked at {revision}") from error


def recorded_rows(document):
    """path -> row for a register, refusing a row that does not match its own columns."""
    columns = document.get("file_columns") or []
    if "path" not in columns or "git_blob" not in columns or "review_scope" not in columns:
        raise Refused("register declares no path, git_blob or review_scope column")
    rows = {}
    for row in document.get("files") or []:
        if not isinstance(row, list) or len(row) != len(columns):
            raise Refused("register row does not match its declared columns")
        path = row[columns.index("path")]
        if not isinstance(path, str) or not path:
            raise Refused(f"register path absent: {path!r}")
        if path in rows:
            raise Refused(f"register path repeated: {path}")
        rows[path] = row
    return columns, rows


def carry(document):
    """(blob, scope) per path for one earlier register: the only source of a scope claim."""
    columns, rows = recorded_rows(document)
    blob_at, scope_at = columns.index("git_blob"), columns.index("review_scope")
    return ({name: row[blob_at] for name, row in rows.items()},
            {name: row[scope_at] for name, row in rows.items()})


def build_rows(entries, prior_blobs, prior_scopes):
    """One row per tracked path, sorted by path, with an inherited scope or METADATA_ONLY."""
    rows = []
    for path in sorted(entries):
        mode, blob, size = entries[path]
        before = prior_blobs.get(path)
        if before is None:
            delta, scope = ADDED, METADATA_ONLY
        elif before == blob:
            # Identical bytes: the earlier row's scope still describes these bytes.
            delta = UNCHANGED
            scope = prior_scopes.get(path, METADATA_ONLY)
        else:
            delta, scope = CHANGED, METADATA_ONLY
        rows.append([path, blob, size, mode, delta, scope])
    return rows


def delta_column(prior_date):
    """The fifth column names the baseline it compares against, as the 2026-12-16 one did.

    ``delta_from_2026_12_13`` in the prior register meant "delta from the 2026-12-13
    inventory", so the column is derived from the register actually used, never hardcoded:
    re-deriving against a later baseline cannot leave a stale date in the header.
    """
    if not DATE_ID.fullmatch(str(prior_date)):
        raise Refused(f"prior register declares no usable date: {prior_date!r}")
    return f"delta_from_{str(prior_date).replace('-', '_')}"


def build(root, revision, date_value, prior_path=PRIOR_REGISTER, output=REGISTER,
          binding=COMMIT_BINDING):
    """The dated register for one exact commit or tree, derived entirely from tree objects.

    ``output`` is the snapshot being produced. It is never rowed, whether or not an earlier
    commit already carried it, because the bytes about to be written cannot be described by
    the object that holds them.

    ``binding`` decides what the document is allowed to claim. ``COMMIT_BINDING`` names
    ``revision`` as ``source_commit`` and reproduces its tree. ``TREE_BINDING`` takes the
    rows from the tree ``revision`` resolves to (or from the index when ``revision`` is
    ``STAGED``) and names no commit at all: the commit carrying the register does not exist
    yet, and an identity recorded here would have to be re-derived by the reader anyway.
    """
    if not DATE_ID.fullmatch(date_value):
        raise Refused(f"date {date_value!r} is not YYYY-MM-DD")
    if binding not in BINDINGS:
        raise Refused(f"binding {binding!r} is not one of {', '.join(BINDINGS)}")
    if binding == TREE_BINDING:
        tree = staged_tree(root) if revision == STAGED else resolve(root, revision, "tree")
        _, entries, special = tracked_tree(root, tree, "tree")
        source_commit = None
    else:
        source_commit, entries, special = tracked_tree(root, revision)
    entries.pop(output, None)
    read_from = tree if binding == TREE_BINDING else source_commit
    prior_document = load_record(root, read_from, prior_path)
    prior_blobs, prior_scopes = carry(prior_document)
    columns = prior_document.get("file_columns") or []
    if columns[:4] != COLUMNS[:4] or columns[5:] != COLUMNS[5:]:
        raise Refused(f"{prior_path} columns are not a review register shape: {columns}")
    # This register's delta column names the baseline its rows were computed against, which
    # is the prior register's own date. The prior's fifth column names its earlier baseline.
    columns = COLUMNS[:4] + [delta_column(prior_document.get("date"))] + COLUMNS[5:]
    if output in prior_blobs:
        prior_blobs.pop(output)
        prior_scopes.pop(output)
    rows = build_rows(entries, prior_blobs, prior_scopes)
    removed = sorted(path for path in prior_blobs if path not in entries)
    counts = {name: sum(1 for row in rows if row[4] == name) for name in (UNCHANGED, CHANGED, ADDED)}
    content = sum(1 for row in rows if row[5] == CONTENT_ACCESSED)
    metadata = len(rows) - content
    stamp = date_value.replace("-", "")
    if binding == TREE_BINDING:
        # No commit identity is quoted: none exists yet, and a reader re-derives the tree
        # from the commit that carries the file, so a stale identity here could only mislead.
        row_claim = ("Every path tracked in the tree that carries this register has exactly "
                     "one row, apart from this file's own path, because a dated manifest "
                     "cannot hold the digest of the object that contains it. This register "
                     "names no source commit: it was derived from a tree before the commit "
                     "that carries it existed, and the gate reads it back out of a commit "
                     "object, so the rows it publishes are the bytes committed at the "
                     "revision they are checked at. Currency is measured as the rows "
                     f"equalling that tip's tracked tree apart from this file, by {CAMPAIGN}.")
        byte_claim = ("Byte, mode and digest fields are read from git tree objects of the "
                      "tree this register was published from. No file content was rendered, "
                      "executed or built to produce this register.")
    else:
        row_claim = (f"Every path tracked at {source_commit} carries exactly one row; the "
                     "register omits only its own path, because a dated manifest cannot hold "
                     "the digest of the object that contains it. Currency is measured as the "
                     "rows equalling the tip's tracked tree apart from this file, by "
                     f"{CAMPAIGN}.")
        byte_claim = ("Byte, mode and digest fields are read from git tree objects at the "
                      "named commit. No file content was rendered, executed or built to "
                      "produce this register.")
    limitations = [
        row_claim,
        "review_scope is inherited from the prior register only while the recorded blob "
        "equals the blob at this revision. A path that is new or whose bytes changed is "
        f"recorded {METADATA_ONLY}: {metadata} of {len(rows)} rows are {METADATA_ONLY} and "
        f"{content} carry {CONTENT_ACCESSED}. No content review, reviewer, approver or "
        "acceptance disposition is recorded or implied here.",
        byte_claim,
        f"Historical records are immutable: {PRIOR_REGISTER} and the earlier inventories "
        "were not edited, and their gap records stay open under their own IDs in "
        "docs/governance/master-task-register.csv.",
    ]
    if special:
        limitations.append(f"{len(special)} tracked entries are not plain files: "
                           + ", ".join(sorted(special)[:MAX_REPORTED]))
    where = source_commit[:12] if binding == COMMIT_BINDING else "the tree carrying this file"
    return {
        "schema": SCHEMA,
        "scope": SCOPE,
        "repository": REPOSITORY,
        "revision_binding": binding,
        "source_commit": source_commit if binding == COMMIT_BINDING else None,
        "tree_api_reported_identity": source_commit if binding == COMMIT_BINDING else None,
        "date": date_value,
        "limitations": limitations,
        "inputs": [{"path": prior_path, "blob": resolve_blob(root, read_from, prior_path)}],
        "summary": {
            "tracked": len(rows),
            "bytes": sum(row[2] or 0 for row in rows),
            "previous_inventory": len(prior_blobs),
            "added": counts[ADDED],
            "changed": counts[CHANGED],
            "unchanged": counts[UNCHANGED],
            "removed": len(removed),
            "content_accessed": content,
            "metadata_only": metadata,
            "special_entries": len(special),
            "semantic_review_complete": bool(rows) and content == len(rows),
            "approval": APPROVAL,
        },
        "gap_register": [
            {
                "id": f"ZR-{stamp}-01",
                "priority": "P1",
                "state": "OPEN",
                "finding": (f"Content review is inherited here, not performed: {content} of "
                            f"{len(rows)} paths carry {CONTENT_ACCESSED} and {metadata} are "
                            f"{METADATA_ONLY} at {where}. Every-file review is not "
                            "complete at this revision."),
                "owner": "Engineering owner",
                "closure": ("Read each path and record the content scope only for the blob "
                            "actually read, then regenerate the dated register."),
            },
            {
                "id": f"ZR-{stamp}-02",
                "priority": "P1",
                "state": "OPEN",
                "finding": (f"{len(removed)} paths named by the prior register are absent "
                            "from this tree. Their assessment records stay historical "
                            "freshness gaps, carried through the existing pin drift ledger "
                            "rather than by rewriting an immutable snapshot."),
                "owner": "Engineering owner",
                "closure": ("Re-review changed, moved and removed paths against current "
                            "source through the existing pin drift ledger."),
            },
        ],
        "removed_paths": removed,
        "file_columns": columns,
        "files": rows,
    }


def render(document):
    """The published byte form: compact, key order preserved, newline terminated."""
    return json.dumps(document, separators=(",", ":")) + "\n"


def write(root, revision, date_value, output, prior_path, replace=False,
          binding=COMMIT_BINDING):
    """Publish a dated snapshot.

    A snapshot whose bytes would change is refused unless ``replace`` is given: the register
    the gate polices is a living record that must follow the tip, while every other dated
    snapshot is immutable history.
    """
    document = render(build(root, revision, date_value, prior_path, output, binding))
    target = Path(root) / output
    if target.exists() and target.read_text(encoding="utf-8") != document and not replace:
        raise Refused(f"{output} already exists and differs; pass replace to re-publish the "
                      "living register, never to rewrite historical dated snapshots")
    target.parent.mkdir(parents=True, exist_ok=True)
    # Bytes, not text: the published form is the rendered form, so a Windows checkout cannot
    # store CRLF inside the record the digest gate compares against git objects.
    target.write_bytes(document.encode("utf-8"))
    return document


def finding(findings, kind, items=(), **extra):
    """Record a defect. A clean measurement is the absence of an entry, not an empty one."""
    items = list(items)
    if not items and not extra:
        return
    entry = {"kind": kind, "count": len(items)}
    entry.update(extra)
    entry["examples"] = items[:MAX_REPORTED]
    findings.append(entry)


def check(root, register_path=REGISTER, tip="HEAD"):
    """Every way a published register has fallen out of step with the tip it is read at.

    Returns (findings, counts). A finding is a defect in the register, never a verdict on
    the files it lists. ``register_path`` is repository-relative POSIX.
    """
    root = Path(root)
    tip_commit, head, head_special = tracked_tree(root, tip)
    document = load_record(root, tip_commit, register_path)
    findings, counts, skips = [], {}, []
    columns = document.get("file_columns")
    if not isinstance(columns, list) or columns[:4] != COLUMNS[:4] or columns[5:] != COLUMNS[5:]:
        finding(findings, "DECLARED_COLUMNS_DIFFER", declared=columns,
                fixed=COLUMNS[:4] + COLUMNS[5:])
        columns = COLUMNS
    for field, expected in (("schema", SCHEMA), ("scope", SCOPE), ("repository", REPOSITORY)):
        if document.get(field) != expected:
            finding(findings, f"DECLARED_{field.upper()}_DIFFERS", declared=document.get(field),
                    expected=expected)
    if not DATE_ID.fullmatch(str(document.get("date"))):
        finding(findings, "DECLARED_DATE_UNPARSED", declared=document.get("date"))
    # A register states which identity it is bound to. A missing token is the historical
    # commit binding, which every published snapshot before this field existed declared.
    named = str(document.get("source_commit"))
    binding = document.get("revision_binding")
    if binding is None:
        binding = COMMIT_BINDING
    if binding not in BINDINGS:
        finding(findings, "REVISION_BINDING_UNDECLARED", [str(binding)])
        binding = COMMIT_BINDING
    if binding == TREE_BINDING and document.get("source_commit") is not None:
        # A tree-bound register carries no commit identity to vouch for, so one that names a
        # commit is claiming an ancestry the file cannot support.
        finding(findings, "TREE_BOUND_REGISTER_NAMES_A_COMMIT", [named])
    if binding == COMMIT_BINDING and not COMMIT_ID.fullmatch(named):
        finding(findings, "DECLARED_REVISION_IMPRECISE", declared=named)
        counts["tip"] = tip_commit
        return findings, counts

    rows = {}
    for row in document.get("files") or []:
        if not isinstance(row, list) or len(row) != len(columns):
            finding(findings, "ROW_ARITY_DIFFERS", [str(row)[:120]])
            continue
        path = row[0]
        if not isinstance(path, str) or not path or path.startswith("./") or "\\" in path:
            finding(findings, "ROW_PATH_IMPOSSIBLE", [str(path)[:120]])
            continue
        if path in rows:
            finding(findings, "ROW_REPEATED", [path])
            continue
        rows[path] = row
    if sorted(rows) != list(rows):
        finding(findings, "ROWS_UNORDERED")

    # A register describes the tip it was generated at, so it cannot describe itself.
    if register_path in rows:
        finding(findings, "REGISTER_DESCRIBES_ITSELF", [register_path])
    expected_paths = {path for path in head if path != register_path}
    covered = set(rows)
    # The estate's defect, both directions: paths no row mentions, and rows with no path.
    finding(findings, "TRACKED_PATH_WITHOUT_ROW", sorted(expected_paths - covered))
    finding(findings, "ROW_NAMES_ABSENT_PATH", sorted(covered - expected_paths))
    # Rows that survive but describe different bytes: the declared revision is stale.
    drift, shape = [], []
    for path in sorted(covered & expected_paths):
        mode, blob, size = head[path]
        row = rows[path]
        if row[1] != blob:
            drift.append(path)
        if row[3] != mode or row[2] != size:
            shape.append(path)
    finding(findings, "RECORDED_DIGEST_STALE", drift)
    finding(findings, "RECORDED_SHAPE_STALE", shape)
    if head_special:
        finding(findings, "TRACKED_ENTRY_NOT_A_PLAIN_FILE", sorted(head_special))

    # Vocabulary stays closed: an unknown token is a finding, never a silent pass.
    finding(findings, "REVIEW_SCOPE_UNDECLARED", sorted(p for p, r in rows.items() if r[5] not in SCOPES))
    finding(findings, "REVISION_DELTA_UNDECLARED", sorted(p for p, r in rows.items() if r[4] not in DELTAS))
    finding(findings, "RECORDED_MODE_UNDECLARED", sorted(p for p, r in rows.items() if r[3] not in FILE_MODES))
    finding(findings, "RECORDED_SIZE_IMPOSSIBLE",
            sorted(p for p, r in rows.items() if not isinstance(r[2], int) or r[2] < 0))
    finding(findings, "RECORDED_DIGEST_IMPRECISE",
            sorted(p for p, r in rows.items() if not COMMIT_ID.fullmatch(str(r[1]))))

    # A content scope must trace to a real earlier row for the very same bytes.
    content = sorted(p for p, r in rows.items() if r[5] == CONTENT_ACCESSED)
    declared_inputs = [str(item.get("path")) for item in document.get("inputs") or []
                       if str(item.get("path", "")).endswith(".json")]
    prior_blobs = prior_scopes = None
    refused = []
    prior_document = None
    for prior_path in declared_inputs:
        try:
            prior_document = load_record(root, tip_commit, prior_path)
            prior_blobs, prior_scopes = carry(prior_document)
            break
        except Refused as error:
            refused.append(f"{prior_path}: {error}")
    removed = None
    if prior_blobs is None:
        skips.append("no declared input parses as a register, so content scopes are "
                     "unattributed" + (f" ({'; '.join(refused)[:200]})" if refused else ""))
    else:
        finding(findings, "CONTENT_SCOPE_UNSUPPORTED",
                [path for path in content
                 if prior_blobs.get(path) != head.get(path, (None, rows[path][1]))[1]
                 or prior_scopes.get(path) != CONTENT_ACCESSED])
        removed = sorted(path for path in prior_blobs if path not in head)
        expected_column = delta_column(prior_document.get("date"))
        if isinstance(document.get("file_columns"), list) and len(columns) == 6                 and columns[4] != expected_column:
            finding(findings, "DELTA_COLUMN_NAMES_WRONG_BASELINE", declared=columns[4],
                    expected=expected_column)

    # Summary claims are recomputed from the rows, never trusted.
    summary = document.get("summary") or {}
    measured = {
        "tracked": len(rows),
        "bytes": sum(row[2] for row in rows.values() if isinstance(row[2], int)),
        "content_accessed": len(content),
        "metadata_only": len(rows) - len(content),
        "unchanged": sum(1 for row in rows.values() if row[4] == UNCHANGED),
        "changed": sum(1 for row in rows.values() if row[4] == CHANGED),
        "added": sum(1 for row in rows.values() if row[4] == ADDED),
    }
    if removed is not None:
        measured["removed"] = len(removed)
    for field, value in measured.items():
        if summary.get(field) != value:
            finding(findings, "SUMMARY_FIELD_STALE", [field], recorded=summary.get(field),
                    measured=value)
    complete = bool(rows) and len(content) == len(rows)
    if summary.get("semantic_review_complete") is not complete:
        finding(findings, "SEMANTIC_REVIEW_OVERCLAIMED", recorded=summary.get("semantic_review_complete"),
                measured=complete)
    if summary.get("approval") != APPROVAL:
        finding(findings, "APPROVAL_DISPOSITION_RECORDED", recorded=summary.get("approval"))

    # A commit-bound register must name a real ancestor whose tree these rows reproduce. A
    # tree-bound register names no commit: its claim is the tree it sits in, which the row
    # comparisons above measure against exactly one tip, and against nothing else.
    if binding == COMMIT_BINDING:
        try:
            declared_commit, declared_tree, _ = tracked_tree(root, named)
        except Refused as error:
            declared_commit = declared_tree = None
            skips.append(f"declared revision unreadable in this clone: {error}")
        if declared_tree is not None:
            try:
                git(root, "merge-base", "--is-ancestor", declared_commit, tip_commit)
            except subprocess.CalledProcessError:
                finding(findings, "DECLARED_REVISION_NOT_ANCESTRAL", declared=declared_commit)
            exempt = {register_path}
            asymmetry = sorted((set(declared_tree) - exempt) ^ (covered - exempt))
            finding(findings, "ROWS_NOT_EQUAL_TO_DECLARED_TREE", asymmetry)
            finding(findings, "RECORDED_DIGEST_NOT_AT_DECLARED_REVISION",
                    [path for path in sorted(covered & set(declared_tree))
                     if rows[path][1] != declared_tree[path][1]])

    counts.update({"tip": tip_commit, "binding": binding,
                   "declared": named if binding == COMMIT_BINDING else None,
                   "rows": len(rows),
                   "tracked_at_tip": len(head), "content_accessed": len(content),
                   "metadata_only": len(rows) - len(content), "skips": skips})
    return findings, counts


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--revision", help="exact commit the rows describe")
    parser.add_argument("--date", help="snapshot date YYYY-MM-DD")
    parser.add_argument("--prior", default=PRIOR_REGISTER,
                        help="register whose dispositions are carried forward")
    parser.add_argument("--output", default=REGISTER, help="dated snapshot to write or check")
    parser.add_argument("--tip", default="HEAD", help="revision the register is checked against")
    parser.add_argument("--write", action="store_true", help="publish the dated register")
    parser.add_argument("--check", action="store_true", help="report register drift")
    parser.add_argument("--staged", action="store_true",
                        help="with --write: take the rows from the staged index tree, so one "
                             "commit can carry both a change and its register (tree-bound)")
    parser.add_argument("--tree", help="with --write: exact tree-ish the rows are derived from "
                                       "instead of a commit (tree-bound)")
    parser.add_argument("--replace-existing", action="store_true",
                        help="re-publish the living register the gate polices")
    args = parser.parse_args(argv)
    try:
        if args.write:
            tree_bound = args.staged or args.tree is not None
            if args.staged and args.tree is not None:
                raise Refused("--staged and --tree are alternatives: name one source of rows")
            if tree_bound and args.revision:
                raise Refused("--staged/--tree replace --revision; a tree-bound register "
                              "reproduces no commit")
            if not tree_bound and not args.revision:
                raise Refused("--write needs --revision, or --staged/--tree for a "
                              "tree-bound register")
            if not args.date:
                raise Refused("--write needs --date")
            revision = STAGED if args.staged else (args.tree or args.revision)
            binding = TREE_BINDING if tree_bound else COMMIT_BINDING
            document = json.loads(write(args.root, revision, args.date, args.output,
                              args.prior, args.replace_existing, binding))
            print(json.dumps({"output": args.output, "binding": binding,
                              "summary": document["summary"]}, separators=(",", ":")))
            return 0
        if args.staged or args.tree is not None:
            raise Refused("--staged/--tree belong to --write: a check reads a register from a "
                          "commit, never from an index")
        findings, counts = check(args.root, args.output, args.tip)
        print(json.dumps({"register": args.output, "counts": counts, "findings": findings},
                         indent=2, sort_keys=True))
        return 1 if findings else 0
    except Refused as error:
        print(f"Review register refused: {error}", file=sys.stderr)
        return 2
    except subprocess.CalledProcessError as error:
        print("Review register git failure: "
              f"{error.stderr.decode('utf-8', 'replace')[:400]}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
