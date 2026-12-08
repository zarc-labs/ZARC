"""Record the development workflow verdict for one exact main revision."""
# SPDX-License-Identifier: MIT
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time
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


def aggregate(commit, runs):
    latest = {}
    for run in runs:
        if (run.get("head_sha") != commit or run.get("event") != "push"
                or run.get("head_branch") != "main" or run.get("name") not in EXPECTED):
            continue
        name = run["name"]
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


def fetch_runs(repo, commit, token):
    params = urlencode({"head_sha": commit, "event": "push", "branch": "main",
                        "per_page": 100, "page": 1})
    request = Request(f"https://api.github.com/repos/{repo}/actions/runs?{params}",
                      headers={"Authorization": f"Bearer {token}",
                               "Accept": "application/vnd.github+json",
                               "X-GitHub-Api-Version": "2022-11-28"})
    response = urlopen(request, timeout=30)
    result = json.load(response)
    runs = list(result["workflow_runs"])
    total = result["total_count"]
    page = 2
    while len(runs) < total:
        if page > 100:
            raise ValueError("workflow inventory exceeds bounded pagination")
        page_request = Request(request.full_url + "&page=" + str(page),
                               headers=dict(request.header_items()))
        response = urlopen(page_request, timeout=30)
        next_page = json.load(response)["workflow_runs"]
        if not next_page:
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
        if result["terminal"] or time.monotonic() >= deadline:
            return 0 if result["verdict"] == "PASS" else 1
        time.sleep(60)


if __name__ == "__main__":
    raise SystemExit(main())
