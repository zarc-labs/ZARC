"""Check and render the work-package closure register.

The register answers one question for each of the 18 engineering work packages:
what is the current closure state of every recorded closure activity, and what
exact evidence or external blocker stands behind that state. It is deliberately
narrow. It does not re-derive the work packages, it does not score progress, and
it cannot promote an activity: a status is a reviewer's statement that has to be
supported by a repository artefact that exists, or by a recorded external
blocker.

Two rules make the file hard to inflate. A package status is never authored: it
is the strongest status of its non-blocked activities, so a package cannot
outrun its own activities. And a package that carries a blocker can never be
COMPLETE, because an external dependency is not something this repository can
close by editing files.

A third rule is about the header. The `assessed_against` revision is resolved
with git before anything renders, so the report may not say "assessed against
revision X" unless X is a commit in this checkout and an ancestor of its tip.
`--check` refuses, rather than tracebacking, when that proof fails; the number
of commits between the anchor and the tip is printed, never committed, because
it changes on every merge.

The human-readable table is generated from the JSON. `--check` fails when the
committed Markdown no longer matches the register.

Run:  python -m engineering.tooling.governance.wp_closure [--check] [--root DIR]
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

STATUSES = ("NOT STARTED", "IN PROGRESS", "PARTIALLY IMPLEMENTED",
            "IMPLEMENTED — NOT VERIFIED", "VERIFIED — SCOPED", "BLOCKED", "COMPLETE")
# Ordered so that "at least as complete as" is a simple comparison between
# non-blocked statuses. BLOCKED carries no rank: it says who owns the next step,
# not how much is done.
PROGRESS = ("NOT STARTED", "IN PROGRESS", "PARTIALLY IMPLEMENTED",
            "IMPLEMENTED — NOT VERIFIED", "VERIFIED — SCOPED", "COMPLETE")
BLOCKER_FIELDS = ("activity", "missing", "why", "authority", "preparation", "closure_evidence")
FIELDS = ("id", "name", "objective", "exit_evidence", "evidence", "activities", "blockers")
SCHEMA = "zarc.wp-closure-register/1"
REPO_ROOT = Path(__file__).resolve().parents[4]
REGISTER = Path("docs/design/engineering-services/wp-closure-register.json")
REPORT = Path("docs/design/engineering-services/wp-closure-register.md")
SEPARATION = (
    ("Development completeness", "the register below"),
    ("Scoped verification", "per-activity status and its named evidence"),
    ("Physical qualification", "NOT RUN: needs authorized hardware (WP-17)"),
    ("Formal approval", "NOT RECORDED: an accountable signer is required"),
    ("Independent acceptance", "NOT RUN: needs an independent organization (WP-18)"),
    ("Production readiness", "NOT CLAIMED"),
    ("Standardization recognition", "NOT CLAIMED"),
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key: " + str(key))
        result[key] = value
    return result


def resolve_assessed_revision(root, revision):
    """Prove the revision anchor this register publishes, or refuse.

    Deep-review 2026-12-29, lane Z4 (row F-14): `assessed_against` was accepted on a 40-hex shape
    regex and then written verbatim into the committed report as "Assessed against revision", so a
    fabricated or garbage-collected commit produced a green register — while the same module already
    proves every `evidence` path exists on disk. Resolution is done the way the estate's other
    tools do it (`check_terminology.resolve_commit`, `configuration_snapshot.commit`).

    Deliberately not published into the report: the commit count between the anchor and `HEAD`,
    because that number moves on every merge and would make the committed report permanently stale
    under `--check`. It is returned for the caller to print.
    """
    def run(*arguments):
        try:
            return subprocess.run(["git", "-C", str(root), *arguments], capture_output=True,
                                  text=True, timeout=60)
        except (OSError, subprocess.SubprocessError) as error:
            require(False, f"cannot resolve the assessed-against anchor: git {arguments[0]} "
                           f"failed in {root}: {error}")

    resolved = run("rev-parse", "--verify", "--end-of-options", revision + "^{commit}")
    require(resolved.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", resolved.stdout.strip())
            is not None,
            f"assessed_against does not resolve to a commit in this repository: {revision}")
    commit = resolved.stdout.strip()
    ancestor = run("merge-base", "--is-ancestor", commit, "HEAD")
    require(ancestor.returncode == 0,
            f"assessed_against {commit} is not an ancestor of the checked-out tip; the register "
            "would describe a revision this checkout cannot reproduce")
    date = run("show", "-s", "--format=%cI", commit)
    require(date.returncode == 0, f"cannot read the commit date of {commit}")
    behind = run("rev-list", "--count", f"{commit}..HEAD")
    require(behind.returncode == 0, f"cannot measure the distance from {commit} to HEAD")
    return {"resolved": commit, "committed_at": date.stdout.strip(),
            "commits_between_anchor_and_tip": int(behind.stdout.strip())}


def load(root):
    path = Path(root) / REGISTER
    require(path.is_file(), "missing closure register: " + REGISTER.as_posix())
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    validate(root, data)
    # The anchor claim is bound here, on the path that renders and checks the published report.
    # `validate` alone stays shape-only so a synthetic register can be tested for its activity
    # rules without a git object database; `render` below refuses anything that never probed.
    data["revision_probe"] = resolve_assessed_revision(root, data["assessed_against"])
    return data


def validate(root, data):
    require(isinstance(data, dict) and set(data) == {"schema", "baseline", "assessed_against",
                                                     "limitations", "work_packages"},
            "invalid closure register header")
    require(data["schema"] == SCHEMA, "invalid closure register schema")
    require(re.fullmatch(r"ZARC \d+\.\d+\.\d+", data["baseline"]) is not None, "invalid baseline")
    require(re.fullmatch(r"[0-9a-f]{40}", data["assessed_against"]) is not None, "invalid revision")
    require(isinstance(data["limitations"], list) and all(isinstance(row, str) and row.strip()
                                                         for row in data["limitations"]),
            "invalid limitation list")
    packages = data["work_packages"]
    require(isinstance(packages, list) and len(packages) == 18, "expected 18 work packages")
    seen = set()
    counts = {}
    for index, package in enumerate(packages, 1):
        require(isinstance(package, dict) and set(package) == set(FIELDS), "invalid work package record")
        require(package["id"] == f"WP-{index:02d}", "work packages must be in numeric order")
        require(package["id"] not in seen, "duplicate work package")
        seen.add(package["id"])
        for field in ("name", "objective", "exit_evidence"):
            require(isinstance(package[field], str) and package[field].strip(),
                    f"{package['id']}: empty {field}")
        evidence = package["evidence"]
        require(isinstance(evidence, list), f"{package['id']}: invalid evidence list")
        for relative in evidence:
            require(isinstance(relative, str) and relative.strip(), f"{package['id']}: invalid evidence path")
            require((Path(root) / relative).is_file(), f"{package['id']}: evidence path does not exist: {relative}")
        counts[package["id"]] = validate_activities(package, index)
        validate_blockers(package, counts[package["id"]])
    require(sum(len(row) for row in counts.values()) == 323,
            "expected 323 closure activities")
    return data


def validate_activities(package, index):
    activities = package["activities"]
    require(isinstance(activities, list) and activities, f"{package['id']}: no closure activities")
    ids = []
    for activity in activities:
        require(isinstance(activity, list) and len(activity) in (3, 4), f"{package['id']}: invalid activity record")
        activity_id, title, status = activity[:3]
        require(isinstance(activity_id, str) and re.fullmatch(rf"WP-{index:02d}\.\d\d", activity_id) is not None,
                f"{package['id']}: activity ID outside its package: {activity_id!r}")
        require(isinstance(title, str) and title.strip(), f"{activity_id}: empty title")
        require(status in STATUSES, f"{activity_id}: status outside the recorded vocabulary: {status!r}")
        if len(activity) == 4:
            require(isinstance(activity[3], str) and activity[3].strip(), f"{activity_id}: empty note")
        ids.append(activity_id)
    require(len(set(ids)) == len(ids), f"{package['id']}: duplicate activity")
    require(ids == sorted(ids), f"{package['id']}: activities must be in numeric order")
    return ids


def validate_blockers(package, activity_ids):
    blockers = package["blockers"]
    require(isinstance(blockers, list), f"{package['id']}: invalid blocker list")
    statuses = {activity[0]: activity[2] for activity in package["activities"]}
    declared = set()
    for blocker in blockers:
        require(isinstance(blocker, dict) and set(blocker) == set(BLOCKER_FIELDS),
                f"{package['id']}: a blocker must record {', '.join(BLOCKER_FIELDS)}")
        require(all(isinstance(blocker[field], str) and blocker[field].strip() for field in BLOCKER_FIELDS),
                f"{package['id']}: the activity {blocker['activity']} blocker has an empty field")
        activity_id = blocker["activity"]
        require(activity_id in statuses, f"{package['id']}: blocker names an unknown activity: {activity_id}")
        require(activity_id not in declared, f"{package['id']}: duplicate blocker for {activity_id}")
        require(statuses[activity_id] == "BLOCKED", f"{activity_id}: only a BLOCKED activity may carry a blocker")
        declared.add(activity_id)
    undecided = {key for key, status in statuses.items() if status == "BLOCKED"} - declared
    require(not undecided, f"{package['id']}: BLOCKED activities without a recorded blocker: {sorted(undecided)}")


def package_status(package):
    """The weakest started activity, so a package cannot outrun its own work.

    Unstarted activities are excluded from the comparison but still prevent
    COMPLETE: a package whose checklist contains an unstarted activity has not
    met its own definition of done. A package with nothing started reports the
    state of its most advanced activity, which is NOT STARTED unless a blocker
    explains why it cannot begin.
    """
    started = [activity[2] for activity in package["activities"]
               if activity[2] not in ("BLOCKED", "NOT STARTED")]
    if not started:
        return "BLOCKED" if package["blockers"] else "NOT STARTED"
    status = PROGRESS[min(PROGRESS.index(value) for value in started)]
    if status == "COMPLETE":
        require(not package["blockers"], f"{package['id']}: a package with a blocker cannot be COMPLETE")
        require(all(activity[2] == "COMPLETE" for activity in package["activities"]),
                f"{package['id']}: a package with an unfinished activity cannot be COMPLETE")
    return status


def summarise(data):
    rows = []
    for package in data["work_packages"]:
        status = package_status(package)
        tally = Counter(activity[2] for activity in package["activities"])
        rows.append({"id": package["id"], "name": package["name"], "status": status,
                     "activities": len(package["activities"]),
                     "not_started": tally["NOT STARTED"], "unverified": tally["IMPLEMENTED — NOT VERIFIED"],
                     "blocked": tally["BLOCKED"], "blockers": len(package["blockers"]),
                     "tally": tally})
    return rows


def cell(value):
    return str(value).replace("|", "\\|")


def render(data):
    probe = data.get("revision_probe")
    require(isinstance(probe, dict) and probe.get("resolved") == data["assessed_against"],
            "refusing to render a closure register whose assessed-against anchor has not been "
            "resolved with git (call load(), or resolve_assessed_revision first)")
    rows = summarise(data)
    lines = [
        "# Work-package closure register",
        "",
        "**Generated file.** `python -m engineering.tooling.governance.wp_closure` rewrites it;",
        "`--check` fails when the committed copy no longer matches the register.",
        "",
        f"- Baseline: **{data['baseline']}**",
        f"- Assessed against revision: `{data['assessed_against']}` "
        f"(resolved against this checkout; commit date {probe['committed_at']})",
        f"- Work packages: **{len(rows)}**; recorded closure activities: **{sum(row['activities'] for row in rows)}**",
        "- Status vocabulary: `NOT STARTED`, `IN PROGRESS`, `PARTIALLY IMPLEMENTED`,",
        "  `IMPLEMENTED — NOT VERIFIED`, `VERIFIED — SCOPED`, `BLOCKED`, `COMPLETE`.",
        "",
        "A package status is the weakest status of its started activities. It is computed,",
        "never authored, so a package cannot outrun the activities beneath it. Unstarted",
        "activities are listed in the tally below and prevent `COMPLETE`. A package that",
        "records a blocker can never be `COMPLETE`: an external dependency is not closable",
        "by editing this repository.",
        "",
        "## Closure by work package",
        "",
        "| WP | Work package | Status | Activities | Not started | Unverified | Blocked |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    lines += [f"| {cell(row['id'])} | {cell(row['name'])} | {cell(row['status'])} | "
              f"{row['activities']} | {row['not_started']} | {row['unverified']} | {row['blocked']} |"
              for row in rows]
    lines += ["", "## Layer separation", "",
              "Completion is reported per layer. Only the first two are addressed by this",
              "register; the rest stay explicitly unclaimed.", "",
              "| Layer | State |", "| --- | --- |"]
    lines += [f"| {cell(name)} | {cell(state)} |" for name, state in SEPARATION]

    for package, row in zip(data["work_packages"], rows):
        lines += ["", f"## {package['id']} — {package['name']}", "",
                  f"**Status:** {row['status']}", "",
                  f"**Objective:** {package['objective']}", "",
                  f"**Exit evidence required:** {package['exit_evidence']}", ""]
        if package["evidence"]:
            lines += ["**Repository evidence for this package:**", ""]
            lines += [f"- `{relative}`" for relative in package["evidence"]]
            lines += [""]
        lines += ["| Activity | Closure activity | Status |", "| --- | --- | --- |"]
        lines += [f"| {cell(activity[0])} | {cell(activity[1])} | {cell(activity[2])} |"
                  for activity in package["activities"]]
        if package["blockers"]:
            lines += ["", "**External blockers:**", ""]
            for blocker in package["blockers"]:
                lines += [f"- `{blocker['activity']}` — missing: {blocker['missing']}",
                          f"  - Why: {blocker['why']}",
                          f"  - Authority: {blocker['authority']}",
                          f"  - Preparation: {blocker['preparation']}",
                          f"  - Closing evidence: {blocker['closure_evidence']}"]
        counted = Counter(activity[2] for activity in package["activities"])
        listed = ", ".join(f"{status} {counted[status]}"
                           for status in STATUSES if counted[status])
        lines += ["", f"Activity statuses: {listed}.", ""]

    lines += ["## Limitations", ""]
    lines += [f"- {row}" for row in data["limitations"]]
    lines += ["", "A status here is an engineering assessment against the named evidence.",
              "It is not independent review, formal approval, physical qualification or",
              "product acceptance, and it does not carry any of those.", ""]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="fail when the committed report no longer matches the register")
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    try:
        data = load(args.root)
        text = render(data)
    except ValueError as error:
        # A stated refusal, not a traceback: the same rule as `master_rtm` -- an evidence tool that
        # cannot prove its own claim exits non-zero and writes nothing.
        print(f"REFUSED: {error}")
        print("No report was generated or rewritten.")
        return 1
    probe = data["revision_probe"]
    # Printed, not committed: the distance to the tip changes with every merge, so publishing it
    # would make `--check` fail on a register that has not drifted.
    print(f"ANCHOR: {probe['resolved'][:12]} resolves in this checkout; "
          f"commit date {probe['committed_at']}; "
          f"{probe['commits_between_anchor_and_tip']} commits between the anchor and HEAD")
    text = render(data)
    target = Path(args.root) / REPORT
    if args.check:
        if not target.exists():
            print(f"MISSING: {REPORT.as_posix()} has not been generated")
            return 1
        if target.read_text(encoding="utf-8") != text:
            print(f"STALE: {REPORT.as_posix()} does not match the register; "
                  "run `python -m engineering.tooling.governance.wp_closure`")
            return 1
        print(f"CURRENT: {REPORT.as_posix()} matches the register")
        return 0
    target.write_text(text, encoding="utf-8", newline="\n")
    print(f"WROTE: {REPORT.as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
