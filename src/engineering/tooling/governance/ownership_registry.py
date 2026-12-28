# SPDX-License-Identifier: Apache-2.0
"""Machine-check the cross-repository component ownership registry.

Issue finding M-09: ``docs/governance/component-ownership-registry.json`` declares
a ``schema`` key and cross-repository ownership for the ZARC / ZARC-Studio / OAIF
estate, but before this module existed nothing in code, tests, or CI loaded it.
Its only references were prose cross-links in other governance records, so the
registry could drift from reality, an ``AMBIGUOUS`` entry could silently gain a
third implementation, and its ``bound_revisions`` could rot unnoticed.

This gate enforces the invariants the registry's own prose already claims:

* the declared ``schema`` and the record shape are what is actually present;
* ``counts`` recomputed from ``components`` matches the recorded block exactly;
* every ``OWNER-DECISION-REQUIRED`` component carries a non-empty ``question``, a
  ``responsible_issues`` entry, and ``authoritative_owner.repository == "AMBIGUOUS"``;
* every non-ambiguous component names a known repository and its ZARC-side paths
  resolve in this repository at the current revision and at the bound revision;
* implementation drift: a same-capability file that a detection pattern finds but
  the registry does not account for fails the gate.

Foreign-repository paths are never assumed. They are resolved through the read-only
``gh api repos/<owner>/<repo>/contents/<path>`` endpoint only when ``--verify-remote``
is passed, and the outcome is recorded per path. A sibling repository moving is
reported, never a failure. Without the flag the result is ``NOT VERIFIED``, which is
also what keeps ``tests/test_component_ownership_registry_gate.py`` hermetic.

Bound revisions are resolved in the repository the record cites. That distinction
matters on this estate: the shared object store can make a ZARC-Studio or OAIF SHA
resolve happily inside a ZARC clone, so a bare local ``git cat-file`` proves nothing
about which repository a bound revision belongs to.

``main(argv)`` is the entry point. The module deliberately has no ``__main__`` block:
it is dispatched by its regression test now and by a workflow step later, not by the
unified CLI, so it adds no undispatched catalog entry point.

Exit codes: 0 = clean; 1 = gate violations; 2 = usage, parse, or schema error.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REGISTRY_SCHEMA = "zarc.component-ownership-registry/1"
REGISTRY_RELATIVE = "docs/governance/component-ownership-registry.json"
REPORT_RELATIVE = "build/ownership-registry-verification.json"

AMBIGUOUS = "AMBIGUOUS"
DISPOSITIONS = ("DEFINED", "OWNER-DECISION-REQUIRED")
KNOWN_REPOSITORIES = ("zarc-labs/ZARC", "zarc-labs/ZARC-Studio", "zarc-labs/OAIF")

# Top-level key set is the shape actually present in the committed record.
# ``detection_patterns`` is optional and forward-declared: the registry may carry
# the component -> glob mapping natively, and an existing reader that ignores
# unknown keys keeps working either way.
TOP_LEVEL_KEYS = (
    "schema", "provenance", "issue", "recorded", "note", "bound_revisions",
    "ownership_direction", "components", "semantic_dispositions", "counts",
    "review", "detection_patterns",
)
COMPONENT_KEYS = (
    "id", "capability", "authoritative_owner", "consumers", "approved_exceptions",
    "disposition", "question", "responsible_issues", "evidence",
)
COUNT_KEYS = ("components", "defined", "owner_decision_required")
HEX40 = re.compile(r"[0-9a-f]{40}")

# bound_revisions key -> repository whose history it cites.
# Two OAIF bands are cited deliberately: ``oaif`` is the 2026-12-18 historical anchor
# the record was authored against, and ``oaif_2_0_0_frozen_review_candidate`` is the
# frozen 2.0.0 review candidate the CMP-X20/X21 evidence is measured at. A foreign path
# is resolved at EVERY band citing that repository, so naming only the historical
# anchor made CMP-X20's ``specification/`` unresolvable: that directory is absent at
# 0ca442da and present at 932cdee7 (register row RI-03, corrected 2026-12-19). Naming
# the candidate is an identity statement on the candidate path, not an admission, an
# approval or a cutover, and it does not retire docs/oaif-review-pin.json.
BOUND_REVISION_REPOSITORIES = {
    "zarc": "zarc-labs/ZARC",
    "zarc_studio_main": "zarc-labs/ZARC-Studio",
    "zarc_studio_duplication_scan_pin": "zarc-labs/ZARC-Studio",
    "oaif": "zarc-labs/OAIF",
    "oaif_2_0_0_frozen_review_candidate": "zarc-labs/OAIF",
}

# Conservative default capability -> glob mapping. Every pattern is deliberately
# narrow: it names the owner-path stem rather than guessing from the prose
# ``capability`` string, so the gate cannot invent drift from ambiguous wording.
# A registry ``detection_patterns`` key overrides these entries per component.
DEFAULT_DETECTION_PATTERNS = {
    "CMP-X05": ["src/engineering/**/*requirements_quality*.py"],
    "CMP-X06": [
        "src/engineering/tooling/verification/*duplication*",
        ".github/scripts/*duplicat*",
    ],
    "CMP-X07": ["simulation/**/*vehicle-profile*.json", "simulation/**/p01-profile.json"],
    "CMP-X08": ["src/engineering/simulation/p01_project*.py"],
    "CMP-X13": ["src/engineering/simulation/p01_project*.py"],
    "CMP-X17": ["src/engineering/tooling/publication/check_terminology*"],
    "CMP-X18": ["src/engineering/tooling/evidence/*quality_measure*"],
    "CMP-X19": [
        "src/engineering/simulation/oaif*.py",
        "src/engineering/tooling/verification/*oaif*",
    ],
    "CMP-X24": [".github/zarc-studio-pin.json"],
}

# Open items this gate knowingly does not fail on, pending the owner decision that
# changes the registry itself. Keyed by (violation code, component id). Every entry
# is reviewed rather than silently ignored: an unlisted new violation fails, and an
# accepted violation that has since been resolved fails too, so this map can neither
# accrete by accident nor go stale. Removing an entry is part of closing the item.
ACCEPTED_DEVIATIONS = {
    ("PATH_GRAMMAR_INVALID", "CMP-X19"): {
        "reason": "The registry accounts the OAIF verification modules with a prose "
                  "paths entry ('src/engineering/tooling/verification/ (12 *oaif* "
                  "modules)') instead of a path or a detection_patterns glob. The "
                  "countable claim is TRUE at the working revision (measured at the "
                  "2026-12-18 anchor: 12 tracked files match *oaif* in that directory; "
                  "re-measured 2026-12-28: 23, because the Edition 6 work added "
                  "verification modules there without re-reading this prose count), so "
                  "this is a record grammar defect and a stale countable claim, not a "
                  "false statement about ownership.",
        "owner_action": "Replace the prose entry with the directory path and carry the "
                        "module glob under a detection_patterns key. That removes the "
                        "count from the record entirely, so it also closes the stale "
                        "number.",
        "review": "ZARC #1208 WP04 / ZARC #1269 item ZL-Z1",
    },
    ("IMPLEMENTATION_DRIFT", "CMP-X08"): {
        "reason": "src/engineering/simulation/p01_project_build.py matches the CMP-X08 "
                  "capability glob but is not among the registry's authoritative_owner "
                  "paths. Whether it is a distinct build-side module or a second P01 "
                  "project admission implementation is an ownership decision.",
        "owner_action": "Either add the path to CMP-X08 authoritative_owner.paths or "
                        "split the capability into a separate component record.",
        "review": "ZARC #1208 CON-03",
    },
    # The CMP-X19 counterpart of the CMP-X08 item above. Same violation code, a
    # different blocker: here the paths COULD be listed on the merits and are not
    # listed only because the record's schema cannot name a ZARC path that postdates
    # its historical anchor. See the reason text before extending this entry.
    ("IMPLEMENTATION_DRIFT", "CMP-X19"): {
        "reason": "src/engineering/simulation/oaif6_can_binding.py and "
                  "src/engineering/simulation/oaif6_someip_diagnostics.py match the "
                  "CMP-X19 capability glob 'src/engineering/simulation/oaif*.py' and "
                  "belong to this component's stated capability on the merits, but "
                  "neither can be added to authoritative_owner.paths: both are absent "
                  "at the record's historical ZARC anchor 2eb68bfb (measured with "
                  "git cat-file -e; they arrived later, at b648fe36 and ce17cf90), and "
                  "the same gate then fails ZARC_PATH_MISSING_AT_BOUND_REVISION for "
                  "them. The only claims that would pass are a repository-wide "
                  "directory scope, which would silently absorb every future module in "
                  "src/engineering/simulation/ and destroy this limb's detection power "
                  "for this component, or rewriting the anchor, which the gate itself "
                  "states it never does. Accepted as an open item so a THIRD unaccounted "
                  "oaif* module still fails; de-listing the files or moving the anchor "
                  "would neither be true.",
        "owner_action": "Re-anchor bound_revisions.zarc in a reviewed commit that "
                        "re-verifies all 23 existing ZARC paths at the new anchor, then "
                        "list both bindings under CMP-X19 and delete this entry. Or "
                        "widen the registry schema so a paths entry may declare the "
                        "revision it arrived at.",
        "review": "ZARC #1208 WP02 / found by the 2026-12-28 Edition 6 realization "
                  "campaign while attributing main reds",
    },
}


class RegistryError(Exception):
    """The registry cannot be read, parsed, or does not declare the expected schema."""


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RegistryError(f"cannot read JSON {path}: {exc}") from exc


def _git(root, args):
    """Run git in ``root``; return (returncode, stdout). Never raises on failure."""
    result = subprocess.run(["git", "-C", str(root), *args],
                            capture_output=True, text=True)
    return result.returncode, result.stdout.strip()


def tracked_files(root, patterns):
    """Tracked paths under ``root`` matching any glob in ``patterns``."""
    found = set()
    for pattern in patterns:
        code, out = _git(root, ["ls-files", "--", pattern])
        if code != 0:
            continue
        found.update(line for line in out.splitlines() if line)
    return found


def _resolve_git_object(root, revision):
    code, kind = _git(root, ["cat-file", "-t", f"{revision}^{{commit}}"])
    return kind == "commit" if code == 0 else False


def _gh_commit(repository, revision):
    """True if ``revision`` is a commit of ``repository`` on the remote. None if unknown."""
    try:
        result = subprocess.run(
            ["gh", "api", f"repos/{repository}/commits/{revision}", "--jq", ".sha"],
            capture_output=True, text=True)
    except OSError:
        return None
    if result.returncode != 0:
        body = (result.stderr or "").lower()
        # GitHub answers 404/422 "No commit found" for a SHA that is not in this repo.
        return False if ("no commit found" in body or "not found" in body
                         or "http 404" in body or "http 422" in body) else None
    return result.stdout.strip() == revision


def _gh_contents(repository, path, revision):
    """Read-only existence probe for a foreign path. True / False / None (unmeasured).

    A directory answers with an array of children rather than an object, so the
    projection below normalises both shapes; without it every directory-scoped
    registry entry would silently read as NOT VERIFIED.
    """
    endpoint = f"repos/{repository}/contents/{path}"
    if revision:
        endpoint += f"?ref={revision}"
    projection = 'if type == "array" then "DIR:" + (length | tostring) else .path end'
    try:
        result = subprocess.run(["gh", "api", endpoint, "--jq", projection],
                                capture_output=True, text=True)
    except OSError:
        return None
    if result.returncode != 0:
        body = (result.stderr or "").lower()
        return False if ("not found" in body or "http 404" in body) else None
    return result.stdout.strip() != ""


def _bound_revisions_for(bound, repository):
    """Every bound revision the registry cites for ``repository``."""
    return sorted({sha for key, sha in (bound or {}).items()
                   if BOUND_REVISION_REPOSITORIES.get(key) == repository
                   and isinstance(sha, str) and HEX40.fullmatch(sha)})


def accounted_paths(component):
    """Every repository path the component record names, normalised.

    Handles the three path grammars the committed registry actually uses: plain
    repository-relative paths, ``<owner>/<repo> <path>`` composites inside
    ``AMBIGUOUS`` records, and prose entries that begin with a directory path and
    then qualify it (for example ``src/engineering/tooling/verification/ (12 *oaif*
    modules)``). The prose form is still reported as a grammar defect, but its
    leading directory is honoured as a scoped accounting claim so the drift check
    does not invent offenders the record already covers.

    Returns (zarc_paths, foreign_paths, prose_paths).
    """
    zarc, foreign, prose = set(), {}, []
    owner = component.get("authoritative_owner") or {}
    repository = owner.get("repository")

    def place(entry, repo):
        if repo == "zarc-labs/ZARC":
            zarc.add(entry.rstrip("/"))
        elif repo:
            foreign.setdefault(repo, set()).add(entry.rstrip("/"))

    for raw in owner.get("paths") or []:
        if not isinstance(raw, str) or not raw.strip():
            prose.append(repr(raw))
            continue
        entry = raw.strip()
        for prefix, repo in (("zarc-labs/ZARC-Studio ", "zarc-labs/ZARC-Studio"),
                             ("zarc-labs/ZARC ", "zarc-labs/ZARC"),
                             ("zarc-labs/OAIF ", "zarc-labs/OAIF")):
            if entry.startswith(prefix):
                entry, repository = entry[len(prefix):], repo
                break
        if looks_like_path(entry):
            place(entry, repository)
            continue
        head = entry.split(" ", 1)[0].rstrip(",;")
        if head.endswith("/") and "/" in head and "(" not in head:
            place(head, repository)
        elif "/" in head and "(" not in head and "," not in head and looks_like_path(head):
            place(head, repository)
        prose.append(entry)
    return zarc, foreign, prose


def looks_like_path(entry):
    """Reject prose sentences masquerading as paths, so the gate reports a grammar
    defect instead of asserting a nonexistent file."""
    if "(" in entry or ")" in entry or "," in entry or " " in entry.strip():
        return False
    return bool(entry) and not entry.endswith(".")


def validate(registry, root, verify_remote=False, strict=False):
    """Return the machine-readable verification report for ``registry`` at ``root``."""
    root = Path(root)
    violations, findings = [], []

    def fail(code, component=None, detail="", **extra):
        violations.append({"code": code, "component": component,
                           "detail": detail, "severity": "fail", **extra})

    def note(code, component=None, detail="", **extra):
        findings.append({"code": code, "component": component,
                         "detail": detail, "severity": "info", **extra})

    if not isinstance(registry, dict):
        raise RegistryError("registry top level must be an object")
    if registry.get("schema") != REGISTRY_SCHEMA:
        raise RegistryError(f"registry schema must be {REGISTRY_SCHEMA}, "
                            f"got {registry.get('schema')!r}")

    for key in registry:
        if key not in TOP_LEVEL_KEYS:
            fail("TOP_LEVEL_KEY_UNKNOWN", detail=f"unknown top-level key {key!r}")
    for key in ("components", "counts", "bound_revisions"):
        if key not in registry:
            fail("TOP_LEVEL_KEY_MISSING", detail=f"required key {key!r} absent")

    components = registry.get("components")
    if not isinstance(components, list) or not components:
        raise RegistryError("registry components must be a non-empty list")

    # --- component record shape ------------------------------------------------
    seen = set()
    for component in components:
        cid = component.get("id") if isinstance(component, dict) else None
        if not isinstance(cid, str) or not cid.strip():
            fail("COMPONENT_ID_INVALID", detail="component has no usable id")
            continue
        if cid in seen:
            fail("COMPONENT_ID_DUPLICATE", component=cid, detail="duplicate component id")
        seen.add(cid)
        for key in ("id", "capability", "authoritative_owner", "consumers",
                    "approved_exceptions", "disposition"):
            if key not in component:
                fail("COMPONENT_KEY_MISSING", component=cid, detail=f"missing {key!r}")
        for key in component:
            if key not in COMPONENT_KEYS:
                fail("COMPONENT_KEY_UNKNOWN", component=cid, detail=f"unknown key {key!r}")
        if component.get("disposition") not in DISPOSITIONS:
            fail("DISPOSITION_UNKNOWN", component=cid,
                 detail=f"disposition {component.get('disposition')!r} not in {DISPOSITIONS}")
        owner = component.get("authoritative_owner")
        if not isinstance(owner, dict) or "repository" not in owner or "paths" not in owner:
            fail("OWNER_RECORD_INVALID", component=cid,
                 detail="authoritative_owner must be an object with repository and paths")

    # --- counts recomputed from components ------------------------------------
    defined = sum(1 for c in components
                  if isinstance(c, dict) and c.get("disposition") == "DEFINED")
    odr = sum(1 for c in components
              if isinstance(c, dict) and c.get("disposition") == "OWNER-DECISION-REQUIRED")
    expected_counts = {"components": len(components), "defined": defined,
                       "owner_decision_required": odr}
    recorded = registry.get("counts")
    if not isinstance(recorded, dict):
        fail("COUNTS_MISSING", detail="counts must be an object")
        recorded = {}
    for key in COUNT_KEYS:
        if key not in recorded:
            fail("COUNTS_KEY_MISSING", detail=f"counts.{key} absent")
        elif recorded[key] != expected_counts[key]:
            fail("COUNTS_MISMATCH",
                 detail=f"counts.{key} recorded {recorded[key]!r} but recomputed "
                        f"{expected_counts[key]!r} from components")
    for key in recorded:
        if key not in COUNT_KEYS:
            fail("COUNTS_KEY_UNKNOWN", detail=f"counts has undeclared key {key!r}")

    # --- OWNER-DECISION-REQUIRED and repository invariants --------------------
    for component in components:
        cid = component.get("id")
        if not isinstance(component, dict) or not isinstance(cid, str):
            continue
        owner = component.get("authoritative_owner") or {}
        repository = owner.get("repository")
        is_odr = component.get("disposition") == "OWNER-DECISION-REQUIRED"
        if is_odr:
            if not isinstance(component.get("question"), str) or not component["question"].strip():
                fail("OWNER_DECISION_QUESTION_MISSING", component=cid,
                     detail="OWNER-DECISION-REQUIRED needs a non-empty question")
            issues = component.get("responsible_issues")
            if not isinstance(issues, list) or not [i for i in issues if str(i).strip()]:
                fail("OWNER_DECISION_RESPONSIBLE_ISSUES_MISSING", component=cid,
                     detail="OWNER-DECISION-REQUIRED needs a responsible_issues entry")
            if repository != AMBIGUOUS:
                fail("OWNER_DECISION_REPOSITORY_NOT_AMBIGUOUS", component=cid,
                     detail=f"OWNER-DECISION-REQUIRED must declare repository "
                            f"{AMBIGUOUS!r}, got {repository!r}")
        else:
            if repository == AMBIGUOUS:
                fail("AMBIGUOUS_WITHOUT_OWNER_DECISION", component=cid,
                     detail="authoritative_owner.repository is AMBIGUOUS but the "
                            "disposition is not OWNER-DECISION-REQUIRED")
            if repository not in KNOWN_REPOSITORIES:
                fail("REPOSITORY_UNKNOWN", component=cid,
                     detail=f"repository {repository!r} is not one of {KNOWN_REPOSITORIES}")

    # --- path existence --------------------------------------------------------
    bound = registry.get("bound_revisions")
    if not isinstance(bound, dict):
        bound = {}
    zarc_revision = (registry.get("bound_revisions") or {}).get("zarc")
    zarc_revision = zarc_revision if isinstance(zarc_revision, str) and HEX40.fullmatch(
        zarc_revision) else None
    component_paths = {}
    for component in components:
        cid = component.get("id")
        if not isinstance(component, dict) or not isinstance(cid, str):
            continue
        zarc_paths, foreign_paths, prose_paths = accounted_paths(component)
        component_paths[cid] = zarc_paths
        for path in prose_paths:
            if (component.get("authoritative_owner") or {}).get("repository") != AMBIGUOUS:
                fail("PATH_GRAMMAR_INVALID", component=cid,
                     detail=f"paths entry is prose, not a repository path: {path!r}")
            else:
                note("PATH_GRAMMAR_PROSE_AMBIGUOUS", component=cid,
                     detail=f"AMBIGUOUS record carries a prose paths entry: {path!r}")
        for path in sorted(zarc_paths):
            if not (root / path).exists():
                fail("ZARC_PATH_MISSING_AT_HEAD", component=cid,
                     detail=f"{path} is not present in this repository at the working revision")
            if zarc_revision:
                code, _ = _git(root, ["cat-file", "-e", f"{zarc_revision}:{path}"])
                if code != 0:
                    fail("ZARC_PATH_MISSING_AT_BOUND_REVISION", component=cid,
                         detail=f"{path} absent at bound revision {zarc_revision[:8]}",
                         path=path)
        for repository, paths in sorted(foreign_paths.items()):
            revisions = _bound_revisions_for(bound, repository)
            for path in sorted(paths):
                status = "NOT VERIFIED"
                at_bound, at_tip = {}, "NOT VERIFIED"
                if verify_remote:
                    outcomes = {sha: _gh_contents(repository, path, sha) for sha in revisions}
                    at_bound = {sha[:8]: {True: "EXISTS", False: "ABSENT"}.get(v, "NOT VERIFIED")
                                for sha, v in outcomes.items()}
                    at_tip = {True: "EXISTS", False: "ABSENT"}.get(
                        _gh_contents(repository, path, None), "NOT VERIFIED")
                    measured = [v for v in outcomes.values() if v is not None]
                    if any(measured):
                        status = "EXISTS"
                    elif measured:
                        status = ("PRESENT_AT_TIP_ONLY" if at_tip == "EXISTS" else "ABSENT")
                    if status == "EXISTS" and at_tip == "ABSENT":
                        status = "PRESENT_AT_BOUND_MOVED_AT_TIP"
                note("FOREIGN_PATH", component=cid, repository=repository, path=path,
                     status=status, at_bound_revisions=at_bound, at_tip=at_tip,
                     detail="foreign-repository path reported, never gated: a sibling "
                            "repository moving is not a ZARC gate failure. Resolved at "
                            "the bound revision the record cites, because absence at a "
                            "foreign tip can mean the path moved.")

    # --- implementation drift --------------------------------------------------
    patterns = dict(DEFAULT_DETECTION_PATTERNS)
    native = registry.get("detection_patterns")
    if isinstance(native, dict):
        for cid, value in native.items():
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                fail("DETECTION_PATTERNS_INVALID", component=cid,
                     detail="detection_patterns values must be lists of strings")
                continue
            patterns[cid] = value
    elif native is not None:
        fail("DETECTION_PATTERNS_INVALID", detail="detection_patterns must be an object")

    for cid, globs in sorted(patterns.items()):
        if cid not in seen:
            fail("DETECTION_PATTERN_UNKNOWN_COMPONENT", component=cid,
                 detail="detection pattern names a component id the registry does not define")
            continue
        matched = tracked_files(root, globs)
        if not matched:
            fail("DETECTION_PATTERN_NO_MATCH", component=cid,
                 detail="detection globs matched no tracked file; the pattern is dead "
                        f"and would hide drift: {globs}")
            continue
        accounted = component_paths.get(cid, set())
        # A pattern match is accounted for when the registry lists it, or when it is
        # the repository-owned parent of a listed path (directory-scoped entries).
        unaccounted = sorted(
            path for path in matched
            if path not in accounted and not any(
                path.startswith(prefix + "/") for prefix in accounted))
        component = next((c for c in components
                          if isinstance(c, dict) and c.get("id") == cid), {})
        if unaccounted and component.get("disposition") == "OWNER-DECISION-REQUIRED":
            note("AMBIGUOUS_PARALLEL_IMPLEMENTATIONS", component=cid,
                 paths=unaccounted,
                 detail=f"{len(unaccounted)} implementation(s) across the estate match "
                        "this capability; the entry is AMBIGUOUS pending the owner "
                        "decision, so this is reported, not failed")
        elif unaccounted:
            fail("IMPLEMENTATION_DRIFT", component=cid, paths=unaccounted,
                 detail=f"{len(unaccounted)} tracked file(s) match this component's "
                        "capability but the registry does not account for them")

    # --- bound revision currency ----------------------------------------------
    bound = registry.get("bound_revisions")
    if not isinstance(bound, dict):
        fail("BOUND_REVISIONS_MISSING", detail="bound_revisions must be an object")
        bound = {}
    revisions = []
    for key, value in sorted(bound.items()):
        if key == "verification":
            if not isinstance(value, str) or not value.strip():
                fail("BOUND_REVISION_VERIFICATION_NOTE_MISSING",
                     detail="bound_revisions.verification must state how the SHAs were checked")
            continue
        entry = {"key": key, "sha": value,
                 "repository": BOUND_REVISION_REPOSITORIES.get(key)}
        if not isinstance(value, str) or not HEX40.fullmatch(value):
            entry["local"] = entry["remote"] = "NOT VERIFIED"
            fail("BOUND_REVISION_NOT_FULL_SHA", detail=f"bound_revisions.{key} = {value!r} "
                                                       "is not a 40-character lowercase SHA")
            revisions.append(entry)
            continue
        resolves = _resolve_git_object(root, value)
        entry["local"] = "RESOLVES" if resolves else "UNRESOLVED"
        if entry["repository"] == "zarc-labs/ZARC":
            if not resolves:
                fail("BOUND_REVISION_UNRESOLVED", detail=f"{key} = {value} is not a commit "
                                                         "reachable in this clone")
            entry["remote"] = "NOT VERIFIED" if not verify_remote else (
                "CONFIRMED" if _gh_commit("zarc-labs/ZARC", value) else "NOT THIS REPOSITORY")
            if entry["remote"] == "NOT THIS REPOSITORY":
                fail("BOUND_REVISION_REPO_MISMATCH",
                     detail=f"{key} resolves locally but is not a commit of zarc-labs/ZARC")
        else:
            # Shared object stores make foreign SHAs resolve inside a ZARC clone;
            # local resolution is not evidence for a foreign bound revision.
            if verify_remote:
                outcome = _gh_commit(entry["repository"], value)
                entry["remote"] = "CONFIRMED" if outcome is True else (
                    "NOT THIS REPOSITORY" if outcome is False else "NOT VERIFIED")
                if entry["remote"] != "CONFIRMED":
                    note("BOUND_REVISION_FOREIGN_UNCONFIRMED", key=key, sha=value,
                         repository=entry["repository"], status=entry["remote"],
                         detail="historical bound revision could not be confirmed in the "
                                "cited repository; reported for the owner, not gated")
            else:
                entry["remote"] = "NOT VERIFIED"
                note("BOUND_REVISION_FOREIGN_NOT_VERIFIED", key=key, sha=value,
                     repository=entry["repository"],
                     detail="foreign bound revision needs --verify-remote or the sibling "
                            "clone; a local hit in a shared object store is not proof")
        revisions.append(entry)

    # Historical bound revisions must resolve; current tip movement is informational.
    for key in ("zarc",):
        sha = bound.get(key)
        if isinstance(sha, str) and HEX40.fullmatch(sha):
            code, head = _git(root, ["rev-parse", "HEAD"])
            tip = head if code == 0 else "NOT VERIFIED"
            _, count_out = _git(root, ["rev-list", "--count", f"{sha}..HEAD"])
            note("CURRENT_TIP", repository="zarc-labs/ZARC", bound=sha, tip=tip,
                 commits_since_bound=count_out if count_out.isdigit() else "NOT VERIFIED",
                 detail="current tip is informational; the bound revision is the "
                        "historical anchor and is never rewritten by this gate")

    # --- accepted deviations ---------------------------------------------------
    # Split raw violations into confirmed failures and explicitly accepted open items,
    # and fail on any accepted entry that no longer reproduces (stale allowlist).
    raw_codes = {(v["code"], v.get("component")) for v in violations}
    accepted, stale = [], []
    for (code, component_id), meta in sorted(ACCEPTED_DEVIATIONS.items(),
                                            key=lambda kv: (str(kv[0][1]), kv[0][0])):
        if (code, component_id) in raw_codes:
            accepted.append({"code": code, "component": component_id,
                             "reason": meta["reason"], "owner_action": meta.get("owner_action"),
                             "review": meta.get("review")})
        else:
            stale.append({"code": code, "component": component_id,
                          "reason": "accepted deviation no longer reproduces; delete the "
                                    "ACCEPTED_DEVIATIONS entry"})
    failures = [v for v in violations
                if (v["code"], v.get("component")) not in ACCEPTED_DEVIATIONS]
    stale_failures = [{"code": "ACCEPTED_DEVIATION_STALE", "component": s["component"],
                       "detail": s["reason"], "severity": "fail",
                       "stale_code": s["code"]} for s in stale]
    if strict:
        violations = violations + stale_failures
    else:
        violations = failures + stale_failures

    report = {
        "schema": "zarc.component-ownership-registry-verification/1",
        "registry": REGISTRY_RELATIVE,
        "registry_sha256": sha256_of(registry),
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "verify_remote": bool(verify_remote),
        "strict": bool(strict),
        "counts": {"declared": recorded, "recomputed": expected_counts},
        "components": len(components),
        "bound_revisions": revisions,
        "accepted_deviations": accepted,
        "stale_accepted_deviations": stale,
        "violations": violations,
        "findings": findings,
        "result": "FAIL" if violations else "PASS",
    }
    return report


def sha256_of(registry):
    payload = json.dumps(registry, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _write_report(report, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False,
                               sort_keys=True) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="ownership_registry",
        description="Verify docs/governance/component-ownership-registry.json.")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[4],
                        help="repository root to inspect (default: this checkout)")
    parser.add_argument("--registry", type=Path, default=None,
                        help=f"registry path (default: <repo-root>/{REGISTRY_RELATIVE})")
    parser.add_argument("--report", type=Path, default=None,
                        help=f"JSON report path (default: <repo-root>/{REPORT_RELATIVE})")
    parser.add_argument("--verify-remote", action="store_true",
                        help="resolve foreign repositories/paths through read-only gh api")
    parser.add_argument("--strict", action="store_true",
                        help="fail on accepted deviations too; use in the owner-decision "
                             "change that amends the registry itself")
    parser.add_argument("--quiet", action="store_true", help="suppress the stdout summary")
    args = parser.parse_args(argv)

    root = args.repo_root.resolve()
    registry_path = args.registry or (root / REGISTRY_RELATIVE)
    report_path = args.report or (root / REPORT_RELATIVE)
    try:
        report = validate(load_json(registry_path), root, args.verify_remote, args.strict)
    except RegistryError as exc:
        print(f"ownership-registry: input error: {exc}", file=sys.stderr)
        return 2

    _write_report(report, report_path)
    if not args.quiet:
        print(f"ownership-registry: {report['result']} - {len(report['violations'])} "
              f"violation(s), {len(report['findings'])} reported finding(s); "
              f"report -> {report_path}")
        for violation in report["violations"]:
            where = f" [{violation['component']}]" if violation.get("component") else ""
            print(f"  FAIL {violation['code']}{where}: {violation['detail']}")
    return 1 if report["violations"] else 0
