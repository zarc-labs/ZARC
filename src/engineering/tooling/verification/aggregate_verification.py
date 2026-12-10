"""Record the development workflow verdict for one exact main revision."""
# SPDX-License-Identifier: MIT
import argparse
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

EXPECTED = (
    "Check repository terminology",
    "Prepare implementation register",
    "Prepare independent architecture review inputs",
    "Verify 5.0.0 requirements",
    "Verify architecture package",
    "Verify architecture clause review inventory",
    "Verify requirement semantic review",
    "Verify engineering services",
    "Verify local engineering workflow",
    "Verify native alpha CAN FD binding",
    "Verify candidate native core",
    "Verify virtual Zephyr runtime",
    "Verify Renode host evidence tooling",
    "Verify parallel Renode peripherals",
    "Verify Renode virtual prototype",
    "Verify signed records and update validation",
    "Verify portable simulator checks",
    "Verify isolated Renode SIL Kit clock bridge",
    "Verify integrated virtual vehicle demonstrator",
    "Verify priority host and virtual regressions",
    "Verify isolated native CANopen",
    "Verify isolated native CAN XL",
    "Verify isolated native FlexRay SIL Kit event path",
    "Verify isolated native ISOBUS gateway",
    "Verify isolated native ISO-TP",
    "Verify isolated native J1939",
    "Verify isolated native TAPRIO",
)

# Each gate is defined by one workflow file in .github/workflows. A gate whose file is
# absent cannot produce an exact-main push result, so the aggregate can never be PASS.
GATE_WORKFLOWS = {
    "Check repository terminology": "terminology-check.yml",
    "Prepare implementation register": "prepare-implementation-register.yml",
    "Prepare independent architecture review inputs": "prepare-independent-review.yml",
    "Verify 5.0.0 requirements": "verify.yml",
    "Verify architecture package": "verify-architecture.yml",
    "Verify architecture clause review inventory": "verify-clause-review.yml",
    "Verify requirement semantic review": "verify-requirement-review.yml",
    "Verify engineering services": "verify-engineering-services.yml",
    "Verify local engineering workflow": "verify-local-engineering.yml",
    "Verify native alpha CAN FD binding": "verify-native-binding.yml",
    "Verify candidate native core": "verify-native-core.yml",
    "Verify virtual Zephyr runtime": "verify-zephyr-runtime-virtual.yml",
    "Verify Renode host evidence tooling": "verify-renode-host.yml",
    "Verify parallel Renode peripherals": "verify-renode-peripherals.yml",
    "Verify Renode virtual prototype": "verify-renode.yml",
    "Verify signed records and update validation": "verify-signed-records.yml",
    "Verify portable simulator checks": "verify-simulator-readiness.yml",
    "Verify isolated Renode SIL Kit clock bridge": "verify-synchronized-simulation.yml",
    "Verify integrated virtual vehicle demonstrator": "verify-vehicle-demonstrator.yml",
    "Verify priority host and virtual regressions": "verify-priority-batch.yml",
    "Verify isolated native CANopen": "verify-canopen-virtual.yml",
    "Verify isolated native CAN XL": "verify-canxl-virtual.yml",
    "Verify isolated native FlexRay SIL Kit event path": "verify-flexray-silkit.yml",
    "Verify isolated native ISOBUS gateway": "verify-isobus-virtual.yml",
    "Verify isolated native ISO-TP": "verify-isotp-virtual.yml",
    "Verify isolated native J1939": "verify-j1939-virtual.yml",
    "Verify isolated native TAPRIO": "verify-tsn-taprio.yml",
}


def absent_gate_workflows(root):
    """Gates whose defining workflow file is not in this revision's tree."""
    directory = Path(root) / ".github" / "workflows"
    present = {path.name for path in directory.glob("*.y*ml")}
    return sorted(name for name, filename in GATE_WORKFLOWS.items() if filename not in present)


def push_triggered_gate_workflows(root):
    """Gates with a workflow file that runs on a main push.

    Only these can produce an exact-main result; a dispatch-only gate records
    evidence for the revision a human chose, not for main.
    """
    directory = Path(root) / ".github" / "workflows"
    return sorted(name for name, filename in GATE_WORKFLOWS.items()
                  if (directory / filename).exists()
                  and re.search(r"^  push:$", (directory / filename).read_text(encoding="utf-8"),
                                re.MULTILINE))


def manual_only_gate_workflows(root):
    """Gates with a workflow file that never triggers on a main push."""
    present = {name for name, filename in GATE_WORKFLOWS.items()
               if (Path(root) / ".github" / "workflows" / filename).exists()}
    return sorted(present - set(push_triggered_gate_workflows(root)))


def aggregate(commit, runs):
    latest = {}
    for run in runs:
        if (run.get("head_sha") != commit or run.get("event") != "push"
                or run.get("head_branch") != "main" or run.get("name") not in EXPECTED):
            continue
        name = run["name"]
        # Display name alone is not workflow identity. Match the complete
        # expected path, optionally qualified with the exact main ref.
        expected_path = ".github/workflows/" + GATE_WORKFLOWS[name]
        if run.get("path") not in {expected_path, expected_path + "@refs/heads/main"}:
            continue
        if (name not in latest or
                (run["run_number"], run.get("run_attempt", 1), run["id"]) >
                (latest[name]["run_number"], latest[name].get("run_attempt", 1), latest[name]["id"])):
            latest[name] = run
    rows = []
    for name in EXPECTED:
        run = latest.get(name)
        if run is None:
            rows.append({"name": name, "state": "MISSING"})
            continue
        status, conclusion = run["status"], run.get("conclusion")
        if status != "completed":
            state = "RUNNING"
        elif conclusion == "success":
            state = "PASS"
        elif conclusion in {"failure", "timed_out", "action_required", "startup_failure"}:
            state = "FAIL"
        else:
            state = "INCOMPLETE"
        rows.append({"name": name, "state": state, "run_id": run["id"],
                     "workflow_file": GATE_WORKFLOWS[name],
                     "attempt": run.get("run_attempt", 1), "conclusion": conclusion,
                     "url": run["html_url"]})
    states = {row["state"] for row in rows}
    return {"commit": commit, "verdict": "FAIL" if "FAIL" in states else
            "PASS" if states == {"PASS"} else "INCOMPLETE",
            "terminal": not bool(states & {"MISSING", "RUNNING"}),
            "workflows": rows, "acceptance": "NOT RUN"}


def unresolved_workflows(result):
    return [row["name"] + ": " + row["state"] for row in result["workflows"]
            if row["state"] != "PASS"]


def runs_url(repo, commit, page):
    params = urlencode({"head_sha": commit, "event": "push", "branch": "main",
                        "per_page": 100, "page": page})
    return f"https://api.github.com/repos/{repo}/actions/runs?{params}"


def fetch_runs(repo, commit, token):
    headers = {"Authorization": f"Bearer {token}",
               "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28"}
    runs, total, page = [], None, 1
    while total is None or len(runs) < total:
        if page > 100:
            raise ValueError("workflow inventory exceeds bounded pagination")
        request = Request(runs_url(repo, commit, page), headers=headers)
        with urlopen(request, timeout=30) as response:
            payload = json.load(response)
        count = payload["total_count"]
        if type(count) is not int or count < 0:
            raise ValueError("invalid workflow inventory count")
        if total is not None and count != total:
            raise ValueError("workflow inventory changed during pagination")
        total = count
        next_page = payload["workflow_runs"]
        if not isinstance(next_page, list) or (not next_page and len(runs) < total):
            raise ValueError("incomplete workflow inventory")
        runs.extend(next_page)
        page += 1
    if len(runs) != total or len({run["id"] for run in runs}) != total:
        raise ValueError("workflow inventory changed during pagination")
    return runs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--wait-minutes", type=int, default=75)
    args = parser.parse_args()
    commit, repo = os.environ["GITHUB_SHA"], os.environ["GITHUB_REPOSITORY"]
    deadline = time.monotonic() + args.wait_minutes * 60
    args.out.parent.mkdir(parents=True, exist_ok=True)
    while True:
        try:
            result = aggregate(commit, fetch_runs(repo, commit, os.environ["GITHUB_TOKEN"]))
        except (OSError, ValueError, KeyError) as error:
            result = aggregate(commit, [])
            result["api_error"] = str(error)
        result["observed_at"] = datetime.now(timezone.utc).isoformat()
        args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(result["verdict"], {state: sum(row["state"] == state for row in result["workflows"])
                                  for state in ("PASS", "FAIL", "RUNNING", "MISSING", "INCOMPLETE")}, flush=True)
        for detail in unresolved_workflows(result):
            print(detail, flush=True)
        root = Path(__file__).resolve().parents[4]
        absent = absent_gate_workflows(root)
        if absent:
            print(f"{len(absent)} expected gates have no workflow file in this revision", flush=True)
        manual = manual_only_gate_workflows(root)
        if manual:
            print(f"{len(manual)} gates have a workflow file without a main push trigger", flush=True)
        if result["terminal"] or time.monotonic() >= deadline:
            return 0 if result["verdict"] == "PASS" else 1
        time.sleep(60)


if __name__ == "__main__":
    raise SystemExit(main())
