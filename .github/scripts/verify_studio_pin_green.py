#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Decide whether the pinned Studio revision actually carries a green consolidated verdict.

`.github/scripts/verify-studio-pin.sh` proves two things about `studio_commit` in
`.github/zarc-studio-pin.json`: that the revision is an ancestor of Studio `main`, and that it
lags `main` by no more than `max_commits_behind_main`. Neither of those says anything about the
verdict *recorded for that revision*. The repository-level rule that a pin must name a revision
whose consolidated Studio run is green was prose only: no consumer of the pin ever queried the
Actions API, so a pin could pass the gate while its green claim was false. This script makes that
claim a measurement.

Outcomes are deliberately separated, because collapsing them is how a false green gets published:

  GREEN_VERIFIED    A completed run of the consolidated entry workflow at exactly this revision
                    finished `success`. Only this outcome satisfies the gate (exit 0).
  NOT_GREEN         The newest such run completed with a non-success conclusion: failure,
                    timed_out, startup_failure, action_required or cancelled. A cancelled run is
                    reported as NOT_GREEN with `detail=cancelled_no_verdict_produced`, never as a
                    pass: nothing certifies this revision. (exit 1)
  NO_VERDICT        Runs exist for the revision, or the revision queried cleanly returned an empty
                    list, but no run of the consolidated entry workflow produced a verdict. An
                    empty run list is NOT a pass. A `completed` run whose conclusion is `skipped`
                    or `neutral` is `completed_but_unrun` and lands here too. (exit 2)
  IN_FLIGHT         The newest entry run is `queued`, `requested`, `waiting`, `pending` or
                    `in_progress`. An in-flight run is not verification. This stays IN_FLIGHT even
                    when an older completed success exists at the same revision, and prints
                    `superseded_green_run=<id>` so the older evidence is visible rather than
                    silently preferred. (exit 3)
  NOT_VERIFIED      The measurement itself could not be made: the revision is not a full 40-hex
                    SHA, the topology cannot be resolved, the API is unreachable or returns a
                    truncated or unrecognisable payload. Fail closed, loudly. (exit 4)

Why the full 40-hex matters. Measured 2026-12-19 against `zarc-labs/ZARC-Studio`:
`actions/runs?head_sha=ff791807` (8-hex) returns `total_count: 0`, and
`actions/runs?head_sha=0000000000000000000000000000000000000000` also returns `total_count: 0`.
A short pin is therefore indistinguishable, at the API, from a revision with no runs, so a
non-40-hex pin must be refused as a measurement failure (exit 4) before any query is issued,
rather than being reported as NO_VERDICT.

How the verdict workflow is identified. Not by a name grep. A workflow whose name or filename
happens to contain "consolidated" proves nothing, and conversely the absence of a keyword in
`.github/workflows/` does not prove a check is ungated, because a workflow can be invoked
indirectly through `uses:`. This script reads the pinned Studio tree and takes the entry point to
be the unique file that declares a `push` trigger, is not named by any other workflow's `uses:`,
CALLS at least one child workflow, and carries exactly one job whose `needs:` covers every `uses:`
job in that file on `if: always()`. A push trigger alone does not make a workflow the consolidated
verdict: a standalone push-triggered check that calls nothing and aggregates nothing cannot record
a verdict, so it is disqualified by topology rather than by name. Zero or several qualifying
candidates is a measurement failure, not a guess. The
`GET /actions/workflows` listing is not used as a source of topology: a deleted workflow can
remain listed there as `active`.

Modes. `--mode report` is the credential-free dry mode: it performs the same measurement and
prints the same machine-readable record but always exits 0, so it can be run locally to ask a
question without asserting a verdict. `--mode enforce` maps the outcome onto the exit codes above
and is what CI must call. A token is optional: `GITHUB_TOKEN`/`GH_TOKEN` is used when present and
the API is queried unauthenticated otherwise; if neither reaches the API the result is
NOT_VERIFIED, never a pass.

Scope limits, stated rather than assumed. This script only audits the live `studio_commit`. It
never reads `frozen_baselines` (deliberately fixed historical revisions whose workflows warn
instead of failing) and never reads `bound_revisions` in any governance registry (a
revision-bound snapshot that must not be advanced mechanically). It also cannot advance, widen or
rewrite a pin: it has no write path to `.github/zarc-studio-pin.json`. A gate that fails here is a
finding about the claim, not an instruction to move the pin to an unverified revision.

A pass here is a provider-reported workflow-run conclusion for the pinned revision. It is not an
approval, a review, or a statement that any product behaviour was verified, and it says nothing
about the OAIF candidate, whose gates remain NOT_APPROVED / NOT_AUTHORIZED.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

STUDIO_REPO = "zarc-labs/ZARC-Studio"
PIN_FILE = ".github/zarc-studio-pin.json"
API_ROOT = "https://api.github.com"

EXIT_GREEN = 0
EXIT_NOT_GREEN = 1
EXIT_NO_VERDICT = 2
EXIT_IN_FLIGHT = 3
EXIT_NOT_VERIFIED = 4

HEX40 = re.compile(r"\b[0-9a-f]{40}\b")
IN_FLIGHT_STATUSES = ("queued", "requested", "waiting", "pending", "in_progress")
SUCCESS_CONCLUSIONS = ("success",)
UNRUN_CONCLUSIONS = ("skipped", "neutral")
FAILED_CONCLUSIONS = ("failure", "cancelled", "timed_out", "action_required", "startup_failure")
# `cancelled` produces no verdict at all. It is still grouped with the failures for the gate,
# because reading a cancelled consolidated run as "not evaluated, so not a problem" is precisely
# the fail-open this check exists to remove.
CANCELLED_DETAIL = "cancelled_no_verdict_produced"


class MeasurementError(Exception):
    """The green claim could not be measured; the caller must report NOT_VERIFIED."""


def normalize_revision(value: str) -> str:
    """Accept only a full lowercase 40-hex revision, or refuse it as unmeasurable."""
    text = (value or "").strip()
    if not text:
        raise MeasurementError("pinned revision is empty")
    if not re.fullmatch(r"[0-9a-fA-F]{40}", text):
        raise MeasurementError(
            "a Studio Actions verdict query needs the full 40-hex revision; observed %r "
            "(a short SHA returns an empty run list, which must not be read as a verdict)"
            % text)
    return text.lower()


def _on_block(source: str) -> str:
    """The raw `on:` block of a workflow, without the job body."""
    match = re.search(r"^on:\n((?:[ \t].*\n|\n)*?)(?=^\S)", source, re.M)
    if match is None:
        # `on: [push, workflow_dispatch]` and other flow-style trigger values.
        match = re.search(r"^on:[ \t]+(\[[^\n]*\]|[^\n]+)$", source, re.M)
        return match.group(1) if match else ""
    return match.group(1)


def _uses_targets(source: str) -> set:
    """File identities this workflow calls. A comment line registers nothing."""
    targets = set()
    for line in source.splitlines():
        if line.lstrip().startswith("#"):
            continue
        match = re.search(r"uses:\s*(\S+)", line)
        if match is None:
            continue
        # Both local (`./.github/workflows/x.yml`) and cross-repository references end in the
        # file identity. The character class this replaced excluded `/`, so it matched neither
        # form and also missed every `owner/repo/...` path: `called` stayed empty, every
        # push-triggered workflow looked uncalled, and the consolidated entry point read as
        # ambiguous in a tree whose entry point was in fact unique.
        name = match.group(1).split("@", 1)[0].rsplit("/", 1)[-1]
        if re.fullmatch(r"[A-Za-z0-9_.-]+\.ya?ml", name):
            targets.add(name)
    return targets


def resolve_consolidated_entry(workflow_dir: Path):
    """Derive (file, workflow name, verdict job, child count) from the repo's own topology."""
    workflow_dir = Path(workflow_dir)
    files = sorted(workflow_dir.glob("*.yml")) + sorted(workflow_dir.glob("*.yaml"))
    if not files:
        raise MeasurementError("no workflow files found under %s" % workflow_dir)
    sources = {path.name: path.read_text(encoding="utf-8") for path in files}
    called = set()
    for source in sources.values():
        called |= _uses_targets(source)
    roots = [name for name, source in sources.items()
             if re.search(r"^\s*push:", _on_block(source), re.M) and name not in called]
    if len(roots) != 1:
        # The trigger census is the primary rule and normally decides on its own. Topology is used
        # only to break a tie, never to re-adjudicate a unique answer: requiring an entry to match
        # an aggregation shape as well would turn a previously working resolution into a refusal
        # whenever a pilot reformats its verdict job.
        qualified = {}
        for name in roots:
            children, verdicts = _aggregate_shape(sources[name])
            if children and len(verdicts) == 1:
                qualified[name] = (children, verdicts[0])
        if len(qualified) != 1:
            raise MeasurementError(
                "consolidated entry point is not unique: push-triggered uncalled workflows are %s, "
                "of which %s carry a verdict job that needs every child they call on `if: always()`; "
                "exactly one must, refusing to guess which one records the verdict"
                % (", ".join(sorted(roots)) or "none",
                   ", ".join(sorted(qualified)) or "none"))
        roots = list(qualified)
    entry = roots[0]
    source = sources[entry]
    children, verdicts = _aggregate_shape(source)
    if not children:
        raise MeasurementError("consolidated entry %s calls no workflow" % entry)
    if len(verdicts) != 1:
        raise MeasurementError(
            "verdict job of %s is not unique: candidates %s"
            % (entry, ", ".join(sorted(verdicts)) or "none"))
    name = re.search(r"^name:[ \t]+(\S.*)$", source, re.M)
    return {"workflow_file": entry,
            "workflow_name": (name.group(1).strip().strip("'\"") if name else ""),
            "verdict_job": verdicts[0],
            "child_count": len(children),
            "topology": "local-tree"}


def _aggregate_shape(source: str):
    """(jobs calling a child workflow, jobs whose needs: covers them all on `if: always()`).

    A verdict job must depend on every child the entry calls and run even when they fail, which is
    what makes it the record of the whole run. Returning candidates rather than a single answer
    keeps the two distinct refusals -- an entry that calls nothing, and an entry whose verdict is
    ambiguous -- intact for the caller that has to report them.
    """
    jobs = re.findall(r"^  ([A-Za-z0-9_-]+):\n", source, re.M)
    children = [job for job in jobs
                if re.search(r"^    uses: ", _job_block(source, job) or "", re.M)]
    verdicts = [job for job in jobs
                if set(_job_needs(_job_block(source, job))) >= set(children)
                and "    if: always()" in (_job_block(source, job) or "")]
    return children, verdicts


def _job_block(source: str, job: str):
    match = re.search(r"^  %s:\n((?:    .*\n|\n|      .*\n)*)" % re.escape(job), source, re.M)
    return match.group(0) if match else ""


def _job_needs(block: str):
    """The job ids in a `needs:` list: six-space items, matched on the raw line."""
    return [line[len("      - "):] for line in block.splitlines()
            if re.fullmatch(r"      - [A-Za-z0-9_-]+", line)]


def _token() -> str:
    return os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""


def _get_json(url: str, token: str):
    headers = {"Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28",
               "User-Agent": "zarc-verify-studio-pin-green"}
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers),
                                    timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise MeasurementError("GitHub API returned HTTP %s for %s" % (error.code, url))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
        raise MeasurementError("GitHub API unreachable for %s: %s" % (url, error))


def fetch_runs(repo: str, revision: str, token: str):
    """Every workflow run at this exact revision, paginated and completeness-checked."""
    collected, page, total = [], 1, None
    while total is None or len(collected) < total:
        if page > 20:
            raise MeasurementError("run inventory exceeds bounded pagination")
        query = "head_sha=%s&per_page=100&page=%d" % (revision, page)
        payload = _get_json("%s/repos/%s/actions/runs?%s" % (API_ROOT, repo, query), token)
        if not isinstance(payload, dict):
            raise MeasurementError("run inventory payload is not an object")
        count = payload.get("total_count")
        rows = payload.get("workflow_runs")
        if type(count) is not int or count < 0:
            raise MeasurementError("run inventory has an invalid total_count")
        if not isinstance(rows, list):
            raise MeasurementError("run inventory has no workflow_runs list")
        if total is not None and count != total:
            raise MeasurementError("run inventory changed during pagination")
        total = count
        if not rows and len(collected) < total:
            raise MeasurementError("run inventory is truncated at page %d" % page)
        collected.extend(rows)
        page += 1
    if len(collected) != total:
        raise MeasurementError("run inventory collected %d of %d runs"
                               % (len(collected), total))
    return collected


def fetch_topology(repo: str, revision: str, token: str):
    """Fallback topology read from the pinned revision, when no Studio tree is at hand."""
    listing = _get_json("%s/repos/%s/contents/.github/workflows?ref=%s"
                        % (API_ROOT, repo, revision), token)
    if not isinstance(listing, list) or not listing:
        raise MeasurementError("workflow directory listing at %s is empty or malformed"
                               % revision[:12])
    names = [entry["name"] for entry in listing
             if isinstance(entry, dict) and entry.get("type") == "file"
             and entry.get("name", "").endswith((".yml", ".yaml"))]
    if len(names) > 80:
        raise MeasurementError("workflow directory exceeds the bounded topology read")
    root = Path(os.environ.get("RUNNER_TEMP", os.environ.get("TMP", "."))) / "studio-topology"
    root.mkdir(parents=True, exist_ok=True)
    for name in names:
        payload = _get_json("%s/repos/%s/contents/.github/workflows/%s?ref=%s"
                            % (API_ROOT, repo, name, revision), token)
        if not isinstance(payload, dict) or not payload.get("content"):
            raise MeasurementError("workflow content is unreadable: " + name)
        (root / name).write_bytes(base64.b64decode(payload["content"]))
    result = resolve_consolidated_entry(root)
    result["topology"] = "api-at-pinned-revision"
    return result


def select_entry_runs(runs, workflow_file: str):
    """Runs of one workflow *file identity*, not one display name."""
    wanted = ".github/workflows/" + workflow_file
    selected = []
    for run in runs:
        if not isinstance(run, dict):
            raise MeasurementError("run inventory contains a non-object entry")
        path = (run.get("path") or "").split("@", 1)[0]
        if path == wanted:
            selected.append(run)
    return sorted(selected, key=lambda run: (run.get("run_number", 0),
                                             run.get("run_attempt", 1), run.get("id", 0)))


def classify(entry_runs):
    """Map run records onto the five distinguishable outcomes."""
    if not entry_runs:
        return {"result": "NO_VERDICT", "detail": "no_run_of_consolidated_entry_workflow",
                "status": "absent", "conclusion": "absent", "run_id": "none",
                "superseded_green_run": "none"}
    newest = entry_runs[-1]
    status = str(newest.get("status") or "").strip().lower()
    conclusion = str(newest.get("conclusion") or "").strip().lower() or "none"
    identity = str(newest.get("id", "none"))
    older_green = [run for run in entry_runs[:-1]
                   if str(run.get("status")) == "completed"
                   and str(run.get("conclusion")) == "success"]
    superseded = str(older_green[-1]["id"]) if older_green else "none"
    if status in IN_FLIGHT_STATUSES:
        return {"result": "IN_FLIGHT", "detail": "run_not_terminal",
                "status": status, "conclusion": conclusion, "run_id": identity,
                "superseded_green_run": superseded}
    if status != "completed":
        return {"result": "NOT_VERIFIED", "detail": "unrecognised_run_status_" + (status or "blank"),
                "status": status, "conclusion": conclusion, "run_id": identity,
                "superseded_green_run": superseded}
    if conclusion in SUCCESS_CONCLUSIONS:
        return {"result": "GREEN_VERIFIED", "detail": "completed_success",
                "status": status, "conclusion": conclusion, "run_id": identity,
                "superseded_green_run": superseded}
    if conclusion in UNRUN_CONCLUSIONS:
        return {"result": "NO_VERDICT", "detail": "completed_but_unrun_" + conclusion,
                "status": status, "conclusion": conclusion, "run_id": identity,
                "superseded_green_run": superseded}
    if conclusion in FAILED_CONCLUSIONS:
        detail = CANCELLED_DETAIL if conclusion == "cancelled" else "completed_" + conclusion
        return {"result": "NOT_GREEN", "detail": detail,
                "status": status, "conclusion": conclusion, "run_id": identity,
                "superseded_green_run": superseded}
    return {"result": "NOT_VERIFIED", "detail": "unrecognised_run_conclusion_" + conclusion,
            "status": status, "conclusion": conclusion, "run_id": identity,
            "superseded_green_run": superseded}


EXIT_BY_RESULT = {"GREEN_VERIFIED": EXIT_GREEN, "NOT_GREEN": EXIT_NOT_GREEN,
                  "NO_VERDICT": EXIT_NO_VERDICT, "IN_FLIGHT": EXIT_IN_FLIGHT,
                  "NOT_VERIFIED": EXIT_NOT_VERIFIED}


def read_pinned_revision(pin_path: Path):
    try:
        document = json.loads(Path(pin_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise MeasurementError("pin file %s is unreadable: %s" % (pin_path, error))
    if not isinstance(document, dict) or "studio_commit" not in document:
        raise MeasurementError("pin file %s has no studio_commit key" % pin_path)
    return str(document["studio_commit"])


def measure(revision: str, repo: str, studio_dir: str, workflow_file: str,
          runs: list = None, token: str = None):
    """Resolve topology, query the API (or accept a captured payload) and classify."""
    token = _token() if token is None else token
    record = {"repo": repo, "revision": revision}
    if workflow_file:
        record.update(workflow_file=workflow_file, workflow_name="explicit-override",
                      verdict_job="explicit-override", child_count="n/a",
                      topology="explicit-override")
    elif studio_dir:
        entry = resolve_consolidated_entry(Path(studio_dir) / ".github" / "workflows")
        record.update(entry)
    else:
        record.update(fetch_topology(repo, revision, token))
    if runs is None:
        runs = fetch_runs(repo, revision, token)
    record["runs_at_revision"] = len(runs)
    entry_runs = select_entry_runs(runs, record["workflow_file"])
    record["entry_runs"] = len(entry_runs)
    record.update(classify(entry_runs))
    record["token"] = "present" if token else "absent"
    record["exit_code"] = EXIT_BY_RESULT[record["result"]]
    return record


def emit(record, mode, stream=sys.stdout):
    fields = [("result", record["result"]), ("detail", record["detail"]),
              ("repo", record["repo"]), ("revision", record["revision"]),
              ("workflow_file", record["workflow_file"]),
              ("verdict_job", record["verdict_job"]),
              ("child_count", record["child_count"]),
              ("topology", record["topology"]), ("runs_at_revision", record["runs_at_revision"]),
              ("entry_runs", record["entry_runs"]), ("run_id", record["run_id"]),
              ("status", record["status"]), ("conclusion", record["conclusion"]),
              ("superseded_green_run", record["superseded_green_run"]),
              ("auth", record["token"]), ("mode", mode),
              ("exit_code", record["exit_code"])]
    line = "STUDIO_PIN_GREEN " + " ".join("%s=%s" % pair for pair in fields)
    print(line, file=stream)
    if record["result"] != "GREEN_VERIFIED":
        print("STUDIO_PIN_GREEN NOT VERIFIED: the green claim for studio_commit in %s has no "
              "completed success consolidated verdict at this revision (%s). This gate measures a "
              "provider-reported run conclusion; it is not an approval, and it is not a reason to "
              "advance the pin." % (PIN_FILE, record["detail"]), file=stream)
    if mode == "enforce":
        if record["result"] == "GREEN_VERIFIED":
            print("::notice::Studio pin %s has a completed success consolidated verdict (run %s "
                  "of %s, %s admitted legs)."
                  % (record["revision"][:12], record["run_id"], record["workflow_file"],
                     record["child_count"]))
        else:
            print("::error::Studio pin green claim is NOT VERIFIED: result=%s detail=%s "
                  "revision=%s workflow=%s" % (record["result"], record["detail"],
                                               record["revision"], record["workflow_file"]))
    return record["exit_code"]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=".", help="ZARC checkout holding the pin file")
    parser.add_argument("--pin-file", default=PIN_FILE)
    parser.add_argument("--revision", default=None,
                        help="override the pinned revision (still must be full 40-hex)")
    parser.add_argument("--repo", default=STUDIO_REPO)
    parser.add_argument("--studio-dir", default=None,
                        help="Studio tree checked out at the pinned revision; topology source")
    parser.add_argument("--workflow-file", default=None,
                        help="explicit consolidated workflow, bypassing topology resolution")
    parser.add_argument("--runs-file", default=None,
                        help="captured actions/runs payload; for local evidence runs only")
    parser.add_argument("--mode", choices=("report", "enforce"), default="report")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    try:
        revision = normalize_revision(args.revision or read_pinned_revision(root / args.pin_file))
        runs = None
        if args.runs_file:
            payload = json.loads(Path(args.runs_file).read_text(encoding="utf-8"))
            runs = payload["workflow_runs"] if isinstance(payload, dict) else payload
            if not isinstance(runs, list):
                raise MeasurementError("--runs-file payload has no run list")
        record = measure(revision, args.repo, args.studio_dir,
                         args.workflow_file, runs)
    except MeasurementError as error:
        record = {"result": "NOT_VERIFIED", "detail": "measurement_failure",
                  "repo": args.repo, "revision": (args.revision or "read-from-pin"),
                  "workflow_file": args.workflow_file or "unresolved",
                  "verdict_job": "unresolved", "child_count": "n/a",
                  "topology": "unresolved", "runs_at_revision": "n/a", "entry_runs": "n/a",
                  "run_id": "none", "status": "n/a", "conclusion": "n/a",
                  "superseded_green_run": "n/a", "token": "present" if _token() else "absent",
                  "exit_code": EXIT_NOT_VERIFIED, "reason": str(error)}
        print("STUDIO_PIN_GREEN NOT VERIFIED: %s" % error, file=sys.stderr)
        emit(record, args.mode)
        return EXIT_NOT_VERIFIED if args.mode == "enforce" else EXIT_GREEN
    if args.mode == "report":
        emit(record, args.mode)
        return EXIT_GREEN
    return emit(record, args.mode)


if __name__ == "__main__":
    sys.exit(main())
