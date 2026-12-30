"""Pin the consolidated automation surface by content digest. Pinned, not reviewed.

Finding Z-08 (`docs/governance/expert-review-remediation-2026-12-19.md` section 3,
owner-authorised option (b)) measured that most of the workflow files the consolidated
verification reaches carry no digest pin anywhere: `reviewed_files` in the assessment
register covers only a handful of them, and extending that field to the reached surface
would fabricate review coverage, because `reviewed_files` is a claim that a reviewer
looked at those bytes for a requirement. The only non-fabricating mechanism is a
separate content-integrity register that states plainly what a digest proves and what
it does not: **pinned, not reviewed**.

That is the same semantics the assessment pin-drift ledger already uses for source
(`engineering.tooling.pipeline.verify_assessment_pins`): an inventory of pinned current
content is never a pass, never a review, and never evidence of readiness.

What this module derives, and never carries as a list:

* the reached automation surface. The root edges are `consolidated_call_jobs` of
  `main-verification.yml` - the derived inventory the aggregate gate itself validates -
  extended transitively with the same `_calls`/`_job_blocks` parser, so a workflow
  reached only through another reached workflow is pinned too. Any call shape the
  parser refuses raises instead of being skipped: a surface that cannot be derived is
  a refusal, never a silently smaller surface.
* one SHA-256 per reached workflow file, via the repository's canonical digest helper
  (`engineering.local_exchange.serialization.sha256_bytes`), so this register cannot
  grow a divergent digest dialect.

`--write` republishes `docs/governance/automation-surface-pin-register.json` from a
clean tracked checkout only, exactly like the drift-ledger writer: the register pins
committed bytes, and an uncommitted tree has no committed identity to publish.
`--check` re-derives the surface and the digests from this checkout and refuses any
difference - a forged digest, a stale digest, a reached workflow that was never
pinned, a pinned workflow that is no longer reached, and any relabelling of the
register's own "pinned, not reviewed" semantics are all findings.

Both modes additionally compare each reached workflow's working-copy bytes with the
blob committed at HEAD. `.gitattributes` sets `* text=auto eol=lf`, so a CRLF working
copy is reported clean by `git status` while its digest differs from the bytes a
runner checks out; a register derived from those bytes is true only on the host that
wrote it. `--write` therefore refuses any such divergence and `--check` reports it as
`WORKTREE_BYTE_DIVERGENCE`.

Nothing here asserts product readiness, requirement acceptance or certification, and
no workflow on this surface was reviewed for this register.
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

from engineering.local_exchange.serialization import sha256_bytes
from engineering.tooling import run_bounded
from engineering.tooling.pipeline.verify_assessment_pins import clean_checkout

# Reused, not restated: the reached surface is computed by the same derivation the
# aggregate gate inventory is validated with, so this register cannot drift away from
# the workflow graph the verdict itself admits.
from engineering.tooling.verification.aggregate_verification import (
    CONSOLIDATED_FILE,
    _calls,
    _job_blocks,
    consolidated_call_jobs,
)

ROOT = Path(__file__).resolve().parents[4]
REGISTER_PATH = Path("docs/governance/automation-surface-pin-register.json")
WORKFLOW_DIR = Path(".github/workflows")
SCHEMA = "zarc.automation-surface-pin-register/1"
PIN_ALGORITHM = "sha256-file-bytes"
HEX64 = re.compile(r"[0-9a-f]{64}")
FIELDS = ("schema", "meaning", "not_evidence_of", "pin_algorithm", "derivation",
          "workflows", "acceptance")

# The register's own semantics are enforced constants, not prose a future edit may
# soften: a register that stops saying "pinned, not reviewed" fails the gate, so the
# content-integrity record can never be laundered into a review-coverage claim.
MEANING = (
    "Content-integrity pins for the automation surface that the consolidated main "
    "verification reaches. Each entry records the SHA-256 of one reached workflow "
    "file as its bytes stand in a clean checkout of the tree this register was "
    "published against. A digest proves content integrity only - that these are the "
    "bytes this register describes, and that they have not changed since publication. "
    "This register is 'pinned, not reviewed': no assessment record has reviewed these "
    "files, no review is claimed or implied here, and a green check on this surface "
    "is not a re-test, re-qualification, acceptance, certification or readiness "
    "statement."
)
NOT_EVIDENCE_OF = ["review", "re-test", "re-qualification", "re-verification",
                   "acceptance", "certification", "readiness"]


class SurfacePinRefusal(RuntimeError):
    """A git probe this register depends on did not answer.

    Distinct from a refusal to *write*: this is the case where the derivation itself cannot
    be trusted, so neither `--check` nor `--write` may report anything about the bytes. It
    exists so a hung `git` is never read as "no committed blob" (which would invent a
    divergence) or as "no divergence" (which would invent a clean).
    """


def derive_surface(root):
    """The reached automation surface as `(direct, reached, nested)` filename sets.

    `direct` are the workflow files `main-verification.yml` calls itself; `reached`
    adds everything those files call, transitively; `nested` is `reached - direct`.
    """
    root = Path(root)
    direct = set(consolidated_call_jobs(root).values())
    reached = set(direct)
    frontier = sorted(direct)
    while frontier:
        name = frontier.pop()
        source = (root / WORKFLOW_DIR / name).read_text(encoding="utf-8")
        for child in _calls(_job_blocks(source)).values():
            if child not in reached:
                reached.add(child)
                frontier.append(child)
    return direct, reached, reached - direct


def surface_digests(root, reached):
    """One SHA-256 per reached workflow file, keyed by repository-relative path."""
    root = Path(root)
    digests = {}
    for name in sorted(reached):
        relative = (WORKFLOW_DIR / name).as_posix()
        digests[relative] = sha256_bytes((root / relative).read_bytes())
    return digests


def committed_blob(root, relative):
    """The bytes committed at HEAD for a repository-relative path; None if unreadable.

    `None` means git answered "there is no such blob here", which is not the same answer as
    "git did not reply". The second one is a refusal: a probe that hangs would otherwise be
    read as a missing blob, and `--check` would report a divergence the tree does not have
    while `--write` would refuse a checkout that is actually fine. Both are wrong in the
    direction that costs trust, so the unbounded call is gone and a timeout raises.
    """
    try:
        proc = run_bounded(["git", "cat-file", "blob", "HEAD:" + relative],
                           cwd=str(root), capture_output=True, check=False)
    except subprocess.TimeoutExpired as expired:
        raise SurfacePinRefusal(
            f"git cat-file for {relative} did not answer within "
            f"{expired.timeout}s; the automation surface pin is unknown, not clean") from expired
    if proc.returncode != 0:
        return None
    return proc.stdout


def byte_divergences(root, relatives):
    """Working-copy bytes that are not the committed bytes, per pinned workflow path.

    Why this exists: `.gitattributes` sets `* text=auto eol=lf`, so a working copy that
    carries CRLF is reported *clean* by `git status` - the filter normalises it away -
    while `read_bytes()` still returns the CR bytes. A digest taken from such a working
    copy is true on the authoring host and false on a runner that checked out the
    committed blob, which is the opposite of what a content pin is for. Measured
    2026-12-30: run 52694552512 rejected a register whose
    `.github/workflows/verify.yml` digest had been derived from exactly those bytes,
    after the same generator's `--check` had passed locally.

    A tree with no git identity (a test fixture) has no committed bytes to compare, so it
    yields no findings rather than a false clean claim about a repository that does not
    exist.
    """
    root = Path(root)
    try:
        probe = run_bounded(["git", "rev-parse", "--is-inside-work-tree"],
                            cwd=str(root), capture_output=True, check=False)
    except subprocess.TimeoutExpired as expired:
        # Deliberately a refusal and not the `return []` below. A non-zero answer means this
        # root has no git identity, so there is nothing to compare and no finding is owed. A
        # hang means the question was never answered, and answering it with "no divergences"
        # is exactly the silent-clean shape this register exists to prevent.
        raise SurfacePinRefusal(
            "git could not confirm a work tree within "
            f"{expired.timeout}s; byte divergence is unmeasured, not absent") from expired
    if probe.returncode != 0 or probe.stdout.strip() != b"true":
        return []
    findings = []
    for relative in sorted(relatives):
        local = root / relative
        if not local.is_file():
            findings.append("WORKTREE_BYTE_DIVERGENCE " + relative
                            + ": absent from the working copy but pinned by this checkout")
            continue
        blob = committed_blob(root, relative)
        if blob is None:
            findings.append("WORKTREE_BYTE_DIVERGENCE " + relative
                            + ": no committed blob at HEAD to compare against")
            continue
        worktree_digest = sha256_bytes(local.read_bytes())
        committed_digest = sha256_bytes(blob)
        if worktree_digest != committed_digest:
            findings.append("WORKTREE_BYTE_DIVERGENCE " + relative + ": working copy "
                            + worktree_digest + ", committed blob " + committed_digest
                            + " (git status hides this when an eol filter normalises the "
                              "difference; the register must pin committed bytes)")
    return findings


def build_register(root=ROOT):
    """The register as it must look for this checkout: derived facts plus digests.

    Like the assessment drift ledger it records no commit ID and no timestamp, so the
    artifact is byte-stable per tree and the gate compares it against a recomputation
    instead of against a revision it could only stale on.
    """
    root = Path(root)
    direct, reached, nested = derive_surface(root)
    return {
        "schema": SCHEMA,
        "meaning": MEANING,
        "not_evidence_of": list(NOT_EVIDENCE_OF),
        "pin_algorithm": PIN_ALGORITHM,
        "derivation": {
            "consolidated_workflow": CONSOLIDATED_FILE,
            "direct_calls": len(direct),
            "reached_workflows": len(reached),
            "nested_workflows": sorted((WORKFLOW_DIR / name).as_posix() for name in nested),
        },
        "workflows": surface_digests(root, reached),
        "acceptance": "NOT RUN",
    }


def register_findings(register, expected):
    """Every way the published register disagrees with the recomputed derivation."""
    if not isinstance(register, dict):
        return ["register is not a JSON object"]
    findings = []
    if set(register) != set(FIELDS):
        findings.append("register fields are {" + ", ".join(sorted(register)) + "}; expected {"
                        + ", ".join(FIELDS) + "}")
    if register.get("schema") != SCHEMA:
        findings.append("unsupported register schema: " + repr(register.get("schema")))
    if register.get("meaning") != MEANING:
        findings.append("meaning no longer states the enforced 'pinned, not reviewed' semantics")
    if register.get("not_evidence_of") != expected["not_evidence_of"]:
        findings.append("not_evidence_of differs: recorded "
                        + repr(register.get("not_evidence_of")) + ", observed "
                        + repr(expected["not_evidence_of"]))
    if register.get("pin_algorithm") != PIN_ALGORITHM:
        findings.append("pin_algorithm differs: recorded "
                        + repr(register.get("pin_algorithm")) + ", observed " + repr(PIN_ALGORITHM))
    if register.get("acceptance") != "NOT RUN":
        findings.append("acceptance must stay 'NOT RUN': recorded "
                        + repr(register.get("acceptance")))
    if register.get("derivation") != expected["derivation"]:
        findings.append("derivation differs: recorded " + json.dumps(register.get("derivation"),
                        sort_keys=True) + ", observed " + json.dumps(expected["derivation"],
                        sort_keys=True))
    recorded = register.get("workflows")
    if not isinstance(recorded, dict):
        return findings + ["workflows is not a JSON object"]
    for name in sorted(set(expected["workflows"]) - set(recorded)):
        findings.append("SURFACE_PATH_UNPINNED " + name)
    for name in sorted(set(recorded) - set(expected["workflows"])):
        findings.append("REGISTER_PATH_NOT_REACHED " + name)
    for name in sorted(set(recorded) & set(expected["workflows"])):
        digest = recorded[name]
        if not isinstance(digest, str) or not HEX64.fullmatch(digest):
            findings.append("MALFORMED_DIGEST " + name + ": " + repr(digest))
        elif digest != expected["workflows"][name]:
            findings.append("IDENTITY_MISMATCH " + name + ": recorded " + digest
                            + ", observed " + expected["workflows"][name])
    return findings


def load_register(register_file):
    """Read the published register; a missing, CRLF or unparseable file is a finding."""
    path = Path(register_file)
    try:
        raw = path.read_bytes()
    except OSError as error:
        return None, ["REGISTER_UNREADABLE " + str(path) + ": " + str(error)]
    if b"\r\n" in raw:
        return None, ["REGISTER_CRLF " + str(path) + ": the register must not contain CRLF"]
    try:
        return json.loads(raw.decode("utf-8")), []
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        return None, ["REGISTER_UNPARSEABLE " + str(path) + ": " + str(error)]


def verify(root=ROOT, register_file=None):
    """Recompute the derivation and the digests; refuse any difference."""
    root = Path(root)
    register_file = Path(register_file) if register_file is not None else root / REGISTER_PATH
    expected = build_register(root)
    register, load_findings = load_register(register_file)
    findings = load_findings
    if register is not None:
        findings = findings + register_findings(register, expected)
    # The digests are only meaningful if the bytes they came from are the bytes that were
    # committed, so this is checked even when the register itself is unreadable.
    findings = findings + byte_divergences(root, sorted(expected["workflows"]))
    return {"schema": "zarc.automation-surface-verification/1",
            "direct_calls": expected["derivation"]["direct_calls"],
            "pinned_workflows": len(expected["workflows"]),
            "nested_workflows": len(expected["derivation"]["nested_workflows"]),
            "findings": findings}


def write_register(root=ROOT):
    """Republish the register from a clean tracked checkout; nothing else is rewritten."""
    root = Path(root)
    if not clean_checkout(root):
        raise ValueError("automation-surface register regeneration requires a clean "
                         "tracked checkout")
    # A clean `git status` is not enough: an eol filter can normalise a CRLF working copy
    # away, so the bytes `build_register` would digest are not the bytes a runner checks
    # out. Refuse rather than publish a register that is true only on this host.
    divergences = byte_divergences(root, sorted((WORKFLOW_DIR / name).as_posix()
                                                for name in derive_surface(root)[1]))
    if divergences:
        raise ValueError("automation-surface register regeneration refuses working-copy "
                         "bytes that are not the committed bytes: " + divergences[0])
    register = build_register(root)
    text = (json.dumps(register, indent=2, sort_keys=True, ensure_ascii=False)
            + "\n").encode("utf-8")
    path = root / REGISTER_PATH
    if path.is_file() and path.read_bytes() == text:
        return register, False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text)
    if b"\r\n" in path.read_bytes():
        raise ValueError("automation-surface register write produced CRLF")
    return register, True


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Pin the consolidated automation surface by content digest. "
                    "Pinned, not reviewed.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true",
                      help="refuse any drift between the published register and this checkout")
    mode.add_argument("--write", action="store_true",
                      help="republish the register from a clean checkout; no review is recorded")
    parser.add_argument("--register", type=Path, default=None,
                      help="check a copy of the register at this path (the negative control "
                           "used by tests/test_automation_surface_pins.py); the derivation "
                           "and every digest are always recomputed from this checkout")
    args = parser.parse_args(argv)
    if args.write and args.register is not None:
        parser.error("--register applies to --check only")
    if args.write:
        register, changed = write_register(ROOT)
        summary = {"schema": SCHEMA,
                   "pinned_workflows": len(register["workflows"]),
                   "direct_calls": register["derivation"]["direct_calls"],
                   "register_changed": changed}
        print(json.dumps(summary, sort_keys=True))
        return 0
    result = verify(ROOT, args.register)
    for message in result["findings"]:
        print("FINDING: " + message)
    print(json.dumps({key: value for key, value in result.items() if key != "findings"},
                     sort_keys=True))
    status = "PASS" if not result["findings"] else "REJECTED"
    print(f"{status}: {result['pinned_workflows']} workflow(s) on the reached automation "
          f"surface ({result['direct_calls']} direct calls of {CONSOLIDATED_FILE}) pinned by "
          "content digest; a digest proves content integrity only. This surface is pinned, "
          "not reviewed: no workflow here was reviewed for this register, and nothing was "
          "re-tested, accepted, certified or made ready by this check.")
    return int(bool(result["findings"]))


if __name__ == "__main__":
    sys.exit(main())
