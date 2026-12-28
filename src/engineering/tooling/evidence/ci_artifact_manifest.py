# SPDX-License-Identifier: Apache-2.0
"""Produce and check the in-tree CI-artifact digest manifest ZARC-REV-000003 asks for.

Audit finding **ZARC-REV-000003** (P2) states the gap in one sentence, recorded verbatim in
the controlled blocker list of `simulation/evidence-claims.json`
(`unresolved_blockers[1]`):

    "ZARC-REV-000003 acceptance: no in-tree artifact binding exists yet. Publishing CI
    artifacts into the tree, or a digest manifest that a runner regenerates and checks, is
    still open."

This module is the second of those two options: the **producer** (`--record`) and the
**checker** (`--check`) of a digest manifest a hosted runner regenerates and verifies. It is
deliberately only that. It creates the *route* an executed result travels along; it never
creates an executed result.

Why the route was missing
-------------------------
`docs/traceability/mappings/requirements-to-evidence.csv` measured 428 rows / 428
`In_Tree_Binding=NONE` / 428 `Evidence_Status=MISSING`, and `coverage.json` reported
`evidence_integrity` 0/382 from a **literal zero** in the generator rather than from a
computation. Even if a CI run had produced a digest-bound artifact, the register had no way
to record it: the binding columns were unwired, so the metric was structurally 0.

The honesty contract this module enforces
-----------------------------------------
A binding row is admissible only when every one of these holds, and `--check` re-tests all
of them on the committed bytes:

1. **Real bytes.** `artifact.path` is a file in this working tree *and* tracked by git, so a
   row cannot name an artifact nobody retained.
2. **Recomputed digest.** `sha256`, `bytes` and `git_blob` are recomputed from those bytes at
   record time. A caller-supplied digest is accepted only when it agrees; it is never trusted,
   so a manifest cannot assert a checksum no file carries.
3. **Verdict from the artifact, not from the author.** A `verdict` other than `NOT RUN` must
   equal the value the artifact's own JSON bytes carry at `verdict_field`. The result is read
   out of the retained artifact; it is not typed into the manifest.
4. **Hosted provenance.** `produced_by` names a workflow file that exists, a digit-only run id,
   a URL ending in that run id, and a revision that resolves as a commit in this repository and
   sits inside the lineage of `HEAD` -- the same law
   `engineering.tooling/simulation/simulation_evidence_claims.py` already applies to a
   `retained_in_tree` binding, imported here rather than restated so there is one rule.
5. **Summary is derived.** `counts` and `status` are computed from the binding rows. Editing
   them by hand makes `--check` fail; there is no field that states "evidence integrity"
   independently of the rows behind it.
6. **Obligation resolves.** Every `obligation_id` is one of the 428 controlled obligations
   (382 requirements + 46 clauses), so a binding cannot attach evidence to a requirement that
   does not exist.

Because of 1-3, **the committed manifest carries zero bindings**: no ZARC lane has yet
published a digest-bound CI artifact into the tree, and the truthful state is
`NO_BINDING_ATTESTED`. That is the measured state, not a target, and filling it by hand would
be exactly the self-certification WP13 forbids. The `master-rtm` register stays
`NONE` / `MISSING` for all 428 obligations until a hosted run appends a real row.

Run:  python -m engineering evidence ci-artifact-manifest [--check | --record [--source FILE]]
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

from engineering.tooling import output_bounded
from engineering.tooling.simulation.simulation_evidence_claims import (
    DIGEST, HEX_REVISION, RUN_ID, revision_resolves, shallow_checkout)

ROOT = Path(__file__).resolve().parents[4]
MANIFEST_REL = Path("docs/traceability/evidence/ci-artifact-manifest.json")
SCHEMA = "zarc.ci-artifact-manifest/1"
INPUT_SCHEMA = "zarc.ci-artifact-manifest-input/1"
REQUIREMENTS_CSV = Path("docs/requirements/requirements.csv")
CLAUSES_CSV = Path("docs/requirements/clauses.csv")
# `NOT RUN` is the only verdict admissible without retained artifact bytes to read it from.
VERDICTS = ("PASS", "FAIL", "BLOCKED", "ERROR", "NOT RUN")
STATUSES = ("NO_BINDING_ATTESTED", "BINDINGS_ATTESTED")
GIT_TIMEOUT_SECONDS = 30
# A git object identity in this repository is a 40-hex SHA-1, while an artifact digest is a
# 64-hex SHA-256 (`DIGEST`). Collapsing the two would let a blob id satisfy a digest field, so
# the manifest keeps the two shapes distinct.
OBJECT_ID = re.compile(r"^[0-9a-f]{40}$")
BINDING_KEYS = ("binding_id", "obligation_id", "verdict", "verdict_field", "executed_at",
                "execution_environment", "artifact", "produced_by")
ARTIFACT_KEYS = ("path", "sha256", "bytes", "git_blob")
PRODUCED_KEYS = ("workflow", "run_id", "url", "revision")
LAW = (
    "A binding names a file that is present in this tree and tracked by git.",
    "sha256, bytes and git_blob are recomputed from those bytes, never asserted.",
    "A verdict other than NOT RUN equals the value the artifact bytes carry at verdict_field.",
    "produced_by names an existing workflow, a digit-only run id, a URL ending in that run id "
    "and a revision that resolves inside the lineage of this checkout.",
    "counts and status are derived from the binding rows and cannot be edited to disagree.",
    "Zero bindings is the measured state at this revision, not a target.",
)
LIMITATIONS = (
    "The gate cannot contact GitHub. It validates the form of a run reference and the existence "
    "of the bound revision in git; it never confirms that a CI run happened, that it succeeded, "
    "or that an artifact means the obligation is verified.",
    "A binding is linkage between an obligation and retained bytes. It is not an acceptance, "
    "approval, qualification or certification claim, and it does not promote a requirement to "
    "verified: the RTM evidence vocabulary decides that, on the registers, not here.",
    "trace.csv stays the authoritative record of an executed verification verdict. This manifest "
    "can carry one only when an artifact does; it cannot manufacture one.",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def git(root, *args):
    """Run a read-only git command; return stdout, or None when it fails."""
    try:
        return output_bounded(("git", *args), cwd=str(root), timeout=GIT_TIMEOUT_SECONDS,
                              encoding="utf-8").strip()
    except Exception:
        return None


def git_ok(root, *args):
    return git(root, *args) is not None


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def controlled_obligations(root=ROOT):
    """The 428 obligation identities the requirements register controls."""
    obligations = set()
    for relative, column in ((REQUIREMENTS_CSV, "ID"), (CLAUSES_CSV, "Clause_ID")):
        target = root / relative
        require(target.is_file(), f"obligation register {relative} is not a file; a binding "
                                  f"cannot be validated against a missing controlled register")
        with target.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                value = (row.get(column) or "").strip()
                if value:
                    obligations.add(value)
    return obligations


def is_tracked(root, relative):
    """Whether git tracks this path at the current index (an in-tree retention test)."""
    return git_ok(root, "ls-files", "--error-unmatch", "--", relative)


def verify_binding(binding, root, obligations, seen, problems):
    """Test one binding against the tree; append reasons it cannot be relied on."""
    binding_id = binding.get("binding_id") or "<missing binding_id>"
    for key in BINDING_KEYS:
        if key not in binding:
            problems.append(f"{binding_id}: binding omits the required key {key!r}")
    obligation = binding.get("obligation_id", "")
    if obligation not in obligations:
        problems.append(f"{binding_id}: obligation {obligation!r} is not one of the "
                        f"{len(obligations)} controlled obligations")
    verdict = binding.get("verdict")
    if verdict not in VERDICTS:
        problems.append(f"{binding_id}: verdict {verdict!r} is outside {list(VERDICTS)}")

    artifact = binding.get("artifact") or {}
    extra = sorted(set(artifact) - set(ARTIFACT_KEYS))
    if extra:
        problems.append(f"{binding_id}: artifact record carries undeclared keys {extra}")
    path = str(artifact.get("path", ""))
    target = root / path
    digest = str(artifact.get("sha256", ""))
    if not path or path.startswith("/") or ".." in Path(path).parts:
        problems.append(f"{binding_id}: artifact path {path!r} is not a repository-relative path")
    elif not target.is_file():
        problems.append(f"{binding_id}: retained artifact {path} is not present in this tree")
    else:
        actual = sha256_file(target)
        if not DIGEST.match(digest):
            problems.append(f"{binding_id}: {path} records a malformed SHA-256")
        elif actual != digest:
            problems.append(f"{binding_id}: {path} digest mismatch "
                            f"(manifest {digest}, actual {actual})")
        recorded_bytes = artifact.get("bytes")
        if recorded_bytes != target.stat().st_size:
            problems.append(f"{binding_id}: {path} byte count is recorded as {recorded_bytes!r}, "
                            f"the file holds {target.stat().st_size} bytes")
        blob = git(root, "rev-parse", "HEAD:" + path)
        recorded_blob = artifact.get("git_blob")
        if not OBJECT_ID.match(str(recorded_blob)):
            problems.append(f"{binding_id}: {path} records git_blob {recorded_blob!r}, which is "
                            f"not a git object id (an untracked path answers no blob)")
        if recorded_blob != blob:
            problems.append(f"{binding_id}: {path} git blob is recorded as "
                            f"{recorded_blob!r}, the object store holds {blob!r}")
        if not is_tracked(root, path):
            problems.append(f"{binding_id}: retained artifact {path} is not tracked by git, so it "
                            f"is not an in-tree binding")
        if verdict != "NOT RUN":
            field = str(binding.get("verdict_field", ""))
            try:
                payload = json.loads(target.read_text(encoding="utf-8"))
            except (OSError, ValueError) as error:
                payload = None
                problems.append(f"{binding_id}: {path} is not readable JSON, so the verdict "
                                f"{verdict!r} cannot be read out of the artifact bytes: {error}")
            carried = payload.get(field) if isinstance(payload, dict) else None
            if carried is None:
                problems.append(f"{binding_id}: verdict {verdict!r} is asserted but artifact "
                                f"{path} carries no value at {field!r}")
            elif str(carried).strip().upper() != verdict:
                problems.append(f"{binding_id}: artifact {path} carries {field}="
                                f"{str(carried).strip().upper()!r}, the binding states "
                                f"{verdict!r}")
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z",
                                str(binding.get("executed_at", ""))):
                problems.append(f"{binding_id}: an executed verdict requires a UTC "
                                f"`executed_at` instant, found {binding.get('executed_at')!r}")

    produced = binding.get("produced_by") or {}
    extra = sorted(set(produced) - set(PRODUCED_KEYS))
    if extra:
        problems.append(f"{binding_id}: produced_by record carries undeclared keys {extra}")
    run_id = str(produced.get("run_id", ""))
    if not RUN_ID.match(run_id):
        problems.append(f"{binding_id}: malformed run reference {run_id!r} (expected 6-20 digits)")
    revision = str(produced.get("revision", ""))
    if not HEX_REVISION.match(revision):
        problems.append(f"{binding_id}: malformed revision {revision!r} (expected 7-40 hex)")
    elif not revision_resolves(root, revision, seen):
        caveat = ("; this checkout is shallow, so the revision may be unfetched rather than "
                  "absent" if shallow_checkout(root) else "")
        problems.append(f"{binding_id}: revision {revision} does not resolve to a commit in this "
                        f"repository{caveat}")
    elif not git_ok(root, "merge-base", "--is-ancestor", revision, "HEAD"):
        problems.append(f"{binding_id}: revision {revision} is outside the lineage of this "
                        f"checkout")
    workflow = str(produced.get("workflow", ""))
    if not workflow or not (root / workflow).is_file():
        problems.append(f"{binding_id}: workflow {workflow!r} is not a file in the tree")
    url = str(produced.get("url", ""))
    if not url:
        problems.append(f"{binding_id}: produced_by records no url for run {run_id}")
    elif not url.rstrip("/").endswith("/actions/runs/" + run_id):
        problems.append(f"{binding_id}: url does not name run {run_id}: {url!r}")
    return binding_id


def derive_counts(bindings, root=ROOT):
    """The summary block, computed -- never authored."""
    artifacts = {str((binding.get("artifact") or {}).get("path", "")) for binding in bindings}
    bound = {binding.get("obligation_id") for binding in bindings}
    total = len(controlled_obligations(root))
    return {
        "bindings": len(bindings),
        "distinct_artifacts": len(artifacts),
        "distinct_obligations": len(bound),
        "executed_verdicts": sum(1 for binding in bindings if binding.get("verdict") != "NOT RUN"),
        "controlled_obligations": total,
        "unbound_obligations": total - len(bound & controlled_obligations(root)),
    }


def verify(document, root=ROOT):
    """Full truthfulness test of a manifest document; return (problems, verified_bindings)."""
    problems = []
    require(isinstance(document, dict), "the CI-artifact manifest is not a JSON object")
    if document.get("schema") != SCHEMA:
        problems.append(f"manifest declares schema {document.get('schema')!r}, expected {SCHEMA!r}")
    bindings = document.get("bindings")
    if not isinstance(bindings, list):
        problems.append("manifest has no `bindings` list")
        bindings = []
    seen = {}
    obligations = controlled_obligations(root)
    identities = []
    for binding in bindings:
        identities.append(verify_binding(binding, root, obligations, seen, problems))
    repeats = sorted({name for name in identities if identities.count(name) > 1})
    if repeats:
        problems.append(f"duplicate binding identities {repeats}; one id attests one artifact")
    derived = derive_counts(bindings, root)
    recorded = document.get("counts") or {}
    for key, value in derived.items():
        if recorded.get(key) != value:
            problems.append(f"counts.{key} is recorded as {recorded.get(key)!r} but the binding "
                            f"rows derive {value!r}")
    status = document.get("status")
    expected_status = "BINDINGS_ATTESTED" if bindings else "NO_BINDING_ATTESTED"
    if status != expected_status:
        problems.append(f"status is recorded as {status!r}; the binding rows support "
                        f"{expected_status!r}")
    basis = document.get("basis") or {}
    commit = str(basis.get("repository_commit", ""))
    if not HEX_REVISION.match(commit) or not revision_resolves(root, commit, seen):
        problems.append(f"basis.repository_commit {commit!r} does not resolve to a commit")
    tree = str(basis.get("repository_tree", ""))
    if not OBJECT_ID.match(tree):
        problems.append(f"basis.repository_tree {tree!r} is not a git object id")
    elif revision_resolves(root, commit, seen):
        actual_tree = git(root, "rev-parse", f"{commit}^{{tree}}")
        if actual_tree != tree:
            problems.append(f"basis.repository_tree does not equal the tree of "
                            f"basis.repository_commit (recorded {tree}, git says {actual_tree})")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", str(basis.get("recorded_at", ""))):
        problems.append("basis.recorded_at is not a UTC instant of the form YYYY-MM-DDTHH:MM:SSZ")
    if not all(line in document.get("law", []) for line in LAW):
        problems.append("manifest dropped one of the invariants that make a binding checkable")
    return problems, bindings


def verified_bindings(root=ROOT):
    """Obligation -> binding, for bindings that survive every check. The RTM reads only these.

    An empty result is the truthful answer at a revision with no retained CI artifact; it is
    not an error and the caller must keep reporting `NONE` / `MISSING` in that case. A manifest
    that *claims* bindings it cannot prove is the opposite case: it refuses rather than
    degrading to the empty state, so a tampered row cannot quietly masquerade as "no evidence
    yet".
    """
    path = root / MANIFEST_REL
    if not path.is_file():
        return {}
    if not git_ok(root, "rev-parse", "--git-dir"):
        # Outside a repository nothing can be shown to be tracked, so no binding is provable.
        # The conservative answer is the empty state; `--check` refuses loudly in that case
        # rather than letting an unverifiable row reach a derived register.
        return {}
    document = json.loads(path.read_text(encoding="utf-8"))
    problems, bindings = verify(document, root)
    require(not problems, "the committed CI-artifact manifest does not hold; refusing to read "
                          "bindings from it: " + "; ".join(problems[:8])
                          + ("" if len(problems) <= 8 else f"; {len(problems) - 8} more"))
    resolved = {}
    for binding in bindings:
        obligation = binding["obligation_id"]
        require(obligation not in resolved,
                f"{obligation}: more than one verified binding for one obligation; the RTM "
                f"records a single evidence binding per row, so disambiguate the register")
        resolved[obligation] = binding
    return resolved


def render(document):
    return json.dumps(document, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def empty_document(root=ROOT, recorded_at=None):
    """The truthful state: no binding is attested, and the document says so in its own fields."""
    commit = git(root, "rev-parse", "HEAD") or ""
    tree = git(root, "rev-parse", "HEAD^{tree}") or ""
    return {
        "schema": SCHEMA,
        "authority": {
            "finding": "ZARC-REV-000003",
            "record_path": "simulation/evidence-claims.json",
            "record_field": "unresolved_blockers[1]",
            "quoted_acceptance": ("ZARC-REV-000003 acceptance: no in-tree artifact binding "
                                  "exists yet. Publishing CI artifacts into the tree, or a "
                                  "digest manifest that a runner regenerates and checks, is "
                                  "still open."),
            "closed_by_this_record": False,
            "closure_condition": ("One hosted act publishes a digest-bound CI artifact into this "
                                  "tree and `--record` derives a binding row from its bytes. "
                                  "Until then this manifest stays empty and "
                                  "`requirements-to-evidence.csv` stays NONE / MISSING."),
        },
        "purpose": ("Digest manifest a runner regenerates and checks, so an executed CI result "
                    "has an in-tree binding the master RTM can link to."),
        "basis": {"repository_commit": commit, "repository_tree": tree,
                  "recorded_at": recorded_at or utc_now()},
        "law": list(LAW),
        "bindings": [],
        "counts": derive_counts([], root),
        "status": "NO_BINDING_ATTESTED",
        "limitations": list(LIMITATIONS),
    }


def normalize(binding):
    """Drop caller-supplied identity fields the producer recomputes from bytes."""
    artifact = dict(binding.get("artifact") or {})
    artifact.pop("sha256", None)
    artifact.pop("bytes", None)
    artifact.pop("git_blob", None)
    produced = {key: (binding.get("produced_by") or {}).get(key) for key in PRODUCED_KEYS}
    return {
        "binding_id": binding.get("binding_id"),
        "obligation_id": binding.get("obligation_id"),
        "verdict": binding.get("verdict"),
        "verdict_field": binding.get("verdict_field"),
        "executed_at": binding.get("executed_at"),
        "execution_environment": binding.get("execution_environment"),
        "artifact": artifact,
        "produced_by": produced,
    }


def build(root, source_document, recorded_at=None):
    """Derive the manifest from a runner-supplied input; refuse a row the bytes do not support.

    The input may propose a digest, but never establishes one: `sha256`, `bytes` and `git_blob`
    are recomputed here, and a disagreement is a refusal rather than an overwrite.
    """
    require(source_document.get("schema") == INPUT_SCHEMA,
            f"input declares schema {source_document.get('schema')!r}, expected {INPUT_SCHEMA!r}")
    document = empty_document(root, recorded_at)
    bindings = source_document.get("bindings")
    require(isinstance(bindings, list), "input has no `bindings` list to record from")
    rows = []
    for supplied in bindings:
        row = normalize(supplied)
        require(row["binding_id"], "input binding without a binding_id")
        require(row["obligation_id"], f"{row['binding_id']}: input binding without an "
                                     f"obligation_id")
        path = str((row.get("artifact") or {}).get("path", ""))
        target = root / path
        require(target.is_file(), f"{row['binding_id']}: refusing to record a digest for "
                                 f"{path!r}, which is not a file in this tree")
        artifact = row["artifact"]
        for key, claimed in (("sha256", supplied.get("artifact", {}).get("sha256")),
                             ("bytes", supplied.get("artifact", {}).get("bytes")),
                             ("git_blob", supplied.get("artifact", {}).get("git_blob"))):
            require(claimed is None, f"{row['binding_id']}: input asserts artifact.{key} "
                                    f"= {claimed!r}; the producer computes it from bytes, "
                                    f"so supply null")
        artifact["sha256"] = sha256_file(target)
        artifact["bytes"] = target.stat().st_size
        artifact["git_blob"] = git(root, "rev-parse", "HEAD:" + path)
        rows.append(row)
    document["bindings"] = sorted(rows, key=lambda row: (row["obligation_id"] or "",
                                                         row["binding_id"] or ""))
    document["counts"] = derive_counts(document["bindings"], root)
    document["status"] = "BINDINGS_ATTESTED" if rows else "NO_BINDING_ATTESTED"
    return document


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="verify the committed manifest; writes nothing, exits 1 on any "
                             "binding the bytes do not support")
    parser.add_argument("--record", action="store_true",
                        help="rewrite the manifest; without --source this writes the truthful "
                             "empty state")
    parser.add_argument("--source", type=Path, default=None,
                        help="runner-supplied input document to derive bindings from")
    parser.add_argument("--show", action="store_true",
                        help="print the verification result; writes nothing")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    target = args.root / MANIFEST_REL

    if args.record:
        if args.source is not None:
            require(args.source.is_file(), f"--source {args.source} is not a file; refusing to "
                                          f"record a manifest from an unreadable input")
            document = build(args.root, json.loads(args.source.read_text(encoding="utf-8")))
        else:
            document = empty_document(args.root)
        problems, _rows = verify(document, args.root)
        require(not problems, "refusing to record a manifest that fails its own check: "
                             + "; ".join(problems))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render(document), encoding="utf-8", newline="")
        print(f"WROTE: {MANIFEST_REL.as_posix()} ({document['status']}; "
              f"{len(document['bindings'])} bindings)")
        return 0

    require(target.is_file(), f"no CI-artifact manifest at {MANIFEST_REL}; run "
                             f"`python -m engineering evidence ci-artifact-manifest --record`")
    document = json.loads(target.read_text(encoding="utf-8"))
    problems, bindings = verify(document, args.root)
    if args.show:
        print(json.dumps({"status": document.get("status"), "problems": problems,
                          "bindings": len(bindings),
                          "executed_verdicts": sum(1 for row in bindings
                                                   if row.get("verdict") != "NOT RUN"),
                          "obligations_bound": document.get("counts", {}).get(
                              "distinct_obligations", 0)}, indent=2))
        return 1 if problems else 0
    if args.check:
        if problems:
            print(f"FAIL: the committed CI-artifact manifest does not hold ({len(problems)} "
                  f"problems):")
            for problem in problems:
                print("  " + problem)
            return 1
        print(f"CURRENT: {MANIFEST_REL.as_posix()} -- {document['status']}, "
              f"{len(bindings)} binding rows, "
              f"{document['counts']['executed_verdicts']} executed verdicts, "
              f"{document['counts']['distinct_obligations']}/"
              f"{document['counts']['controlled_obligations']} obligations bound")
        return 0
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
