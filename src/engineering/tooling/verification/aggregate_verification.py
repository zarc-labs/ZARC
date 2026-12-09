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

# Branch patterns the trigger interpretation accepts as covering `main`. Anything else
# is reported rather than guessed: a glob this reader does not evaluate must not be
# read as permission.
MAIN_BRANCH_PATTERNS = {"main", "refs/heads/main", "**", "*", "main/**"}


def _scalar(token: str):
    token = token.strip()
    if token.startswith("[") and token.endswith("]"):
        inner = token[1:-1].strip()
        return [_scalar(item) for item in inner.split(",")] if inner else []
    if len(token) >= 2 and token[0] == token[-1] and token[0] in "\"'":
        return token[1:-1]
    return token


def _lines(text: str) -> list:
    result = []
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        content = raw.rstrip()
        stripped = content.lstrip(" ")
        if content[:len(content) - len(stripped)].count("\t"):
            raise ValueError("tab indentation is not interpreted")
        result.append((len(content) - len(stripped), stripped))
    return result


def _parse_block(lines: list, index: int, indent: int):
    """Parse one indented block into a mapping or a sequence of scalars/mappings."""
    if index >= len(lines):
        return None, index
    if lines[index][1].startswith("- "):
        items = []
        while index < len(lines) and lines[index][0] == indent and lines[index][1].startswith("- "):
            text = lines[index][1][2:].strip()
            index += 1
            if ":" in text:
                key, _, rest = text.partition(":")
                entry = {}
                if rest.strip():
                    entry[key.strip()] = _scalar(rest)
                else:
                    value, index = (None, index)
                    if index < len(lines) and lines[index][0] > indent:
                        value, index = _parse_block(lines, index, lines[index][0])
                    entry[key.strip()] = value
                items.append(entry)
            else:
                items.append(_scalar(text))
        return items, index
    mapping = {}
    while index < len(lines) and lines[index][0] == indent:
        key, _, rest = lines[index][1].partition(":")
        key = key.strip().strip("\"'")
        index += 1
        if rest.strip():
            mapping[key] = _scalar(rest)
        elif index < len(lines) and lines[index][0] > indent:
            mapping[key], index = _parse_block(lines, index, lines[index][0])
        else:
            mapping[key] = None
    return mapping, index


def trigger_block(text: str):
    """Interpret the workflow's `on:` section.

    Only the trigger section is parsed; the rest of the file is not. A section this
    reader cannot represent raises instead of degrading into a textual guess.
    """
    lines = _lines(text)
    for position, (indent, content) in enumerate(lines):
        if indent != 0:
            continue
        key, _, rest = content.partition(":")
        if key.strip().strip("\"'") != "on":
            continue
        if rest.strip():
            return _scalar(rest)
        end = position + 1
        while end < len(lines) and lines[end][0] > 0:
            end += 1
        block = lines[position + 1:end]
        if not block:
            return None
        value, consumed = _parse_block(block, 0, block[0][0])
        if consumed != len(block):
            raise ValueError("trigger section could not be interpreted completely")
        return value
    raise ValueError("workflow declares no trigger section")


def push_trigger(trigger):
    """The push configuration, or None when the workflow never runs on a push."""
    if isinstance(trigger, str):
        return {} if trigger == "push" else None
    if isinstance(trigger, list):
        return {} if "push" in trigger else None
    if isinstance(trigger, dict):
        if "push" not in trigger:
            return None
        return trigger["push"] or {}
    raise ValueError("unrecognised trigger section: " + type(trigger).__name__)


def _values(value) -> list:
    if value is None:
        return []
    return list(value) if isinstance(value, list) else [value]


def _covers_main(value) -> bool:
    return any(str(pattern).strip() in MAIN_BRANCH_PATTERNS for pattern in _values(value))


def push_state(path: Path) -> dict:
    """Classify whether the workflow's push trigger can produce a main-branch result."""
    if not path.exists():
        return {"state": "NO_WORKFLOW_FILE"}
    try:
        push = push_trigger(trigger_block(path.read_text(encoding="utf-8")))
    except (OSError, ValueError) as error:
        return {"state": "UNINTERPRETABLE_TRIGGER", "detail": str(error)}
    if push is None:
        return {"state": "NO_PUSH_TRIGGER"}
    branches = push.get("branches")
    ignored = push.get("branches-ignore")
    allowed = True if branches is None else _covers_main(branches)
    if ignored is not None and _covers_main(ignored):
        allowed = False
    return {"state": "MAIN_PUSH" if allowed else "BRANCHES_EXCLUDE_MAIN",
            "branches": branches, "branches_ignore": ignored,
            "path_filtered": push.get("paths") is not None,
            "paths": push.get("paths")}


def gate_states(root) -> dict:
    directory = Path(root) / ".github" / "workflows"
    return {name: push_state(directory / filename) for name, filename in GATE_WORKFLOWS.items()}


def absent_gate_workflows(root) -> list:
    """Gates whose defining workflow file is not in this revision's tree."""
    return sorted(name for name, state in gate_states(root).items()
                  if state["state"] == "NO_WORKFLOW_FILE")


def manual_only_gate_workflows(root) -> list:
    """Gates with a workflow file that cannot produce a main-branch push result."""
    return sorted(name for name, state in gate_states(root).items()
                  if state["state"] not in {"NO_WORKFLOW_FILE", "MAIN_PUSH"})


def unattainable_gates(root) -> list:
    """Gates for which no main-branch push result can ever exist at this revision."""
    return absent_gate_workflows(root) + manual_only_gate_workflows(root)


def run_workflow_file(run) -> str:
    """The workflow file a run belongs to, from its API `path` identity."""
    path = run.get("path") or ""
    return path.split("@", 1)[0].rsplit("/", 1)[-1]


def aggregate(commit, runs):
    """Select the latest main-push attempt per workflow file identity for one commit."""
    expected_files = set(GATE_WORKFLOWS.values())
    latest = {}
    for run in runs:
        if (run.get("head_sha") != commit or run.get("event") != "push"
                or run.get("head_branch") != "main"):
            continue
        filename = run_workflow_file(run)
        if filename not in expected_files:
            continue
        ordering = (run.get("run_number", 0), run.get("run_attempt", 1), run.get("id", 0))
        if filename not in latest or ordering > latest[filename][0]:
            latest[filename] = (ordering, run)
    rows = []
    for name in EXPECTED:
        filename = GATE_WORKFLOWS[name]
        if filename not in latest:
            rows.append({"name": name, "state": "MISSING"})
            continue
        run = latest[filename][1]
        status, conclusion = run["status"], run.get("conclusion")
        if status != "completed":
            state = "RUNNING"
        elif conclusion == "success":
            state = "PASS"
        elif conclusion in {"failure", "timed_out", "action_required", "startup_failure"}:
            state = "FAIL"
        else:
            state = "INCOMPLETE"
        rows.append({"name": name, "state": state, "workflow_file": filename,
                     "run_id": run["id"], "attempt": run.get("run_attempt", 1),
                     "conclusion": conclusion, "url": run["html_url"]})
    states = {row["state"] for row in rows}
    return {"commit": commit, "verdict": "FAIL" if "FAIL" in states else
            "PASS" if states == {"PASS"} else "INCOMPLETE",
            "terminal": not bool(states & {"MISSING", "RUNNING"}),
            "selection": "latest main-push attempt per workflow file identity",
            "workflows": rows, "acceptance": "NOT RUN"}


def unresolved_workflows(result):
    return [row["name"] + ": " + row["state"] for row in result["workflows"]
            if row["state"] != "PASS"]


def runs_url(repo, commit, page):
    """One page parameter per request; repeating it makes the server choose one."""
    return ("https://api.github.com/repos/" + repo + "/actions/runs?" + urlencode(
        {"head_sha": commit, "event": "push", "branch": "main",
         "per_page": 100, "page": page}))


def fetch_runs(repo, commit, token):
    headers = {"Authorization": f"Bearer {token}",
               "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28"}
    runs = []
    total = None
    page = 1
    while total is None or len(runs) < total:
        if page > 100:
            raise ValueError("workflow inventory exceeds bounded pagination")
        request = Request(runs_url(repo, commit, page), headers=headers)
        with urlopen(request, timeout=30) as response:
            payload = json.load(response)
        if total is None:
            total = payload["total_count"]
        next_page = payload["workflow_runs"]
        if not next_page:
            raise ValueError("incomplete workflow inventory")
        runs.extend(next_page)
        page += 1
    if len(runs) != total or len({run["id"] for run in runs}) != total:
        raise ValueError("workflow inventory changed during pagination")
    return runs


def observe(out: Path, result: dict) -> None:
    """Write the latest snapshot and append the observation to an append-only history."""
    payload = json.dumps(result, indent=2, sort_keys=True) + "\n"
    out.write_text(payload, encoding="utf-8")
    with out.with_name(out.name + ".history.jsonl").open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(result, sort_keys=True) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--wait-minutes", type=int, default=75)
    args = parser.parse_args()
    if not 1 <= args.wait_minutes <= 1440:
        parser.error("--wait-minutes must be between 1 and 1440")
    commit, repo = os.environ["GITHUB_SHA"], os.environ["GITHUB_REPOSITORY"]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    states = gate_states(Path(__file__).resolve().parents[4])
    unattainable = sorted(name for name, state in states.items() if state["state"] != "MAIN_PUSH")
    if unattainable:
        # No amount of polling produces a result for a gate that cannot run here.
        for name in unattainable:
            print(name + ": " + states[name]["state"], flush=True)
        result = {"commit": commit, "verdict": "FAIL", "terminal": True,
                  "acceptance": "NOT RUN",
                  "unattainable_gates": {name: states[name] for name in unattainable},
                  "workflows": [{"name": name, "state": "MISSING"} for name in EXPECTED],
                  "observed_at": datetime.now(timezone.utc).isoformat()}
        observe(args.out, result)
        print(f"{len(unattainable)} expected gates cannot produce a main-branch result at this "
              "revision; polling stopped.", flush=True)
        return 1
    deadline = time.monotonic() + args.wait_minutes * 60
    while True:
        try:
            result = aggregate(commit, fetch_runs(repo, commit, os.environ["GITHUB_TOKEN"]))
        except (OSError, ValueError, KeyError) as error:
            result = aggregate(commit, [])
            result["api_error"] = str(error)
        result["observed_at"] = datetime.now(timezone.utc).isoformat()
        observe(args.out, result)
        print(result["verdict"], {state: sum(row["state"] == state for row in result["workflows"])
                                  for state in ("PASS", "FAIL", "RUNNING", "MISSING", "INCOMPLETE")},
              flush=True)
        for detail in unresolved_workflows(result):
            print(detail, flush=True)
        if result["terminal"] or time.monotonic() >= deadline:
            return 0 if result["verdict"] == "PASS" else 1
        time.sleep(60)


if __name__ == "__main__":
    raise SystemExit(main())
