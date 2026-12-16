"""Record the development workflow verdict for one exact main revision."""
# SPDX-License-Identifier: Apache-2.0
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


def workflow_push_state(path):
    """Check the repository's deliberately narrow unconditional-main trigger policy.

    This is not a general YAML interpreter. Unsupported syntax or any push
    filter besides literal main is refused rather than guessed. The mandatory
    gate must run on every main push, not merely on some matching file changes.
    """
    path = Path(path)
    if not path.is_file():
        return "NO_WORKFLOW_FILE"
    lines = path.read_text(encoding="utf-8").splitlines()
    on_key = re.compile(r"""^(?:on|'on'|"on"):\s*(.*?)\s*$""")
    headers = [(i, match.group(1)) for i, line in enumerate(lines)
               if (match := on_key.fullmatch(line))]
    if len(headers) != 1:
        return "UNSUPPORTED_TRIGGER"
    begin, inline = headers[0]
    block = []
    for line in lines[begin+1:]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line[0].isspace():
            break
        if "\t" in line[:len(line)-len(line.lstrip())]:
            return "UNSUPPORTED_TRIGGER"
        block.append(line.rstrip())
    if inline:
        if block:
            return "UNSUPPORTED_TRIGGER"
        if re.fullmatch(r"[a-z_]+", inline):
            events = [inline]
        elif re.fullmatch(r"\[\s*[a-z_]+(?:\s*,\s*[a-z_]+)*\s*\]", inline):
            events = [v.strip() for v in inline[1:-1].split(",")]
        else:
            return "UNSUPPORTED_TRIGGER"
        if len(set(events)) != len(events):
            return "UNSUPPORTED_TRIGGER"
        return "MAIN_PUSH" if "push" in events else "NO_PUSH_TRIGGER"
    events = {}
    current = None
    for line in block:
        event = re.fullmatch(r"  ([a-z_]+):\s*(.*)", line)
        if event:
            current, value = event.groups()
            if current in events:
                return "UNSUPPORTED_TRIGGER"
            events[current] = (value, [])
        elif current is not None and line.startswith("    "):
            events[current][1].append(line)
        else:
            return "UNSUPPORTED_TRIGGER"
    if "push" not in events:
        return "NO_PUSH_TRIGGER"
    value, options = events["push"]
    if value not in {"", "{}"} or (value and options):
        return "UNSUPPORTED_TRIGGER"
    if not options:
        return "MAIN_PUSH"
    literal = r"""(?:main|'main'|"main")"""
    if len(options) == 1 and re.fullmatch(r"    branches:\s*\[\s*" + literal + r"\s*\]", options[0]):
        return "MAIN_PUSH"
    if (len(options) == 2 and options[0] == "    branches:"
            and re.fullmatch(r"      -\s+" + literal, options[1])):
        return "MAIN_PUSH"
    return "MAIN_PUSH_NOT_ESTABLISHED"



CONSOLIDATED_NAME = "Consolidated main verification"
CONSOLIDATED_FILE = "main-verification.yml"
VERDICT_JOB_NAME = "Required consolidated verification verdict"
MANUAL_ONLY_WORKFLOWS = {
    "publish-engineering-portal.yml", "verify-free-quota-gate.yml",
    "verify-hosting-capacity.yml", "verify-outreach-review.yml",
    "verify-physical-readiness-inventory.yml", "verify-profiling-capture-integration.yml",
}


def _trigger_block(source):
    headers = list(re.finditer(r"^on:[^\n]*(?:\n[ \t][^\n]*)*", source, re.MULTILINE))
    if len(headers) != 1:
        raise ValueError("unsupported workflow event layout")
    return headers[0].group(0)


def _job_blocks(source):
    """Recognize the repository's narrow, explicit job layout."""
    lines = source.splitlines()
    headers = [i for i, line in enumerate(lines) if line == "jobs:"]
    if len(headers) != 1:
        raise ValueError("unsupported workflow jobs layout")
    jobs = {}
    current = None
    for line in lines[headers[0] + 1:]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line[0].isspace():
            break
        match = re.fullmatch(r"  ([A-Za-z0-9_-]+):", line)
        if match:
            current = match[1]
            if current in jobs:
                raise ValueError("duplicate workflow job")
            jobs[current] = []
        elif current is None or not line.startswith("    "):
            raise ValueError("unsupported workflow jobs layout")
        else:
            jobs[current].append(line)
    if not jobs:
        raise ValueError("empty workflow jobs")
    return jobs


def _calls(jobs):
    result = {}
    for job, lines in jobs.items():
        uses = [line for line in lines if line.startswith("    uses:")]
        if not uses:
            continue
        match = re.fullmatch(r"    uses: \./\.github/workflows/([A-Za-z0-9_.-]+\.ya?ml)", uses[0])
        if (len(uses) != 1 or match is None
                or any(line.startswith(("    if:", "    needs:")) for line in lines)):
            raise ValueError("unsupported or conditional reusable workflow call")
        result[job] = match[1]
    return result


def consolidated_gate_inventory(root):
    """Verify all original jobs are reachable from one unconditional main caller.

    This is a static policy check, not an execution result or general YAML parser.
    The original five small manual entry points select jobs in one shared workflow.
    """
    directory = Path(root) / ".github" / "workflows"
    sources = {p.name: p.read_text(encoding="utf-8")
               for p in directory.iterdir() if p.suffix in {".yml", ".yaml"}}
    if CONSOLIDATED_FILE not in sources or not MANUAL_ONLY_WORKFLOWS <= sources.keys():
        raise ValueError("incomplete consolidated workflow inventory")
    # The consolidated caller must fire unconditionally on every main push. A
    # pull_request trigger scoped to main is permitted alongside it so the
    # combined tree is evaluated before main integration; no other events.
    if _trigger_block(sources[CONSOLIDATED_FILE]) not in (
            "on:\n  push:\n    branches: [main]\n  workflow_dispatch:",
            "on:\n  push:\n    branches: [main]\n"
            "  pull_request:\n    branches: [main]\n"
            "  workflow_dispatch:"):
        raise ValueError("consolidated main trigger is not unconditional")
    for filename, text in sources.items():
        if filename == CONSOLIDATED_FILE:
            continue
        trigger = _trigger_block(text)
        if re.search(r"\b(?:push|pull_request|pull_request_target|schedule|workflow_run|repository_dispatch)\b", trigger):
            raise ValueError("additional automatic workflow: " + filename)
        if not re.search(r"\bworkflow_dispatch\b", trigger):
            raise ValueError("manual entry point unavailable: " + filename)
        if filename not in MANUAL_ONLY_WORKFLOWS and not re.search(r"\bworkflow_call\b", trigger):
            raise ValueError("reusable entry point unavailable: " + filename)
    seen = set()
    def visit(filename):
        if filename in seen or filename not in sources or filename in MANUAL_ONLY_WORKFLOWS:
            raise ValueError("duplicate, missing or manual-only call: " + filename)
        seen.add(filename)
        for child in _calls(_job_blocks(sources[filename])).values():
            visit(child)
    visit(CONSOLIDATED_FILE)
    if seen != set(sources) - MANUAL_ONLY_WORKFLOWS or len(seen) - 1 > 50:
        raise ValueError("incomplete or oversized reusable workflow graph")
    if not set(GATE_WORKFLOWS.values()) <= seen:
        raise ValueError("mandatory gate missing from consolidated graph")
    jobs = _job_blocks(sources[CONSOLIDATED_FILE])
    calls = _calls(jobs)
    verdict = jobs.get("required-verdict", [])
    dependencies = [line.strip()[2:] for line in verdict if line.startswith("      - ")
                    and re.fullmatch(r"      - [A-Za-z0-9_-]+", line)]
    if (set(jobs) != set(calls) | {"required-verdict"}
            or len(dependencies) != len(calls) or set(dependencies) != set(calls)
            or "    name: " + VERDICT_JOB_NAME not in verdict
            or "    if: always()" not in verdict
            or "      CALL_RESULTS: " + "$" + "{{ toJSON(needs) }}" not in verdict
            or not any("if len(results) != " + str(len(calls)) + ":" in line for line in verdict)
            or not any('if result.get("result") != "success"' in line for line in verdict)):
        raise ValueError("required consolidated verdict does not cover every call")
    if "      selection: all" not in jobs.get("verify-offline-review-gates", []):
        raise ValueError("offline gate group must select all checks")
    grouped_jobs = _job_blocks(sources["verify-offline-review-gates.yml"])
    for filename in MANUAL_ONLY_WORKFLOWS - {"publish-engineering-portal.yml"}:
        selected = filename.removesuffix(".yml")
        wrapper_jobs = _job_blocks(sources[filename])
        if list(_calls(wrapper_jobs).values()) != ["verify-offline-review-gates.yml"]:
            raise ValueError("invalid manual gate wrapper: " + filename)
        if (not any("      selection: " + selected in lines for lines in wrapper_jobs.values())
                or "    if: inputs.selection == 'all' || inputs.selection == '" + selected + "'" not in grouped_jobs.get(selected, [])):
            raise ValueError("missing grouped gate: " + filename)
    return seen - {CONSOLIDATED_FILE}


def latest_consolidated_run(commit, runs):
    expected_path = ".github/workflows/" + CONSOLIDATED_FILE
    candidates = [run for run in runs
                  if run.get("head_sha") == commit and run.get("event") == "push"
                  and run.get("head_branch") == "main" and run.get("name") == CONSOLIDATED_NAME
                  and run.get("path") in {expected_path, expected_path + "@refs/heads/main"}]
    return max(candidates, key=lambda run: (run["run_number"], run.get("run_attempt", 1), run["id"]),
               default=None)


def aggregate_consolidated(commit, runs, jobs, coverage):
    """Use one exact-main run only after its required verdict job actually passes."""
    run = latest_consolidated_run(commit, runs)
    complete_coverage = set(GATE_WORKFLOWS.values()) <= set(coverage)
    state = "MISSING" if run is None else "RUNNING"
    overall = "INCOMPLETE"
    verdict_job = None
    if run is not None and run.get("status") == "completed":
        state = "INCOMPLETE"
        if run.get("conclusion") in {"failure", "timed_out", "action_required", "startup_failure"}:
            overall = "FAIL"
        elif run.get("conclusion") == "success" and complete_coverage:
            matching = [job for job in jobs if job.get("name") == VERDICT_JOB_NAME
                        and job.get("run_id") == run["id"]
                        and job.get("run_attempt") == run.get("run_attempt", 1)
                        and job.get("head_sha") == commit]
            if (len(matching) == 1 and matching[0].get("status") == "completed"
                    and matching[0].get("conclusion") == "success"):
                verdict_job = matching[0]["id"]
                state = overall = "PASS"
    rows = []
    for name in EXPECTED:
        row = {"name": name, "state": state}
        if run is not None:
            row.update(run_id=run["id"], workflow_file=GATE_WORKFLOWS[name],
                       attempt=run.get("run_attempt", 1), conclusion=run.get("conclusion"),
                       url=run["html_url"], evidence_scope="consolidated required-call verdict")
        rows.append(row)
    result = {"commit": commit, "verdict": overall,
              "terminal": state not in {"MISSING", "RUNNING"}, "workflows": rows,
              "acceptance": "NOT RUN"}
    if run is not None:
        result["consolidated_run"] = {"id": run["id"], "attempt": run.get("run_attempt", 1),
                                     "conclusion": run.get("conclusion"), "url": run["html_url"],
                                     "required_verdict_job_id": verdict_job}
    return result


def push_triggered_gate_workflows(root):
    """Gates proven to run on every main push under the controlled trigger policy."""
    directory = Path(root) / ".github" / "workflows"
    if (directory / CONSOLIDATED_FILE).is_file():
        coverage = consolidated_gate_inventory(root)
        return sorted(name for name, filename in GATE_WORKFLOWS.items() if filename in coverage)
    return sorted(name for name, filename in GATE_WORKFLOWS.items()
                  if workflow_push_state(directory / filename) == "MAIN_PUSH")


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


def _fetch_inventory(url_for_page, token, collection, label):
    headers = {"Authorization": f"Bearer {token}",
               "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28"}
    rows, total, page = [], None, 1
    while total is None or len(rows) < total:
        if page > 100:
            raise ValueError(label + " inventory exceeds bounded pagination")
        request = Request(url_for_page(page), headers=headers)
        with urlopen(request, timeout=30) as response:
            payload = json.load(response)
        count = payload["total_count"]
        if type(count) is not int or count < 0:
            raise ValueError("invalid " + label + " inventory count")
        if total is not None and count != total:
            raise ValueError(label + " inventory changed during pagination")
        total = count
        next_page = payload[collection]
        if not isinstance(next_page, list) or (not next_page and len(rows) < total):
            raise ValueError("incomplete " + label + " inventory")
        rows.extend(next_page)
        page += 1
    if len(rows) != total or len({row["id"] for row in rows}) != total:
        raise ValueError(label + " inventory changed during pagination")
    return rows


def fetch_runs(repo, commit, token):
    return _fetch_inventory(lambda page: runs_url(repo, commit, page), token,
                            "workflow_runs", "workflow")


def fetch_run_jobs(repo, run, token):
    run_id, attempt = run["id"], run.get("run_attempt", 1)
    if type(run_id) is not int or run_id < 1 or type(attempt) is not int or attempt < 1:
        raise ValueError("invalid consolidated run identity")
    base = f"https://api.github.com/repos/{repo}/actions/runs/{run_id}/attempts/{attempt}/jobs"
    return _fetch_inventory(lambda page: base + "?" + urlencode({"per_page": 100, "page": page}),
                            token, "jobs", "job")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--wait-minutes", type=int, default=75)
    args = parser.parse_args()
    commit, repo = os.environ["GITHUB_SHA"], os.environ["GITHUB_REPOSITORY"]
    deadline = time.monotonic() + args.wait_minutes * 60
    args.out.parent.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parents[4]
    directory = root / ".github" / "workflows"
    consolidated = (directory / CONSOLIDATED_FILE).is_file()
    coverage = set()
    if consolidated:
        try:
            coverage = consolidated_gate_inventory(root)
            blockers = {}
        except (OSError, ValueError, KeyError) as error:
            blockers = {CONSOLIDATED_NAME: str(error)}
    else:
        blockers = {name: state for name, filename in GATE_WORKFLOWS.items()
                    if (state := workflow_push_state(directory / filename)) != "MAIN_PUSH"}
    while True:
        try:
            token = os.environ["GITHUB_TOKEN"]
            runs = fetch_runs(repo, commit, token)
            if consolidated:
                run = latest_consolidated_run(commit, runs)
                jobs = (fetch_run_jobs(repo, run, token) if run is not None
                        and run.get("status") == "completed" and run.get("conclusion") == "success" else [])
                result = aggregate_consolidated(commit, runs, jobs, coverage)
            else:
                result = aggregate(commit, runs)
        except (OSError, ValueError, KeyError) as error:
            result = aggregate_consolidated(commit, [], [], coverage) if consolidated else aggregate(commit, [])
            result["api_error"] = str(error)
        if blockers:
            result["trigger_policy_blockers"] = blockers
            result["verdict"] = "FAIL" if result["verdict"] == "FAIL" else "INCOMPLETE"
            result["terminal"] = True
        result["observed_at"] = datetime.now(timezone.utc).isoformat()
        args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(result["verdict"], {state: sum(row["state"] == state for row in result["workflows"])
                                  for state in ("PASS", "FAIL", "RUNNING", "MISSING", "INCOMPLETE")}, flush=True)
        for detail in unresolved_workflows(result):
            print(detail, flush=True)
        for gate, state in sorted(blockers.items()):
            print(gate + ": " + state, flush=True)
        if result["terminal"] or time.monotonic() >= deadline:
            return 0 if result["verdict"] == "PASS" else 1
        time.sleep(60)


if __name__ == "__main__":
    raise SystemExit(main())
