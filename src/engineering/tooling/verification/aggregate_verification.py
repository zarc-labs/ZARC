"""Record the development workflow verdict for one exact main revision.

This module is the single source of truth for four related things:

* the admitted consolidated gate inventory (`EXPECTED` / `GATE_WORKFLOWS`), which must
  agree with `.github/workflows/main-verification.yml` (`verdict_inventory_findings`);
* the cheap pre-merge subset that a `pre-main` pull request must satisfy
  (`PREMERGE_GATES` / `premerge_selection_findings`);
* which OAIF 2.0.0 contract guards the subset can actually execute, measured in the
  subset's own dependency profile (`premerge_admissibility_findings`);
* whether a candidate revision may be promoted over the history already on `main`
  (`promotion_audit`), which is read-only and refuses rather than promotes.

It never pushes, merges, dispatches or promotes anything.
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
import importlib
import json
import os
import re
import subprocess
import sys
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

# The dispatch-only workflow surface is claim data and lives beside the workflow checker; these
# names stay bound here because this module is the gate that enforces the classification.
from engineering.tooling.verification.verify_workflow_actions import (
    MANUAL_ONLY_WORKFLOWS, OFFLINE_GATE_WRAPPERS)


# The admitted consolidated gate inventory, in the order the gates appear in
# `.github/workflows/main-verification.yml`. Each name is the workflow's own top-level
# `name:` (asserted by tests/test_aggregate_verification.py), so a gate whose display
# name no longer matches its file cannot survive here unnoticed.
#
# Inventory history: this list carried 27 entries while `main-verification.yml` already
# admitted 47 (audit M-05). The 20 entries were the gates that joined the consolidated
# call graph but were never recorded here, which let the aggregate tool report complete
# coverage for an inventory it had never heard of. `verdict_inventory_findings` now
# derives the workflow's admitted set from the file itself and refuses any difference,
# so the class cannot return.
EXPECTED = (
    "Native C and C++ review",
    "Prepare implementation register",
    "Prepare independent architecture review inputs",
    "Record requirement execution evidence",
    "ZARC Smoke Test",
    "Check repository terminology",
    "Verify architecture package",
    "Verify ARM64 CPU-only installed native candidate",
    "Verify assessment evidence pins",
    "Verify isolated native CANopen",
    "Verify isolated native CAN XL",
    "Verify architecture clause review inventory",
    "Verify independent synthetic diagnostic decoding",
    "Verify distribution packaging boundary",
    "Verify engineering services",
    "Verify environmental acquisition candidate",
    "Verify isolated native FlexRay SIL Kit event path",
    "Verify H1 candidate synthetic rehearsal",
    "Host guest compatibility (issue 911)",
    "Verify isolated native ISOBUS gateway",
    "Verify isolated native ISO-TP",
    "Verify isolated native J1939",
    "Verify local engineering workflow",
    "Verify MDF retained-source metadata",
    "Verify native alpha CAN FD binding",
    "Verify candidate native core",
    "Offline review verification gates",
    "Package layering documentation agreement",
    "Verify priority host and virtual regressions",
    "Verify Renode host evidence tooling",
    "Verify parallel Renode peripherals",
    "Verify Renode virtual prototype",
    "Paired repository structural inventory",
    "Verify requirement semantic review",
    "Verify RK3588 host-only reference candidate",
    "Verify signed records and update validation",
    "Verify portable simulator checks",
    "Verify staged migration independent DBC reader",
    "Studio integrated regression evidence",
    "Verify Studio desktop browser and native journeys",
    "ZARC Studio paired native verification",
    "Verify Studio recording candidates",
    "Verify isolated native TAPRIO",
    "Verify VHL target boot probes",
    "Verify WP04 native ECU peripheral mappings",
    "Verify virtual Zephyr runtime",
    "Verify 3.0.0 requirements",
    "Verify approval vocabulary consistency",
    "Verify isolated Renode SIL Kit clock bridge",
    "Verify integrated virtual vehicle demonstrator",
)

# Each gate is defined by one workflow file in .github/workflows. A gate whose file is
# absent cannot produce an exact-main push result, so the aggregate can never be PASS.
GATE_WORKFLOWS = {
    "Native C and C++ review": "native-review.yml",
    "Prepare implementation register": "prepare-implementation-register.yml",
    "Prepare independent architecture review inputs": "prepare-independent-review.yml",
    "Record requirement execution evidence": "record-requirement-execution.yml",
    "ZARC Smoke Test": "smoke-test.yml",
    "Check repository terminology": "terminology-check.yml",
    "Verify architecture package": "verify-architecture.yml",
    "Verify ARM64 CPU-only installed native candidate": "verify-arm64-installed-candidate.yml",
    "Verify assessment evidence pins": "verify-assessment-pins.yml",
    "Verify isolated native CANopen": "verify-canopen-virtual.yml",
    "Verify isolated native CAN XL": "verify-canxl-virtual.yml",
    "Verify architecture clause review inventory": "verify-clause-review.yml",
    "Verify independent synthetic diagnostic decoding": "verify-diagnostic-independent-decode.yml",
    "Verify distribution packaging boundary": "verify-distribution-packaging.yml",
    "Verify engineering services": "verify-engineering-services.yml",
    "Verify environmental acquisition candidate": "verify-environmental-candidate.yml",
    "Verify isolated native FlexRay SIL Kit event path": "verify-flexray-silkit.yml",
    "Verify H1 candidate synthetic rehearsal": "verify-h1-candidate-rehearsal.yml",
    "Host guest compatibility (issue 911)": "verify-host-guest-compatibility.yml",
    "Verify isolated native ISOBUS gateway": "verify-isobus-virtual.yml",
    "Verify isolated native ISO-TP": "verify-isotp-virtual.yml",
    "Verify isolated native J1939": "verify-j1939-virtual.yml",
    "Verify local engineering workflow": "verify-local-engineering.yml",
    "Verify MDF retained-source metadata": "verify-mdf-source-boundary.yml",
    "Verify native alpha CAN FD binding": "verify-native-binding.yml",
    "Verify candidate native core": "verify-native-core.yml",
    "Offline review verification gates": "verify-offline-review-gates.yml",
    "Package layering documentation agreement": "verify-package-layering.yml",
    "Verify priority host and virtual regressions": "verify-priority-batch.yml",
    "Verify Renode host evidence tooling": "verify-renode-host.yml",
    "Verify parallel Renode peripherals": "verify-renode-peripherals.yml",
    "Verify Renode virtual prototype": "verify-renode.yml",
    "Paired repository structural inventory": "verify-repository-inventory.yml",
    "Verify requirement semantic review": "verify-requirement-review.yml",
    "Verify RK3588 host-only reference candidate": "verify-rk3588-host-reference.yml",
    "Verify signed records and update validation": "verify-signed-records.yml",
    "Verify portable simulator checks": "verify-simulator-readiness.yml",
    "Verify staged migration independent DBC reader": "verify-staged-migration-peer.yml",
    "Studio integrated regression evidence": "verify-studio-integration.yml",
    "Verify Studio desktop browser and native journeys": "verify-studio-journeys.yml",
    "ZARC Studio paired native verification": "verify-studio-paired-native.yml",
    "Verify Studio recording candidates": "verify-studio-recordings.yml",
    "Verify isolated native TAPRIO": "verify-tsn-taprio.yml",
    "Verify VHL target boot probes": "verify-vhl-target-boot.yml",
    "Verify WP04 native ECU peripheral mappings": "verify-wp04-native-ecu.yml",
    "Verify virtual Zephyr runtime": "verify-zephyr-runtime-virtual.yml",
    "Verify 3.0.0 requirements": "verify.yml",
    # The three gates below are not direct calls of `main-verification.yml`. Each is
    # reached through one admitted caller, so the consolidated verdict covers them only
    # transitively; `NESTED_GATE_WORKFLOWS` states the parent and
    # `verdict_inventory_findings` refuses any other arrangement.
    "Verify approval vocabulary consistency": "verify-approval-vocabulary.yml",
    "Verify isolated Renode SIL Kit clock bridge": "verify-synchronized-simulation.yml",
    "Verify integrated virtual vehicle demonstrator": "verify-vehicle-demonstrator.yml",
}

# Gates reached only through another admitted gate, as name -> file.
# `verify-approval-vocabulary.yml` is called by `verify-package-layering.yml`; the Renode
# SIL Kit clock bridge and the integrated virtual vehicle demonstrator are called by
# `verify-studio-journeys.yml`. A nested gate has no direct verdict dependency of its own,
# so its result is only as good as the parent job that invoked it.
NESTED_GATE_WORKFLOWS = {
    "Verify approval vocabulary consistency": "verify-approval-vocabulary.yml",
    "Verify isolated Renode SIL Kit clock bridge": "verify-synchronized-simulation.yml",
    "Verify integrated virtual vehicle demonstrator": "verify-vehicle-demonstrator.yml",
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
VERDICT_JOB_ID = "required-verdict"
# Pre-merge verification subset (audit H-03).
#
# The protected `main` branch only ever receives post-merge pushes, so the consolidated
# verdict is produced after the change it certifies has already landed, and the branch
# that carries the traffic (`pre-main`) was unprotected and carried no check at all.
# `premerge-verification.yml` is the deliberate exception to the estate's
# "one automatic workflow only" trigger policy: it is a minutes-scale subset of the
# consolidated gates that needs no compiler, emulator, container or cross-repo build.
# It is NOT consolidated verification and must never be named as such.
PREMERGE_FILE = "premerge-verification.yml"
PREMERGE_NAME = "Pre-merge verification subset"
PREMERGE_VERDICT_JOB_NAME = "Required pre-merge verification verdict (subset)"
PREMERGE_TARGET_BRANCH = "pre-main"
PREMERGE_VERDICT_JOB_ID = "required-verdict"
# The single source of truth for what runs before merge. Every entry must be a direct
# gate of the consolidated inventory, and `premerge_selection_findings` refuses an empty
# selection, an undocumented gate, or a selected gate that needs a toolchain.
PREMERGE_GATES = (
    "Verify architecture package",
    "Verify architecture clause review inventory",
    "Package layering documentation agreement",
    "Verify requirement semantic review",
)

# A pre-merge eligible gate must need nothing beyond `setup-python`. Anything matching
# this is deferred to the consolidated post-merge run: a provisioned system package, a
# dependency install, a second language toolchain, a container, an emulator or simulator,
# or a runner that is not an Ubuntu host.
#
# The shared provisioning scripts are named here as well as the raw package commands,
# because this screen reads workflow *text*: routing `sudo apt-get install` through
# `.github/scripts/apt-run.sh` (PR #1887) removed the literal token from
# `terminology-check.yml` and `verify.yml` and silently un-heavyed both gates, which
# admits a package-installing gate to the fast path - the exact opposite of what the
# screen is for. Measured 2026-12-30 in run 52697365436, step 20. A carrier script counts
# whether or not the gate also happens to look heavy for another reason today, so the
# classification survives the next refactor instead of depending on one spelling.
HEAVY_GATE_EVIDENCE = re.compile(
    r"apt-get|apt-run\.sh|install-native-host-tools\.sh"
    r"|apt install|pip install|requirements\.txt|setup-node|setup-java|setup-dotnet"
    r"|setup-go|erlang|docker|qemu|cmake|ninja|\bmake\b|\bzig\b|self-hosted"
    r"|runs-on:\s*(?:macos|windows|[a-z0-9-]*arm[a-z0-9-]*)|actions/cache"
    r"|[Rr]enode|SIL Kit|silkit|sil-kit|Zephyr|west build|sdk|EmuSec|virtual-lab",
    re.M)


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


def consolidated_call_jobs(root, filename=CONSOLIDATED_FILE):
    """Every reusable-workflow call of one workflow, as {job id: workflow file}.

    This is the derived inventory. Nothing else in the repository may restate its size.
    """
    source = (Path(root) / ".github" / "workflows" / filename).read_text(encoding="utf-8")
    return _calls(_job_blocks(source))


def _workflow_name(source):
    match = re.search(r"^name:[ \t]*(.+?)[ \t]*$", source, re.M)
    return match.group(1).strip("'\"") if match else None


def _runnable_lines(source):
    """Executed lines only: no comments, no summary prose.

    A gate's scope note may legitimately say "Zephyr is NOT demonstrated"; that is not a
    provisioning dependency. Command lines are what decides whether a gate can run on a
    plain `setup-python` runner.
    """
    for line in source.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or re.match(r"^(-\s+)?(name|id):\b", stripped):
            continue
        if (stripped.startswith("echo") or "GITHUB_STEP_SUMMARY" in stripped
                or stripped.startswith("run: |") or stripped == "run: >"):
            continue
        yield stripped


def heavy_gate_findings(source):
    """Why a workflow cannot run in the pre-merge subset; empty means it can."""
    return sorted({match.group(0) for match in HEAVY_GATE_EVIDENCE.finditer(
        "\n".join(_runnable_lines(source)))})


def verdict_inventory_findings(root):
    """Every way the consolidated verdict disagrees with the recorded gate inventory.

    Ties four things together with one derivation instead of a repeated literal:
    the verdict job's `needs:` list, the workflow's admitted `uses:` set, the recorded
    `GATE_WORKFLOWS` inventory, and the declared pre-merge selection. An empty list means
    they all agree. This is the check `main-verification.yml` re-runs at verdict time, so
    the required context cannot certify an inventory it never validated.
    """
    directory = Path(root) / ".github" / "workflows"
    source = (directory / CONSOLIDATED_FILE).read_text(encoding="utf-8")
    jobs = _job_blocks(source)
    calls = _calls(jobs)
    findings = []
    if set(GATE_WORKFLOWS) != set(EXPECTED):
        findings.append("EXPECTED and GATE_WORKFLOWS describe different gate sets")
    direct = set(GATE_WORKFLOWS.values()) - set(NESTED_GATE_WORKFLOWS.values())
    for name, filename in sorted(GATE_WORKFLOWS.items()):
        if _workflow_name((directory / filename).read_text(encoding="utf-8")) != name:
            findings.append("recorded gate name is not the workflow name: " + filename)
    if set(jobs) != set(calls) | {VERDICT_JOB_ID}:
        findings.append("consolidated jobs are neither a verification call nor the verdict: "
                        + ", ".join(sorted(set(jobs) ^ (set(calls) | {VERDICT_JOB_ID}))))
    verdict = jobs.get(VERDICT_JOB_ID)
    if verdict is None:
        return findings + ["consolidated verdict job is absent"]
    needs = _job_needs(verdict)
    if len(needs) != len(calls) or set(needs) != set(calls):
        findings.append("verdict needs %d jobs, admitted calls are %d: %s"
                        % (len(needs), len(calls),
                           ", ".join(sorted(set(needs) ^ set(calls)))))
    admitted = {calls[job] for job in needs if job in calls}
    if admitted != direct:
        findings.append("admitted uses differ from the recorded inventory: "
                        + ", ".join(sorted(admitted ^ direct)))
    # The completeness test must be derived, not restated: a numeric inventory size in the
    # verdict body is exactly the desync this replaces (audit H-04).
    body = "\n".join(verdict)
    if re.search(r"len\(results\)\s*!=\s*\d+", body):
        findings.append("verdict restates a numeric gate count instead of deriving it")
    for marker in ("consolidated_call_jobs", "verdict_inventory_findings",
                   '!= "success"', "if: always()"):
        if marker not in body:
            findings.append("verdict no longer performs " + marker)
    if _workflow_name(source) != CONSOLIDATED_NAME:
        findings.append("consolidated workflow name is not " + CONSOLIDATED_NAME)
    for name in PREMERGE_GATES:
        if name not in GATE_WORKFLOWS:
            findings.append("pre-merge selection names an undeclared gate: " + name)
    return findings


def _job_needs(lines):
    return [line.strip()[2:] for line in lines
            if re.fullmatch(r"      - [A-Za-z0-9_-]+", line)]


# Budget for the pre-merge subset. `heavy_gate_findings` only screens for provisioning
# dependencies; it cannot measure runtime, so the declared job timeouts are the enforced
# bound. A gate chain that would cost more than one of these limits does not belong in the
# subset: the point of the pre-merge gate is that it is cheap enough to run on every pull
# request, unlike the consolidated run.
PREMERGE_MAX_GATE_TIMEOUT = 30
PREMERGE_MAX_TOTAL_TIMEOUT = 60


def _declared_timeout(source):
    """Sum of the declared job timeouts of one workflow, in minutes."""
    return sum(int(match.group(1)) for match in
               re.finditer(r"^    timeout-minutes:\s*(\d+)\s*$", source, re.M))


def gate_timeout(root, filename, seen=None):
    """Declared timeout of a gate including the gates it calls, and the chain description."""
    seen = set() if seen is None else seen
    if filename in seen:
        return 0, []
    seen.add(filename)
    source = (Path(root) / ".github" / "workflows" / filename).read_text(encoding="utf-8")
    total = _declared_timeout(source)
    chain = []
    for child in sorted(set(_calls(_job_blocks(source)).values())):
        child_total, child_chain = gate_timeout(root, child, seen)
        total += child_total
        chain.append("%s +%d" % (child, child_total))
    return total, chain


def premerge_budget(root):
    """Measured pre-merge cost: per-gate-chain minutes and the total, plus the longest chain."""
    total, per_gate = 0, {}
    for filename in sorted(set(consolidated_call_jobs(root, PREMERGE_FILE).values())):
        minutes, chain = gate_timeout(root, filename)
        per_gate[filename] = {"minutes": minutes, "calls": chain}
        total += minutes
    return {"total_minutes": total, "longest_chain_minutes": max(
                (entry["minutes"] for entry in per_gate.values()), default=0),
            "per_gate": per_gate}


def premerge_selection_findings(root):
    """Every way the pre-merge workflow departs from the policy it must satisfy.

    An empty list means the selection is non-empty, drawn only from admitted consolidated
    gates, runnable with `setup-python` alone, scoped to the branch that carries traffic,
    and incapable of being mistaken for the consolidated verdict.
    """
    directory = Path(root) / ".github" / "workflows"
    path = directory / PREMERGE_FILE
    if not path.is_file():
        return ["pre-merge workflow is absent: " + PREMERGE_FILE]
    source = path.read_text(encoding="utf-8")
    findings = []
    if _workflow_name(source) != PREMERGE_NAME:
        findings.append("pre-merge workflow must be named " + PREMERGE_NAME)
    trigger = _trigger_block(source)
    if "pull_request" not in trigger:
        findings.append("pre-merge workflow has no pull_request trigger")
    if PREMERGE_TARGET_BRANCH not in trigger:
        findings.append("pre-merge workflow must target " + PREMERGE_TARGET_BRANCH)
    if "workflow_dispatch" not in trigger:
        findings.append("pre-merge workflow lost its manual entry point")
    for unwanted in ("workflow_call", "push:", "schedule", "workflow_run", "repository_dispatch"):
        if unwanted in trigger:
            findings.append("pre-merge workflow declares " + unwanted)
    if re.search(r"^\s*paths(-ignore)?:", trigger, re.M):
        findings.append("pre-merge workflow filters paths, so a change outside the filter "
                        "is merged with no check at all")
    if re.search(r"^\s*cancel-in-progress:\s*true\s*$", source, re.M):
        findings.append("pre-merge workflow discards an in-flight verdict")
    if "concurrency:" in source and not re.search(
            r"^\s*cancel-in-progress:\s*false\s*$", source, re.M):
        findings.append("pre-merge concurrency block does not state cancel-in-progress: false")
    if not PREMERGE_GATES:
        findings.append("pre-merge gate selection is empty")
    calls = consolidated_call_jobs(root, PREMERGE_FILE)
    expected = [GATE_WORKFLOWS[name] for name in PREMERGE_GATES if name in GATE_WORKFLOWS]
    if sorted(calls.values()) != sorted(expected):
        findings.append("pre-merge calls %s, selection declares %s"
                        % (sorted(set(calls.values())), sorted(set(expected))))
    for job, filename in sorted(calls.items()):
        gate_source = (directory / filename).read_text(encoding="utf-8")
        heavy = heavy_gate_findings(gate_source)
        if heavy:
            findings.append("pre-merge gate needs provisioning: %s (%s)" % (filename, ", ".join(heavy)))
        if "workflow_call" not in _trigger_block(gate_source):
            findings.append("pre-merge gate is not callable: " + filename)
        minutes, _ = gate_timeout(root, filename)
        if minutes > PREMERGE_MAX_GATE_TIMEOUT:
            findings.append("pre-merge gate chain costs %d declared minutes, above the %d "
                            "minute limit: %s" % (minutes, PREMERGE_MAX_GATE_TIMEOUT, filename))
    budget = premerge_budget(root)
    if budget["total_minutes"] > PREMERGE_MAX_TOTAL_TIMEOUT:
        findings.append("pre-merge subset costs %d declared minutes, above the %d minute budget"
                        % (budget["total_minutes"], PREMERGE_MAX_TOTAL_TIMEOUT))
    jobs = _job_blocks(source)
    verdict = jobs.get(PREMERGE_VERDICT_JOB_ID)
    if verdict is None:
        return findings + ["pre-merge verdict job is absent"]
    if "    name: " + PREMERGE_VERDICT_JOB_NAME not in verdict:
        findings.append("pre-merge verdict must be named " + PREMERGE_VERDICT_JOB_NAME)
    if PREMERGE_VERDICT_JOB_NAME == VERDICT_JOB_NAME:
        findings.append("pre-merge verdict impersonates the consolidated context")
    if "    if: always()" not in verdict:
        findings.append("pre-merge verdict is not reached when a gate fails")
    needs = _job_needs(verdict)
    if len(needs) != len(calls) or set(needs) != set(calls):
        findings.append("pre-merge verdict needs %s, calls are %s"
                        % (sorted(needs), sorted(calls)))
    if "!= \"success\"" not in "\n".join(verdict):
        findings.append("pre-merge verdict does not require success")
    if "NOT RUN" not in "\n".join(verdict):
        findings.append("pre-merge verdict omits its NOT RUN scope disclaimer")
    return findings


# ---------------------------------------------------------------------------
# Which OAIF 2.0.0 contract guards the fast path may carry (residuals M34, M36).
#
# `heavy_gate_findings` decides pre-merge admissibility from workflow text, and the OAIF 2.0.0
# suites defeat it: the dependency is a Python import three frames below the test, so the workflow
# says only `python3 -m unittest`. Measured at `8d48d99d`, run `50493444446`: `candidate_pin` took
# 11 s and passed, `canonical_anchors` failed inside one second with
# `SourceToolUnavailable: tool-unavailable: pyyaml is not installed`, and the eight later steps were
# cancelled without ever running. A text predicate cannot derive the partition either way:
# `source_rules` mentions pyyaml fifteen times and passes (it skips those cases with NOT_RUN), while
# `contract_surface` never names it and fails 36 cases. So the partition is established by execution,
# in a child interpreter whose import system has PyYAML withdrawn - the profile the fast path actually
# runs in, whatever image it happens to be using.
# ---------------------------------------------------------------------------

OAIF200_SUITE_DIR = "tests"
OAIF200_SUITE_GLOB = "test_oaif200_*.py"
# A glob that returns nothing is a broken predicate, not a clean answer. Ten suites were present at
# `7223e889`; the 5.0.0 consolidation retired eight of them together with the era packages they
# graded (`oaif_candidate/`, `oaif4/`, `oaif2/`, `oaif_consumer/`), so the floor is the surviving
# population -- the vendored binding catalog and the dated token-adjudication regressions -- and it
# is a floor, so the guard still refuses an empty scan and still notices a suite that disappears.
OAIF200_MIN_SUITES = 2
BLOCKED_IMPORTS = ("yaml",)
PROBE_TIMEOUT_SECONDS = 1800
OAIF200_STEP_RE = re.compile(r"tests\.test_oaif200_[a-z0-9_]+")
# Not `__name__`: this module is routinely run as -m, where `__name__` is "__main__" and a child
# built from it re-runs the parent's dispatcher instead of the probe.
MODULE_DOTTED = "engineering.tooling.verification.aggregate_verification"


def block_declared_imports():
    """Make every module in BLOCKED_IMPORTS unimportable in this interpreter.

    Used only in a child process. An in-process blocker cannot be undone without leaving the module
    cached in `sys.modules`, which would let a later test see a half-blocked interpreter.
    """
    blocked = tuple(BLOCKED_IMPORTS)

    class _Withdrawn:
        def find_spec(self, fullname, path=None, target=None):
            if fullname in blocked or fullname.startswith(tuple(n + "." for n in blocked)):
                raise ImportError("fast-path profile: %s is not installed" % fullname)
            return None

    sys.meta_path.insert(0, _Withdrawn())


def probe_suite(module, timeout=PROBE_TIMEOUT_SECONDS):
    """Run one suite in a child interpreter with the declared imports withdrawn.

    Returns `(returncode, first_line_of_verdict, detail)`. `failfast` keeps a suite that cannot run
    here cheap - the runner killed `canonical_anchors` in under a second for the same reason - and
    cannot change the outcome for a suite that passes. A suite that collects no tests is a failed
    measurement rather than a pass: `yaml_refusals` raises in `setUpClass` and reports `Ran 0 tests`.
    """
    command = [sys.executable, "-m", MODULE_DOTTED, "probe-one", module]
    try:
        proc = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return 124, "probe-timeout", "no verdict within %d s" % timeout
    output = (proc.stdout or "") + (proc.stderr or "")
    verdict = next((line for line in output.splitlines() if line.startswith("PROBE ")), "")
    return proc.returncode, verdict or "PROBE invalid: no verdict line", output


def probe_one(module):
    """Child entry point: withdraw the declared imports, then run one suite and report a verdict line.

    Exit 0 means the suite passes in the fast path's dependency profile. The block is verified rather
    than assumed, and the test count is reported so a vacuous run cannot read as admissible.
    """
    block_declared_imports()
    try:
        importlib.import_module(BLOCKED_IMPORTS[0])
    except ImportError:
        pass
    else:
        print("PROBE invalid: %s imported despite the block" % BLOCKED_IMPORTS[0])
        return 2
    result = unittest.TextTestRunner(verbosity=1, failfast=True).run(
        unittest.defaultTestLoader.loadTestsFromNames([module]))
    if result.testsRun == 0:
        print("PROBE invalid: %s collected no tests" % module)
        return 2
    print("PROBE %s tests=%d failures=%d errors=%d skipped=%d"
          % (module, result.testsRun, len(result.failures), len(result.errors),
             len(result.skipped)))
    return 0 if result.wasSuccessful() else 1


def oaif200_suites(root="."):
    """Every OAIF 2.0.0 contract suite in the tree, as dotted unittest module names.

    The denominator is the tree itself, not the generated command map and not a list kept in a test:
    a map is only as current as its last regeneration, and this module's own history is that the
    artifact describing coverage was the thing that had drifted.
    """
    paths = sorted((Path(root) / OAIF200_SUITE_DIR).glob(OAIF200_SUITE_GLOB))
    suites = {"%s.%s" % (OAIF200_SUITE_DIR, path.stem) for path in paths}
    if len(suites) < OAIF200_MIN_SUITES:
        raise ValueError("only %d OAIF 2.0.0 contract suites in the tree, fewer than the %d the "
                         "estate admits: %s" % (len(suites), OAIF200_MIN_SUITES, sorted(suites)))
    return suites


def premerge_oaif200_steps(root="."):
    """The oaif200 modules the pre-merge subset actually executes, from command lines only.

    `_runnable_lines` drops comments and step names, so prose about a suite cannot put it on the
    fast path here - the defect that made the command map claim 218 suites for one gate (M35).
    """
    directory = Path(root) / ".github" / "workflows"
    found = set()
    for filename in sorted(set(consolidated_call_jobs(root, PREMERGE_FILE).values())):
        source = (directory / filename).read_text(encoding="utf-8")
        for line in _runnable_lines(source):
            found.update(OAIF200_STEP_RE.findall(line))
    return found


def probe_oaif200_suites(root="."):
    """Probe every oaif200 contract suite in the tree; {suite: (returncode, verdict, detail)}."""
    return {suite: probe_suite(suite) for suite in sorted(oaif200_suites(root))}


def premerge_admissibility_findings(root=".", probes=None):
    """Where the fast path's oaif200 wiring and the fast path's real dependency profile disagree.

    Admissible means the suite passes with PyYAML withdrawn, i.e. with nothing beyond `setup-python`.
    Exactly those suites must be wired; every other one must not be, because a step that cannot run
    turns the required context red for a reason no pull request caused. An empty list is the claim
    that the fast path carries all and only what it can carry, and it is only reachable when at least
    one suite is both wired and probed admissible: a tree that wires nothing, or in which no suite
    probes as admissible, reports the missing-guard floor instead of silence.
    """
    findings = []
    try:
        suites = oaif200_suites(root)
    except ValueError as error:
        return [str(error)]
    wired = premerge_oaif200_steps(root)
    for suite in sorted(wired - suites):
        findings.append("the fast path runs %s, which is not an oaif200 suite in the tree" % suite)
    probes = probe_oaif200_suites(root) if probes is None else probes
    for suite in sorted(suites):
        probe = probes.get(suite)
        if probe is None:
            findings.append("%s was not probed, so its fast-path admissibility is unknown" % suite)
            continue
        code, verdict, detail = probe
        admissible = code == 0
        if admissible and suite not in wired:
            findings.append("%s needs nothing beyond setup-python but is asserted only after merge "
                            "(%s)" % (suite, verdict))
        elif not admissible and suite in wired:
            tail = next((line for line in detail.splitlines()
                         if "SourceToolUnavailable" in line or "PyYAML" in line
                         or "yaml" in line.lower()), verdict)
            findings.append("%s is on the fast path but cannot run there (%s): %s"
                            % (suite, verdict, tail.strip()[:200]))
    # The floor the three loops above cannot state: a suite that is neither wired nor admissible
    # produces no finding of its own, so a tree where probing is impossible and nothing is wired
    # would otherwise return the empty list that the caller reads as "the fast path carries all and
    # only what it can carry". `oaif200_suites` floors the denominator; this floors the verdict.
    guarded = {suite for suite in wired
               if suite in probes and probes[suite][0] == 0}
    if not guarded:
        findings.append("the fast path carries zero OAIF 2.0.0 contract guards: %d suite(s) wired, "
                        "%d suite(s) probed admissible"
                        % (len(wired), sum(1 for code, _v, _d in probes.values() if code == 0)))
    return findings


def consolidated_gate_inventory(root):
    """Verify all original jobs are reachable from one unconditional main caller.

    This is a static policy check, not an execution result or general YAML parser.
    The original five small manual entry points select jobs in one shared workflow.

    Exactly one automatic workflow is tolerated besides the consolidated caller:
    `PREMERGE_FILE`, the pre-merge verification subset (audit H-03). It is admitted by name
    only, it is never reachable from the consolidated graph, and its shape is constrained by
    `premerge_selection_findings`. Any further automatic trigger is still refused.
    """
    directory = Path(root) / ".github" / "workflows"
    sources = {p.name: p.read_text(encoding="utf-8")
               for p in directory.iterdir() if p.suffix in {".yml", ".yaml"}}
    if (CONSOLIDATED_FILE not in sources or PREMERGE_FILE not in sources
            or not MANUAL_ONLY_WORKFLOWS <= sources.keys()):
        raise ValueError("incomplete consolidated workflow inventory")
    # 2026-12-17 CI-model pivot: the consolidated caller triggers on every main
    # push plus manual dispatch; per-PR triggers were removed estate-wide.
    if _trigger_block(sources[CONSOLIDATED_FILE]) != (
            "on:\n  push:\n    branches: [main]\n  workflow_dispatch:"):
        raise ValueError("consolidated main trigger is not unconditional")
    findings = premerge_selection_findings(root)
    if findings:
        raise ValueError("pre-merge subset is invalid: " + "; ".join(findings))
    for filename, text in sources.items():
        if filename in {CONSOLIDATED_FILE, PREMERGE_FILE}:
            continue
        trigger = _trigger_block(text)
        if re.search(r"\b(?:push|pull_request|pull_request_target|schedule|workflow_run|repository_dispatch)\b", trigger):
            raise ValueError("additional automatic workflow: " + filename)
        if not re.search(r"\bworkflow_dispatch\b", trigger):
            raise ValueError("manual entry point unavailable: " + filename)
        if filename not in MANUAL_ONLY_WORKFLOWS and not re.search(r"\bworkflow_call\b", trigger):
            raise ValueError("reusable entry point unavailable: " + filename)
    seen = set()
    nested_files = {filename: name for name, filename in NESTED_GATE_WORKFLOWS.items()}
    def visit(filename):
        if filename in seen:
            hint = ("; it is reached as the nested gate '%s', so promoting it to a direct "
                    "call requires changing NESTED_GATE_WORKFLOWS in the same edit"
                    % nested_files[filename]) if filename in nested_files else ""
            raise ValueError("duplicate, missing or manual-only call: " + filename + hint)
        if filename not in sources or filename in MANUAL_ONLY_WORKFLOWS:
            raise ValueError("duplicate, missing or manual-only call: " + filename)
        seen.add(filename)
        for child in _calls(_job_blocks(sources[filename])).values():
            visit(child)
    visit(CONSOLIDATED_FILE)
    if PREMERGE_FILE in seen:
        raise ValueError("pre-merge subset must not be a consolidated call target")
    if (seen != set(sources) - MANUAL_ONLY_WORKFLOWS - {PREMERGE_FILE}
            or len(seen) - 1 > 50):
        raise ValueError("incomplete or oversized reusable workflow graph")
    if not set(GATE_WORKFLOWS.values()) <= seen:
        raise ValueError("mandatory gate missing from consolidated graph")
    jobs = _job_blocks(sources[CONSOLIDATED_FILE])
    calls = _calls(jobs)
    verdict = jobs.get(VERDICT_JOB_ID, [])
    dependencies = _job_needs(verdict)
    if (set(jobs) != set(calls) | {VERDICT_JOB_ID}
            or len(dependencies) != len(calls) or set(dependencies) != set(calls)
            or "    name: " + VERDICT_JOB_NAME not in verdict
            or "    if: always()" not in verdict
            or "      CALL_RESULTS: " + "$" + "{{ toJSON(needs) }}" not in verdict
            or not any('result.get("result") != "success"' in line for line in verdict)
            or not any("product acceptance NOT RUN" in line for line in verdict)):
        raise ValueError("required consolidated verdict does not cover every call")
    # The verdict must derive its inventory here rather than restate it: needs, admitted
    # uses, the recorded gate inventory and the pre-merge selection all have to agree.
    drift = verdict_inventory_findings(root)
    if drift:
        raise ValueError("consolidated verdict inventory drifted: " + "; ".join(drift))
    if "      selection: all" not in jobs.get("verify-offline-review-gates", []):
        raise ValueError("offline gate group must select all checks")
    grouped_jobs = _job_blocks(sources["verify-offline-review-gates.yml"])
    for filename in OFFLINE_GATE_WRAPPERS:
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

PROMOTION_CONTEXT = VERDICT_JOB_NAME
PROMOTION_DEFAULT_LIMIT = 15
# Self-documenting allow-list of what the promotion check may execute. Every entry is a
# read-only query; there is no code path that pushes, merges, tags, commits, checks out,
# dispatches a workflow, writes a ref, or posts any GitHub state. Validation is an
# allow-list rather than a keyword blacklist, so a mutating command cannot be smuggled in as
# an argument of an allowed one.
PROMOTION_READ_ONLY_COMMANDS = (
    ("git", "merge-base"), ("git", "rev-list"), ("gh", "api", "-X", "GET"),
)
_READ_ONLY_PREFIXES = (("git", "merge-base"), ("git", "rev-list"), ("gh", "api"))


def read_only_command(argv):
    """Validate one promotion-audit command against the allow-list, or refuse it."""
    joined = " ".join(argv)
    prefix = tuple(argv[:2])
    if prefix not in _READ_ONLY_PREFIXES:
        raise ValueError("promotion check refused a command outside its read-only "
                         "allow-list: " + joined)
    if prefix == ("gh", "api"):
        if "-X" not in argv or argv[argv.index("-X") + 1].upper() != "GET":
            raise ValueError("promotion check requires an explicit GET on gh api: " + joined)
        if any(token.upper() in {"POST", "PUT", "PATCH", "DELETE"} for token in argv):
            raise ValueError("promotion check refused a writing gh api call: " + joined)
    return list(argv)


def _run_read_only(argv, cwd=None):
    """Execute one allow-listed read-only query and return its stdout."""
    argv = read_only_command(argv)
    completed = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        raise ValueError("read-only query failed: " + " ".join(argv) + ": "
                         + completed.stderr.strip())
    return completed.stdout


def commit_check_runs(commit, repo=None, run=_run_read_only):
    """Check runs recorded for one revision, read from GitHub without writing anything.

    `gh api --paginate --jq` yields one JSON object per line for every page, so a paginated
    inventory cannot be mistaken for a complete one and no response shape is guessed.
    """
    repo = repo or os.environ.get("GITHUB_REPOSITORY")
    if not repo:
        raise ValueError("no repository given for the promotion audit")
    if not re.fullmatch(r"[0-9a-fA-F]{7,40}", commit):
        raise ValueError("promotion audit needs an exact revision, not " + repr(commit))
    argv = ["gh", "api", "-X", "GET", "--paginate", "--jq", ".check_runs[]",
            "repos/" + repo + "/commits/" + commit + "/check-runs?per_page=100"]
    rows = []
    for line in run(argv).splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    # An empty inventory is evidence, not a tool failure: no required context exists for
    # that revision, which `required_context_state` reports as MISSING_CONTEXT and blocks.
    return rows


def _run_id(record):
    for key in ("html_url", "details_url"):
        match = re.search(r"/actions/runs/(\d+)", str(record.get(key) or ""))
        if match:
            return int(match.group(1))
    return None


def required_context_state(records):
    """Classify the required consolidated context for one revision.

    PASS needs exactly one completed record whose conclusion is success. A missing context
    is MISSING, not a pass: branch protection treats an absent required check as blocking,
    and an audit that called it acceptable would be weaker than the rule it replaces.
    """
    matches = [record for record in records if record.get("name") == PROMOTION_CONTEXT]
    if not matches:
        return "MISSING_CONTEXT", None
    latest = max(matches, key=lambda record: (record.get("id") or 0))
    if latest.get("status") != "completed":
        return "PENDING", latest
    conclusion = latest.get("conclusion")
    if conclusion == "success":
        return "PASS", latest
    if conclusion in {"failure", "timed_out", "action_required", "startup_failure"}:
        return "FAILED:" + str(conclusion), latest
    return "NOT_SUCCESS:" + str(conclusion), latest


def promotion_audit(candidate, ancestry, check_runs_for, main_ref="main",
                    minimum=PROMOTION_DEFAULT_LIMIT):
    """Decide whether `candidate` may be promoted over `main` without outrunning a verdict.

    `ancestry` is the ordered list of first-parent commits already on `main` that the
    promotion carries forward, and `check_runs_for` maps a commit to its check runs. Both
    are supplied, so the decision is a pure function that tests can drive with synthetic
    state; `check_promotion_main` supplies them from read-only git and gh queries.

    This reports and refuses. It never promotes.
    """
    commits = [sha for sha in ancestry if sha]
    offenders, notes = [], []
    if candidate and commits and candidate in commits:
        notes.append("candidate is already on " + main_ref + "; there is nothing to promote")
    if len(commits) < minimum:
        notes.append("only %d of the required %d main ancestors could be enumerated"
                     % (len(commits), minimum))
    for sha in commits:
        state, record = required_context_state(check_runs_for(sha) or [])
        if state == "PASS":
            continue
        offenders.append({"commit": sha, "state": state,
                          "check_run_id": (record or {}).get("id"),
                          "run_id": _run_id(record or {}),
                          "conclusion": (record or {}).get("conclusion"),
                          "url": (record or {}).get("html_url")})
    if any(offender["state"] == "MISSING_CONTEXT" for offender in offenders):
        # Honest limit: an absent context means GitHub records no required verdict for that
        # revision today. It cannot distinguish "the verdict never ran" from "Actions retention
        # no longer holds the run", and neither is a pass. Size --limit to the retention window
        # when a clean PASS is expected.
        notes.append("MISSING_CONTEXT means no retained '" + PROMOTION_CONTEXT + "' record; "
                     "GitHub retention loss and a never-produced verdict are both reported here, "
                     "and neither is treated as a pass")
    return {"candidate": candidate, "main_ref": main_ref, "audited": len(commits),
            "required_context": PROMOTION_CONTEXT, "verdict": "PASS" if not offenders
            and len(commits) >= minimum else "BLOCK",
            "offenders": offenders, "notes": notes,
            "promotes": False, "acceptance": "NOT RUN"}


def collect_promotion_surface(candidate, main_ref="main", limit=PROMOTION_DEFAULT_LIMIT,
                              repo=None, run=_run_read_only):
    """Read the promotion question from git and GitHub; returns (ancestry, check_runs_for)."""
    merge_base = run(["git", "merge-base", main_ref, candidate]).strip()
    ancestry = [sha for sha in
                run(["git", "rev-list", "--first-parent", "--max-count", str(limit),
                     merge_base]).split() if sha]
    cache = {}

    def check_runs_for(sha):
        if sha not in cache:
            cache[sha] = commit_check_runs(sha, repo=repo, run=run)
        return cache[sha]
    return ancestry, check_runs_for


def check_promotion_main(argv=None):
    parser = argparse.ArgumentParser(
        prog="aggregate_verification check-promotion",
        description="Refuse to promote a pre-main revision whose main ancestry does not all "
                    "carry a successful '" + PROMOTION_CONTEXT + "' context. Read-only: this "
                    "tool never pushes, merges or promotes.")
    parser.add_argument("--candidate", required=True, help="candidate pre-main revision")
    parser.add_argument("--main-ref", default="origin/main")
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "zarc-labs/ZARC"))
    parser.add_argument("--limit", type=int, default=PROMOTION_DEFAULT_LIMIT,
                        help="how many main ancestors must be conclusive")
    parser.add_argument("--out", type=Path, help="optional JSON report path")
    args = parser.parse_args(argv)
    ancestry, check_runs_for = collect_promotion_surface(
        args.candidate, args.main_ref, args.limit, args.repo)
    report = promotion_audit(args.candidate, ancestry, check_runs_for, args.main_ref, args.limit)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    for offender in report["offenders"]:
        print("%s %s run=%s check=%s" % (offender["commit"][:12], offender["state"],
                                         offender["run_id"], offender["check_run_id"]))
    for note in report["notes"]:
        print("note: " + note)
    print("%s: %d main ancestors audited; nothing was promoted by this tool"
          % (report["verdict"], report["audited"]))
    return 0 if report["verdict"] == "PASS" else 1


def premerge_admissibility_main(argv=None):
    """Print the fast path's OAIF 2.0.0 partition and refuse a wiring that does not match it.

    The partition is measured in the interpreter and dependency profile this gate really runs in, so
    the log is the evidence rather than a claim repeated from a comment. Exit 1 means the fast path is
    either leaving a runnable contract guard to the post-merge run or carrying one it cannot execute.
    """
    parser = argparse.ArgumentParser(
        prog="aggregate_verification premerge-admissibility",
        description="Report which OAIF 2.0.0 contract guards run on the pre-merge fast path's "
                    "dependency profile, and whether the workflow wiring matches that partition.")
    parser.add_argument("--root", default=".")
    args = parser.parse_args([] if argv is None else list(argv))
    try:
        probes = probe_oaif200_suites(args.root)
    except ValueError as error:
        print("FAIL: " + str(error))
        return 1
    wired = premerge_oaif200_steps(args.root)
    for suite, (code, verdict, _detail) in probes.items():
        print("%-44s %-58s wired=%s" % (suite, verdict, suite in wired), flush=True)
    admissible = sum(1 for code, _v, _d in probes.values() if code == 0)
    print("fast path: %d of %d OAIF 2.0.0 contract suites run with nothing beyond setup-python, "
          "%d wired in the called gates" % (admissible, len(probes), len(wired)))
    findings = premerge_admissibility_findings(args.root, probes=probes)
    for finding in findings:
        print("FAIL: " + finding)
    return 1 if findings else 0


#: The GitHub Actions inputs this command reads before it can aggregate anything.
#: `GITHUB_SHA` and `GITHUB_REPOSITORY` were read with a bare subscript, so outside the runner
#: the command died in a KeyError traceback; a missing input is a refusal about the
#: environment, never a gate result.
CI_INPUTS = ("GITHUB_SHA", "GITHUB_REPOSITORY", "GITHUB_TOKEN")

#: Exit code for "this command cannot run in this environment". Kept clear of 0 (verdict PASS),
#: 1 (a gate failed or the verdict is not PASS) and argparse's 2 for a malformed invocation.
ENVIRONMENT_REFUSAL_EXIT = 3


def environment_refusal(environment=None):
    """Return the named refusal for missing CI inputs, or None when all are present."""
    values = os.environ if environment is None else environment
    # An empty or whitespace value is absent: a job that declares `GITHUB_TOKEN: ""` cannot call
    # the API any more than one that omits it, and treating it as present returns to a crash.
    missing = [name for name in CI_INPUTS if not (values.get(name) or "").strip()]
    if not missing:
        return None
    return ("This command aggregates the Actions runs of one exact main commit, so it only runs "
            "where GitHub Actions exports its inputs (" + CONSOLIDATED_FILE + ", or a "
            "`workflow_dispatch` of it, or an environment that exports the same variables). "
            "Missing CI inputs: " + ", ".join(missing) + ". This is an environment refusal, not "
            "a gate verdict; no workflow run was queried and no report was written.")


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=("Requires the GitHub Actions inputs " + ", ".join(CI_INPUTS) + ". Outside that "
                "environment the command refuses and exits "
                + str(ENVIRONMENT_REFUSAL_EXIT) + ", which is distinct from exit 1 (a gate "
                "failed or the verdict is not PASS)."))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--wait-minutes", type=int, default=75)
    args = parser.parse_args()
    refusal = environment_refusal()
    if refusal is not None:
        print("REFUSED: " + refusal)
        return ENVIRONMENT_REFUSAL_EXIT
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
    if sys.argv[1:2] == ["check-promotion"]:
        raise SystemExit(check_promotion_main(sys.argv[2:]))
    if sys.argv[1:2] == ["premerge-admissibility"]:
        raise SystemExit(premerge_admissibility_main(sys.argv[2:]))
    if sys.argv[1:2] == ["probe-one"]:
        raise SystemExit(probe_one(sys.argv[2]))
    raise SystemExit(main())
