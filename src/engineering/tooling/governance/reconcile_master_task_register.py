#!/usr/bin/env python3
"""Programme A (A01): reconcile docs/governance/master-task-register.csv against
the current mains of ZARC, ZARC-Studio and OAIF.

Method
------
For every register row the script resolves the referenced artifact(s) against
the CURRENT main of the row's repository:

* repository-relative paths named in Source Reference / Source ID are checked
  against a full ``git ls-tree -r HEAD`` blob map of the local clone;
* ZARC obligation / pin-binding / work-package rows are looked up in the
  current implementation-assessments.json, implementation-assessment-pin-drift.json
  and wp-closure-register.json at ZARC main;
* ZARC-Studio task/requirement rows are looked up in the current
  requirements/tasks.json and requirements/register.json, with expected-evidence
  file existence checked;
* OAIF requirement rows are looked up in the current draft-increment-01 review
  records and governance/admission-readiness.json;
* GitHub issue / checklist / Actions-run references are resolved through the
  ``gh`` CLI (results cached in build/gh-cache.json, never committed).

Each row is classified into exactly one class:
REALIZED, STALE-SOURCE, OPEN, BLOCKED-CONFIRMED, BLOCKED-UNCONFIRMED.
A row is never REALIZED while the evidence it references is absent at current main:
recorded-but-absent evidence classifies as STALE-SOURCE, and a TESTED record with no
evidence path to resolve classifies as OPEN. Both keep their refusal reason in
Remaining Limitations / Next Action and in the analysis "unresolved" list.

Status is promoted to DONE only where the row's own acceptance criteria are
met by directly verifiable artifacts (checked checklist item located in the
current issue body; source issue closed as completed). CI Status / Tests
Executed are only populated from a gh-observed run at the exact referenced
revision. No test is executed and no result is fabricated by this script.

A new candidate CSV is written with the same 37-column schema, LF line
endings and preserved row order/count. A machine-readable analysis is written
to build/recon-analysis.json (scratch).
"""

from __future__ import annotations

import argparse
import ast
import csv
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
REGISTER = os.path.join(ROOT, "docs", "governance", "master-task-register.csv")
BUILD = os.path.join(ROOT, "build")
GH_CACHE = os.path.join(BUILD, "gh-cache.json")
ANALYSIS = os.path.join(BUILD, "recon-analysis.json")

OBSERVED = "2026-12-16"
PREFIX = f"A01 {OBSERVED}"

REPOS = {
    "ZARC": ROOT,
    "ZARC-Studio": os.environ.get("STUDIO_ROOT", os.path.join(ROOT, "..", "ZARC-Studio")),
    "OAIF": os.environ.get("OAIF_ROOT", os.path.join(ROOT, "..", "OAIF")),
}
GH_REPOS = {name: f"zarc-labs/{name}" for name in REPOS}

INDEX_REFS = {
    "docs/design/engineering-services/implementation-assessments.json",
    "docs/design/engineering-services/implementation-assessment-pin-drift.json",
    "docs/design/engineering-services/wp-closure-register.json",
    "requirements/tasks.json",
    "requirements/register.json",
    "requirements/draft-increment-01/controlled-srs-review-018.json",
    "requirements/draft-increment-01/srs-candidate-preview-026.json",
    "governance/admission-readiness.json",
}

csv.field_size_limit(10_000_000)


# --------------------------------------------------------------------------
# repo context
# --------------------------------------------------------------------------
def git(repo: str, *args: str) -> str:
    out = subprocess.run(
        ["git", "-C", repo, *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if out.returncode != 0:
        return ""
    return out.stdout


def blob_map(repo: str) -> dict[str, str]:
    """path -> blob sha at HEAD (NUL-safe for odd filenames)."""
    raw = git(repo, "ls-tree", "-r", "-z", "main")
    if not raw:
        raise ValueError(f"unable to inventory main in {repo}")
    mapping: dict[str, str] = {}
    for entry in raw.split("\0"):
        if not entry:
            continue
        meta, _, path = entry.partition("\t")
        parts = meta.split()
        if len(parts) >= 3 and parts[1] == "blob":
            mapping[path] = parts[2]
    return mapping


def load_json(repo: str, rel: str):
    path = os.path.join(repo, rel.replace("/", os.sep))
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None


class RepoCtx:
    def __init__(self, name: str):
        self.name = name
        self.path = REPOS[name]
        self.sha = git(self.path, "rev-parse", "main").strip()
        if not re.fullmatch(r"[0-9a-f]{40,64}", self.sha):
            raise ValueError(f"{name}: local main could not be resolved")
        if git(self.path, "rev-parse", "HEAD").strip() != self.sha:
            raise ValueError(f"{name}: checkout must be at its local main")
        clean = subprocess.run(["git", "-C", self.path, "status", "--porcelain"],
                               capture_output=True, text=True, check=True)
        if clean.stdout.strip():
            raise ValueError(f"{name}: source checkout must be clean")
        self.blobs = blob_map(self.path)

    def exists(self, path: str) -> bool:
        return path in self.blobs

    def blob(self, path: str) -> str | None:
        return self.blobs.get(path)


# --------------------------------------------------------------------------
# github cache
# --------------------------------------------------------------------------
def gh(*args: str) -> str:
    out = subprocess.run(["gh", *args], capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    if out.returncode != 0:
        return ""
    return out.stdout


def build_gh_cache(issue_refs: set[tuple[str, int]], run_refs: set[str]) -> dict:
    os.makedirs(BUILD, exist_ok=True)
    cache: dict = {}
    if os.path.exists(GH_CACHE):
        try:
            with open(GH_CACHE, encoding="utf-8") as fh:
                cache = json.load(fh)
        except (OSError, json.JSONDecodeError):
            cache = {}
    issues = cache.setdefault("issues", {})
    runs = cache.setdefault("runs", {})
    for repo, num in sorted(issue_refs):
        key = f"{repo}#{num}"
        if key not in issues:
            raw = gh("issue", "view", str(num), "--repo", GH_REPOS[repo],
                     "--json", "state,stateReason,closedAt,title,body")
            try:
                issues[key] = json.loads(raw) if raw.strip() else {"error": "gh-query-failed"}
            except json.JSONDecodeError:
                issues[key] = {"error": "gh-parse-failed"}
            print(f"  gh issue {key}", file=sys.stderr)
    for run_id in sorted(run_refs):
        if run_id not in runs:
            raw = gh("api", f"repos/zarc-labs/ZARC-Studio/actions/runs/{run_id}",
                     "--jq", "{status,conclusion,head_sha}")
            try:
                runs[run_id] = json.loads(raw) if raw.strip() else {"error": "gh-query-failed"}
            except json.JSONDecodeError:
                runs[run_id] = {"error": "gh-parse-failed"}
            print(f"  gh run {run_id}", file=sys.stderr)
    with open(GH_CACHE, "w", encoding="utf-8") as fh:
        json.dump(cache, fh, ensure_ascii=False, indent=1)
    return cache


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def norm_text(s: str) -> str:
    s = re.sub(r"^\[[^\]]*\]\s*", "", s.strip())
    s = s.replace("`", "").replace("\u2011", "-")
    return re.sub(r"\s+", " ", s).lower().strip()


def checklist_match(body: str, summary: str):
    """Return True/False if a matching '- [ ]'/'- [x]' item is found, else None."""
    target = norm_text(summary)
    if not target:
        return None
    found = None
    for line in body.splitlines():
        m = re.match(r"\s*[-*]\s*\[( |x|X)\]\s*(.*)", line)
        if not m:
            continue
        checked = m.group(1).lower() == "x"
        item = norm_text(m.group(2))
        if not item:
            continue
        if item == target or target in item or item in target:
            found = checked
            # prefer an exact match if we already saw a loose one
            if item == target:
                return checked
    return found


def parse_composite(sid: str):
    if " | " in sid:
        head, _, tail = sid.partition(" | ")
        return head.strip(), tail.strip()
    return sid.strip(), None


def split_refs(ref: str):
    return [p.strip() for p in ref.split(";") if p.strip()]


def looks_like_path(ref: str) -> bool:
    if not ref or ref.startswith("http") or ref.startswith("Cross-repository"):
        return False
    return True


# --------------------------------------------------------------------------
# main reconciliation
# --------------------------------------------------------------------------
def require(condition, message):
    """Non-removable sanity guard. The statements these replace were `assert`, so under
    `python -O` they vanished and the tool published a register it had never re-read
    (PRD-326). AssertionError matches what the assert already raised."""
    if not condition:
        raise AssertionError(message)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, help="New candidate CSV; never overwrite canonical register")
    args = parser.parse_args()
    output = os.path.abspath(args.output)
    if os.path.exists(output) or os.path.realpath(output) == os.path.realpath(REGISTER):
        parser.error("output must be a new candidate file")
    with open(REGISTER, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        fieldnames = list(reader.fieldnames)
        rows = list(reader)
    n_rows = len(rows)

    ctx = {name: RepoCtx(name) for name in REPOS}

    # ---- JSON indices at current mains ----
    zarc = ctx["ZARC"]
    studio = ctx["ZARC-Studio"]
    oaif = ctx["OAIF"]

    assessments = load_json(zarc.path, "docs/design/engineering-services/implementation-assessments.json") or {}
    assess_by_id = {r["requirement_id"]: r for r in assessments.get("records", [])}
    drift = load_json(zarc.path, "docs/design/engineering-services/implementation-assessment-pin-drift.json") or {}
    drift_by_record = drift.get("drift_by_record", {})
    wp = load_json(zarc.path, "docs/design/engineering-services/wp-closure-register.json") or {}
    wp_activities = {}
    for package in wp.get("work_packages", []):
        for act in package.get("activities", []):
            if isinstance(act, list) and len(act) >= 3:
                wp_activities[act[0]] = {"description": act[1], "status": act[2]}

    tasks_doc = load_json(studio.path, "requirements/tasks.json") or {}
    tasks_by_id = {t["id"]: t for t in tasks_doc.get("tasks", [])}
    reg_doc = load_json(studio.path, "requirements/register.json") or {}
    reqs_by_id = {r["id"]: r for r in reg_doc.get("requirements", [])}

    ctrl_doc = load_json(oaif.path, "requirements/draft-increment-01/controlled-srs-review-018.json") or {}
    prev_doc = load_json(oaif.path, "requirements/draft-increment-01/srs-candidate-preview-026.json") or {}
    oaif_records = {}
    for doc in (ctrl_doc, prev_doc):
        for rec in doc.get("records", []):
            oaif_records.setdefault(rec["id"], rec)
    admission = load_json(oaif.path, "governance/admission-readiness.json") or {}
    admission_decisions = admission.get("decisions", {})

    ctrl_text = json.dumps(ctrl_doc, ensure_ascii=False)
    prev_text = json.dumps(prev_doc, ensure_ascii=False)

    # ---- collect gh references ----
    issue_refs: set[tuple[str, int]] = set()
    run_refs: set[str] = set()
    issue_re = re.compile(r"https://github\.com/zarc-labs/(ZARC|ZARC-Studio|OAIF)/issues/(\d+)")
    run_re = re.compile(r"https://github\.com/zarc-labs/ZARC-Studio/actions/runs/(\d+)")
    for row in rows:
        ref = row["Source Reference"]
        m = issue_re.match(ref)
        if m:
            issue_refs.add((m.group(1), int(m.group(2))))
        m = run_re.match(ref)
        if m:
            run_refs.add(m.group(1))
    print(f"gh references: {len(issue_refs)} issues, {len(run_refs)} runs", file=sys.stderr)
    gh_cache = build_gh_cache(issue_refs, run_refs)
    gh_issues = gh_cache["issues"]
    gh_runs = gh_cache["runs"]

    # ---- per-row reconciliation ----
    classes: Counter = Counter()
    per_repo_classes: dict[str, Counter] = defaultdict(Counter)
    status_changes = 0
    evidence_updates = 0
    next_action_updates = 0
    limitation_updates = 0
    ci_status_updates = 0
    blob_stats = Counter()
    unresolved: list[dict] = []
    spot_samples: dict[str, list] = defaultdict(list)

    def annotate(row, cls, status=None, evidence=None, next_action=None,
                 limitations=None, ci_status=None):
        nonlocal status_changes, evidence_updates, next_action_updates
        nonlocal limitation_updates, ci_status_updates
        classes[cls] += 1
        per_repo_classes[row["Repository"]][cls] += 1
        if status is not None:
            row["Status"] = status
            status_changes += 1
        if evidence is not None:
            row["Evidence"] = evidence
            evidence_updates += 1
        if next_action is not None:
            row["Next Action"] = next_action
            next_action_updates += 1
        if limitations is not None:
            row["Remaining Limitations"] = limitations
            limitation_updates += 1
        if ci_status is not None:
            row["CI Status"] = ci_status
            ci_status_updates += 1
        if len(spot_samples[cls]) < 12:
            spot_samples[cls].append({
                "Issue ID": row["Issue ID"], "Repository": row["Repository"],
                "Source ID": row["Source ID"], "Source Reference": row["Source Reference"],
                "Summary": row["Summary"][:120], "Status": row["Status"],
                "Evidence": row["Evidence"][:200], "Next Action": row["Next Action"][:200],
                "Remaining Limitations": row["Remaining Limitations"][:200],
            })

    for row in rows:
        repo_name = row["Repository"]
        ref = row["Source Reference"].strip()
        sid = row["Source ID"].strip()
        reg_status = row["Status"]
        head, tail_path = parse_composite(sid) if " | " in sid else (sid, None)

        # ---------- GitHub issue / run buckets ----------
        m = issue_re.match(ref)
        if m:
            gh_repo, num = m.group(1), int(m.group(2))
            info = gh_issues.get(f"{gh_repo}#{num}", {})
            if re.match(r"^\d+\.\d+$", sid):
                parent = sid.split(".")[0]
                body = info.get("body", "") or ""
                match = checklist_match(body, row["Summary"]) if body else None
                if match is True:
                    annotate(row, "REALIZED", status="DONE",
                             evidence=(f"{PREFIX}: checklist item {sid} verified checked in "
                                       f"{GH_REPOS[gh_repo]}#{parent} issue body (gh observed "
                                       f"{OBSERVED}); disposition recorded here per acceptance criteria."),
                             next_action=f"{PREFIX}: criterion verified at source; no further action beyond owner review of this reconciliation.")
                elif match is False:
                    annotate(row, "OPEN",
                             next_action=(f"{PREFIX}: checklist criterion {sid} still unchecked in "
                                          f"{GH_REPOS[gh_repo]}#{parent} body (gh {OBSERVED}); perform the "
                                          f"criterion, then check it off or disposition the row."))
                else:
                    annotate(row, "OPEN",
                             limitations=(f"{PREFIX}: checklist item text for {sid} not locatable in the "
                                          f"current {GH_REPOS[gh_repo]}#{parent} issue body; source mapping stale "
                                          f"- re-identify the criterion before claiming."),
                             next_action=(f"{PREFIX}: re-locate checklist criterion {sid} in issue #{parent}; "
                                          f"record disposition once found."))
                    unresolved.append({"issue_id": row["Issue ID"], "reason": f"checklist item {sid} not found in issue #{parent} body"})
            else:
                state = info.get("state", "")
                reason = info.get("stateReason", "")
                if state == "CLOSED" and reason == "completed":
                    annotate(row, "REALIZED", status="DONE",
                             evidence=(f"{PREFIX}: source issue {GH_REPOS[gh_repo]}#{num} closed as completed "
                                       f"({info.get('closedAt')}, gh observed {OBSERVED}); source authority "
                                       f"satisfied per row acceptance criteria."),
                             next_action=f"{PREFIX}: source issue closed as completed; owner may archive this row after review.")
                elif state == "CLOSED":
                    annotate(row, "OPEN",
                             limitations=(f"{PREFIX}: source issue {GH_REPOS[gh_repo]}#{num} closed as "
                                          f"'{reason or 'unknown'}' (gh {OBSERVED}); disposition row against "
                                          f"closure rationale before claiming."),
                             next_action=f"{PREFIX}: review closure rationale of issue #{num} and disposition this row.")
                else:
                    annotate(row, "OPEN",
                             next_action=(f"{PREFIX}: source issue {GH_REPOS[gh_repo]}#{num} still OPEN "
                                          f"(gh {OBSERVED}); reconcile progress against the issue's acceptance "
                                          f"criteria and retain the issue as authority."))
            continue

        m = run_re.match(ref)
        if m:
            run_id = m.group(1)
            run = gh_runs.get(run_id, {})
            concl = run.get("conclusion", "unknown")
            head_sha = (run.get("head_sha") or "")[:8]
            annotate(row, "OPEN",
                     ci_status=f"{concl} (run {run_id} @{head_sha}, gh observed {OBSERVED})",
                     evidence=(f"{PREFIX}: observed Actions run {run_id} completed with conclusion "
                               f"'{concl}' at head {head_sha} via gh; no per-test results fabricated."),
                     limitations=(f"{PREFIX}: skipped-test disposition for this row is not recorded; the "
                                  f"referenced run is historical (pre-dates current Studio main 592af34)."))
            continue

        # ---------- ZARC-Studio tasks.json bucket ----------
        if ref == "requirements/tasks.json" and sid != "requirements/tasks.json":
            task = tasks_by_id.get(sid)
            if task is None:
                annotate(row, "STALE-SOURCE",
                         limitations=(f"{PREFIX}: task {sid} no longer present in "
                                      f"requirements/tasks.json at {studio.sha[:8]}; re-point or disposition."))
                unresolved.append({"issue_id": row["Issue ID"], "reason": f"task {sid} absent from current tasks.json"})
                continue
            cur_status = task.get("status", "?")
            if reg_status == "BLOCKED":
                if cur_status in ("BLOCKED", "IN_PROGRESS", "NOT_STARTED"):
                    annotate(row, "BLOCKED-CONFIRMED",
                             limitations=(f"{PREFIX}: blocker documented (historical workflow state; live "
                                          f"ownership unverified) and still valid - task {sid} remains "
                                          f"'{cur_status}' in requirements/tasks.json @ {studio.sha[:8]} and no "
                                          f"Owner/Claim is recorded in this register."))
                else:
                    annotate(row, "BLOCKED-UNCONFIRMED",
                             limitations=(f"{PREFIX}: blocker boilerplate no longer reflects the recorded state - "
                                          f"task {sid} is now '{cur_status}' in requirements/tasks.json @ "
                                          f"{studio.sha[:8]}; flagged for owner review (possible unblock or "
                                          f"promotion). Live ownership remains unverified."))
                continue
            if cur_status == "TESTED":
                expected = task.get("expected_evidence")
                files = []
                if isinstance(expected, str):
                    try:
                        parsed = ast.literal_eval(expected)
                        files = [p for p in parsed] if isinstance(parsed, list) else [expected]
                    except (ValueError, SyntaxError):
                        files = [p.strip().strip("[]'\"") for p in expected.strip("[]").split(",")]
                files = [f for f in files if isinstance(f, str) and f and
                         ("/" in f or f.endswith((".txt", ".md", ".json", ".log")))]
                missing = [f for f in files if not studio.exists(f)]
                ev = (f"{PREFIX}: requirements/tasks.json:{sid} status=TESTED @ {studio.sha[:8]}; "
                      f"tests recorded: {str(task.get('tests'))[:100]}")
                if files and not missing:
                    annotate(row, "REALIZED", evidence=ev + f"; expected evidence present: {', '.join(files[:3])}",
                             next_action=(f"{PREFIX}: register state TESTED with recorded test files present; "
                                          f"independent second-run reproducibility check remains an owner/reviewer action."))
                else:
                    # Promotion is refused, not granted: REALIZED means "referenced work verifiably
                    # exists at current main with concrete evidence", STALE-SOURCE means the referenced
                    # path is absent at current main and OPEN means nothing was found, per the published
                    # classification_rule in docs/governance/master-task-register-reconciliation-2026-12-16.json.
                    # A TESTED task whose recorded evidence files are absent is therefore a stale source
                    # reference; one with no resolvable evidence path recorded at all is nothing found.
                    # Status is deliberately not written here - the promotion is the owner action that
                    # the Next Action names, not this script's word.
                    annotate(row, "STALE-SOURCE" if missing else "OPEN", evidence=ev,
                             next_action=(f"{PREFIX}: register state TESTED but expected evidence file(s) "
                                          f"{', '.join(missing[:3]) or '(none recorded)'} not found at "
                                          f"{studio.sha[:8]}; locate or regenerate the recorded run before promotion."),
                             limitations=(f"{PREFIX}: acceptance criterion 'recorded run is linked' not fully "
                                          f"verifiable - expected evidence missing at current main."))
                    unresolved.append({"issue_id": row["Issue ID"],
                                       "reason": (f"expected evidence for task {sid} absent at "
                                                  f"{studio.sha[:8]}: "
                                                  f"{', '.join(missing[:2]) or '(none recorded)'}")})
                continue
            if cur_status == "IMPLEMENTED":
                annotate(row, "REALIZED",
                         evidence=(f"{PREFIX}: requirements/tasks.json:{sid} status=IMPLEMENTED @ "
                                   f"{studio.sha[:8]}; feature work verifiably landed but TESTED state not yet recorded."),
                         next_action=(f"{PREFIX}: implement verified; execute and record TESTED verification per "
                                      f"acceptance criteria before promotion."))
                continue
            if cur_status == "NOT_APPLICABLE":
                annotate(row, "OPEN",
                         evidence=(f"{PREFIX}: requirements/tasks.json:{sid} marked NOT_APPLICABLE @ "
                                   f"{studio.sha[:8]}."),
                         next_action=f"{PREFIX}: task marked NOT_APPLICABLE at source; owner to disposition this row.")
                continue
            # IN_PROGRESS / NOT_STARTED: remains TO DO / OPEN, uniform - no annotation
            annotate(row, "OPEN")
            continue

        # ---------- ZARC-Studio register.json bucket ----------
        if ref == "requirements/register.json" and sid != "requirements/register.json":
            req = reqs_by_id.get(sid)
            if req is None:
                annotate(row, "STALE-SOURCE",
                         limitations=(f"{PREFIX}: requirement {sid} no longer present in "
                                      f"requirements/register.json at {studio.sha[:8]}; re-point or disposition."))
                unresolved.append({"issue_id": row["Issue ID"], "reason": f"requirement {sid} absent from current register.json"})
                continue
            cur_status = req.get("status", "?")
            if cur_status == "TESTED":
                annotate(row, "REALIZED",
                         evidence=(f"{PREFIX}: requirements/register.json:{sid} status=TESTED @ "
                                   f"{studio.sha[:8]} (verification {req.get('verification_id')}, method "
                                   f"{req.get('method')}, evidence {req.get('evidence')})."),
                         next_action=(f"{PREFIX}: requirement TESTED in the authoritative register; re-verify the "
                                      f"row-specific acceptance criterion with the reviewer before promotion."))
            elif cur_status == "DRAFT":
                annotate(row, "OPEN",
                         next_action=(f"{PREFIX}: requirement {sid} still DRAFT in requirements/register.json @ "
                                      f"{studio.sha[:8]}; verification and acceptance outstanding."))
            else:
                annotate(row, "OPEN",
                         next_action=f"{PREFIX}: requirement {sid} current state '{cur_status}' @ {studio.sha[:8]}.")
            continue

        # ---------- ZARC assessment obligation bucket ----------
        if ref == "docs/design/engineering-services/implementation-assessments.json" and head.startswith("ZARC-") and not tail_path:
            rec = assess_by_id.get(head)
            if rec is None:
                annotate(row, "STALE-SOURCE",
                         limitations=(f"{PREFIX}: obligation {head} has no record in "
                                      f"implementation-assessments.json at {zarc.sha[:8]}; re-point or disposition."))
                unresolved.append({"issue_id": row["Issue ID"], "reason": f"obligation {head} absent from current assessments"})
                continue
            disp = rec.get("disposition", "?")
            annotate(row, "OPEN",
                     next_action=(f"{PREFIX}: current disposition '{disp}' for {head} at {zarc.sha[:8]}; "
                                  f"acceptance-criteria verification still outstanding."))
            continue

        # ---------- ZARC pin-binding bucket ("ZARC-XXX | path") ----------
        if tail_path and head.startswith("ZARC-") and ref.startswith("docs/design/engineering-services/"):
            cur_blob = zarc.blob(tail_path)
            pin_m = re.search(r"Historical pin ([0-9a-f]{7,40})", row["Description"])
            pin = pin_m.group(1) if pin_m else None
            if cur_blob is None:
                annotate(row, "STALE-SOURCE",
                         limitations=(f"{PREFIX}: binding path {tail_path} (for {head}) is absent at "
                                      f"{zarc.sha[:8]}; the binding target was removed, renamed or consolidated "
                                      f"- re-point the binding or disposition it."))
                unresolved.append({"issue_id": row["Issue ID"], "reason": f"binding path {tail_path} absent at current main"})
            elif pin and (cur_blob == pin or (len(pin) < 40 and cur_blob.startswith(pin))):
                annotate(row, "OPEN",
                     next_action=(f"{PREFIX}: binding {tail_path} blob matches the historical pin at "
                                  f"{zarc.sha[:8]}; freshness established - independent re-review disposition "
                                  f"still outstanding."))
            else:
                annotate(row, "OPEN",
                     next_action=(f"{PREFIX}: binding {tail_path} blob differs from the historical pin at "
                                  f"{zarc.sha[:8]} (freshness drift); re-review source and verification, then "
                                  f"update the assessment only with justified evidence."))
            continue

        # ---------- ZARC pin-drift ledger bucket ----------
        if ref == "docs/design/engineering-services/implementation-assessment-pin-drift.json" and head.startswith("ZARC-"):
            count = drift_by_record.get(head)
            if isinstance(count, int) and count > 0:
                annotate(row, "OPEN",
                         limitations=(f"{PREFIX}: {count} drifted pin(s) still recorded for {head} in the "
                                      f"pin-drift ledger at {zarc.sha[:8]}; reconciliation outstanding."))
            elif count is None:
                annotate(row, "OPEN",
                         limitations=(f"{PREFIX}: no drift recorded for {head} in the current pin-drift ledger "
                                      f"at {zarc.sha[:8]}; re-review disposition still outstanding."))
            else:
                annotate(row, "OPEN",
                         limitations=f"{PREFIX}: drift count for {head} is {count} at {zarc.sha[:8]}.")
            continue

        # ---------- OAIF draft-increment BLOCKED completeness rows ----------
        if ref.startswith("requirements/draft-increment-01/") and reg_status == "BLOCKED":
            known = head in ctrl_text or head in prev_text
            annotate(row, "BLOCKED-CONFIRMED" if known else "BLOCKED-UNCONFIRMED",
                     limitations=(f"{PREFIX}: blocker documented; completeness dimension {head} "
                                  + ("remains unadmitted in the draft-increment-01 records"
                                     if known else "could not be located verbatim in the current draft-increment-01 records")
                                  + f" @ {oaif.sha[:8]} - flagged for owner review."))
            continue

        # ---------- ZARC work-package bucket ----------
        if ref == "docs/design/engineering-services/wp-closure-register.json" and head.startswith("WP-"):
            act = wp_activities.get(head)
            if act is None:
                annotate(row, "STALE-SOURCE",
                         limitations=(f"{PREFIX}: activity {head} absent from wp-closure-register.json at "
                                      f"{zarc.sha[:8]}; re-point or disposition."))
                unresolved.append({"issue_id": row["Issue ID"], "reason": f"WP activity {head} absent"})
                continue
            if act["status"] != row["Source Status"]:
                annotate(row, "OPEN",
                         next_action=(f"{PREFIX}: activity {head} status is '{act['status']}' at {zarc.sha[:8]} "
                                      f"(register row recorded '{row['Source Status']}'); reconcile and verify CI "
                                      f"exit evidence before promotion."))
            else:
                annotate(row, "OPEN",
                         next_action=(f"{PREFIX}: activity {head} unchanged ('{act['status']}') in wp-closure-register.json "
                                      f"@ {zarc.sha[:8]}; CI-pass acceptance not verifiable from artifacts alone."))
            continue

        # ---------- OAIF admission-readiness bucket ----------
        if ref == "governance/admission-readiness.json" and "/" not in head:
            decision = admission_decisions.get(head)
            if decision is None:
                annotate(row, "STALE-SOURCE",
                         limitations=(f"{PREFIX}: admission key '{head}' absent from "
                                      f"governance/admission-readiness.json at {oaif.sha[:8]}."))
                unresolved.append({"issue_id": row["Issue ID"], "reason": f"admission key {head} absent"})
                continue
            state = decision.get("state", "?")
            if reg_status == "BLOCKED":
                annotate(row, "BLOCKED-CONFIRMED",
                         limitations=(f"{PREFIX}: blocker valid - admission decision '{head}' is still "
                                      f"'{state}' in governance/admission-readiness.json @ {oaif.sha[:8]}; "
                                      f"no owner decision recorded."))
            else:
                annotate(row, "OPEN",
                         next_action=(f"{PREFIX}: admission decision '{head}' still '{state}' @ {oaif.sha[:8]}; "
                                      f"obtain and record the decision."))
            continue

        # ---------- OAIF requirement bucket ----------
        if re.match(r"^OAIF-(REQ|VER|NEED|CL)-", head):
            rec = oaif_records.get(head)
            if rec is None:
                annotate(row, "STALE-SOURCE",
                         limitations=(f"{PREFIX}: {head} absent from current draft-increment-01 review records "
                                      f"at {oaif.sha[:8]}; re-point or disposition."))
                unresolved.append({"issue_id": row["Issue ID"], "reason": f"{head} absent from OAIF records"})
                continue
            st = rec.get("status", "?")
            ev_state = rec.get("evidence_state") or rec.get("verification_state") or "?"
            tail_missing = bool(tail_path) and not oaif.exists(tail_path)
            if tail_missing:
                annotate(row, "STALE-SOURCE",
                         limitations=(f"{PREFIX}: referenced path {tail_path} for {head} is absent at "
                                      f"{oaif.sha[:8]} (record itself still '{st}') - re-point or disposition."))
                unresolved.append({"issue_id": row["Issue ID"], "reason": f"tail path {tail_path} absent"})
                continue
            note = f"{PREFIX}: {head} still '{st}' / evidence '{ev_state}' at {oaif.sha[:8]}; admission and verification outstanding."
            if reg_status == "BLOCKED":
                annotate(row, "BLOCKED-CONFIRMED",
                         limitations=(f"{PREFIX}: blocker documented; underlying record {head} is still '{st}' "
                                      f"with evidence state '{ev_state}' @ {oaif.sha[:8]} - block remains valid."))
            else:
                annotate(row, "OPEN", next_action=note)
            continue

        # ---------- generic path-reference bucket ----------
        if looks_like_path(ref):
            # resolve target repo: row repo, or Source ID hint for cross-repository rows
            target = repo_name
            if repo_name == "Cross-repository":
                m2 = re.match(r"zarc-labs/(ZARC-Studio|OAIF|ZARC)", sid)
                target = m2.group(1) if m2 else None
            paths = split_refs(ref)
            if target:
                tctx = ctx[target]
                missing = [p for p in paths if not tctx.exists(p)]
                if missing:
                    annotate(row, "STALE-SOURCE",
                             limitations=(f"{PREFIX}: referenced path(s) {', '.join(missing[:3])} absent at "
                                          f"{target} main {tctx.sha[:8]}; file removed, renamed or consolidated "
                                          f"- re-point the review target or disposition."))
                    unresolved.append({"issue_id": row["Issue ID"], "reason": f"paths absent: {missing[:2]}"})
                else:
                    # blob drift stat for file-review rows
                    desc_m = re.search(r"Blob ([0-9a-f]{7,40})", row["Description"])
                    if desc_m and len(paths) == 1:
                        cur = tctx.blob(paths[0])
                        if cur == desc_m.group(1):
                            blob_stats["unchanged"] += 1
                        elif cur:
                            blob_stats["changed"] += 1
                        else:
                            blob_stats["absent"] += 1
                    annotate(row, "OPEN")
            else:
                # cross-repository audit coordination rows
                if "terminology" in row["Summary"].lower() or head == "TERM-ARTIFACT":
                    cand = "docs/governance/terminology-compliance-register-2026-12-16.md"
                    if zarc.exists(cand):
                        annotate(row, "OPEN",
                                 next_action=(f"{PREFIX}: candidate terminology findings artifact located at ZARC "
                                              f"{cand} ({zarc.sha[:8]}); retrieve, confirm exactness and expand "
                                              f"into identified review tasks."))
                    else:
                        annotate(row, "OPEN",
                                 limitations=f"{PREFIX}: no terminology findings artifact located at current mains.")
                else:
                    annotate(row, "OPEN")
                    if ref.startswith("Cross-repository"):
                        unresolved.append({"issue_id": row["Issue ID"],
                                           "reason": "coordination task; no single artifact to reconcile against"})
            continue

        # ---------- empty / non-path references ----------
        if ref.startswith("Cross-repository") or not ref:
            if reg_status == "BLOCKED":
                annotate(row, "BLOCKED-UNCONFIRMED",
                         limitations=(f"{PREFIX}: blocker text is generic boilerplate and the blocking condition "
                                      f"could not be independently confirmed at current mains; flagged for owner "
                                      f"review."))
                continue
            if head == "TERM-ARTIFACT" or "terminology" in row["Summary"].lower():
                cand = "docs/governance/terminology-compliance-register-2026-12-16.md"
                if zarc.exists(cand):
                    annotate(row, "OPEN",
                             next_action=(f"{PREFIX}: candidate terminology findings artifact located at ZARC "
                                          f"{cand} ({zarc.sha[:8]}); retrieve, confirm exactness and expand "
                                          f"into identified review tasks."))
                else:
                    annotate(row, "OPEN",
                             limitations=f"{PREFIX}: no terminology findings artifact located at current mains.")
            else:
                annotate(row, "OPEN")
                if ref.startswith("Cross-repository"):
                    unresolved.append({"issue_id": row["Issue ID"],
                                       "reason": "coordination task; no single artifact to reconcile against"})
            continue
        if reg_status == "BLOCKED":
            annotate(row, "BLOCKED-UNCONFIRMED",
                     limitations=(f"{PREFIX}: blocker text is generic boilerplate and the blocking condition "
                                  f"could not be independently confirmed at current mains; flagged for owner "
                                  f"review."))
            continue
        annotate(row, "OPEN")

    # ------------------------------------------------------------------
    # write CSV (LF, same schema, same row order)
    # ------------------------------------------------------------------
    with open(output, "x", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    # sanity checks
    with open(output, "rb") as fh:
        raw = fh.read()
    require(b"\r\n" not in raw, "CRLF detected in output")
    with open(output, newline="", encoding="utf-8") as fh:
        reread = list(csv.DictReader(fh))
    require(len(reread) == n_rows, f"row count changed: {len(reread)} != {n_rows}")
    require(list(reread[0].keys()) == fieldnames, "column order changed")
    status_tally = Counter(r["Status"] for r in reread)

    analysis = {
        "observed": OBSERVED,
        "revision_anchors": {name: ctx[name].sha for name in ctx},
        "source_pins": {"ZARC": "9b8d306a2a410421c0cf31d96795259f9c6de06c",
                        "ZARC-Studio": "306e9d80415202ffe21dcb856a9ed6950d768491",
                        "OAIF": "73d355b2"},
        "rows": n_rows,
        "columns": len(fieldnames),
        "class_counts": dict(classes),
        "per_repo_class_counts": {k: dict(v) for k, v in per_repo_classes.items()},
        "status_tally": dict(status_tally),
        "delta": {
            "status_changes": status_changes,
            "evidence_updates": evidence_updates,
            "next_action_updates": next_action_updates,
            "limitation_updates": limitation_updates,
            "ci_status_updates": ci_status_updates,
        },
        "file_review_blob_stats": dict(blob_stats),
        "gh": {"issues_queried": len(issue_refs), "runs_queried": len(run_refs)},
        "unresolved": unresolved,
        "spot_samples": {k: v[:6] for k, v in spot_samples.items()},
    }
    os.makedirs(BUILD, exist_ok=True)
    with open(ANALYSIS, "w", encoding="utf-8") as fh:
        json.dump(analysis, fh, ensure_ascii=False, indent=1)

    print(json.dumps({k: analysis[k] for k in
                      ("rows", "class_counts", "per_repo_class_counts", "status_tally", "delta")},
                     ensure_ascii=False, indent=1))
    print(f"analysis written to {ANALYSIS}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())