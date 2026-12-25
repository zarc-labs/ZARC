# SPDX-License-Identifier: Apache-2.0
"""E06 end-to-end software verification campaign stage-runner framework.

The plan (section 7.6) targets an integrated acceptance journey that spans
the whole software lifecycle, from vehicle needs through a reproducible
software release. Every stage must support both individual execution and
the integrated (chained) workflow.

Wave-1 scope (Programme E, plan section 7 "Integration preparation"): this
module is design plus infrastructure plus honest partial execution. Each
lifecycle stage maps to exactly one of:

* ``EXECUTABLE_LOCAL`` - an executable local check against current ZARC
  capabilities. The check runs as a real subprocess against the checked-out
  tree and its output is recorded verbatim, including non-zero exits.
* ``PENDING`` - a cross-repository or unmerged capability. The stage names
  its prerequisite PR/programme and is never executed or simulated.
* ``NOT_RUN`` - an owner-gated activity. The stage names its gate and is
  never executed.

Honesty rules:

* No result is ever fabricated, simulated or inferred. A tool that reports
  ``NOT RUN``, ``HOLD`` or ``INCOMPLETE`` is recorded exactly as printed.
* The runner sets ``PYTHONPATH`` to ``<repo>/src`` explicitly because a
  stale ``pip install -e`` elsewhere can otherwise hijack ``import
  engineering``.
* Expected exits encode the honest Wave-1 verdict of each check (for
  example a configuration snapshot ``HOLD`` exits 1). A check whose exit
  deviates from its expectation is flagged as a ``DEVIATION`` so drift
  surfaces instead of being hidden.

The plan target is 21 stages; the E06 brief chain explicitly names 19
stages. The registry carries exactly those 19 named stages and records the
count gap rather than inventing stage names.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from engineering.output_policy import checkout_root

REPO_ROOT = checkout_root(__file__)

PLAN_STAGE_TARGET = 21
REGISTERED_STAGE_COUNT = 19
STAGE_COUNT_GAP_NOTE = (
    "The plan targets a 21-stage lifecycle; the E06 brief chain explicitly "
    "names 19 stages. The two unnamed plan stages are recorded as a gap: "
    "registering invented stage names would fabricate the plan. Obtain the "
    "complete plan section 7.6 text from the Programme owner and extend "
    "this registry when the remaining stage names are available."
)

CLASS_EXECUTABLE_LOCAL = "EXECUTABLE_LOCAL"
CLASS_PENDING = "PENDING"
CLASS_NOT_RUN = "NOT_RUN"

STATUS_EXECUTED = "EXECUTED"
STATUS_PENDING = "PENDING"
STATUS_NOT_RUN = "NOT_RUN"

OUTCOME_MATCH = "MATCH"
OUTCOME_DEVIATION = "DEVIATION"
OUTCOME_TIMEOUT = "TIMEOUT"

DEFAULT_CHECK_TIMEOUT_SECONDS = 300

# Commands the unified CLI routes without a catalog tool entry. The value
# names the real implementation the route dispatches to.
SPECIAL_COMMANDS = {
    ("requirements", "verify"): "docs/verify_requirements.py",
    ("exchange", "demo"): "engineering.local_exchange",
}


class StageLookupError(ValueError):
    """Raised when a stage key is not present in the registry."""


@dataclass(frozen=True)
class StageCheck:
    """One executable local check bound to a stage.

    ``command`` is the argv tail after ``python -m engineering``. Placeholders
    ``{run_dir}``, ``{revision}`` and ``{repo_root}`` are resolved at run
    time. ``expected_exit`` is the honest Wave-1 verdict of the check; any
    other exit code is reported as a deviation.
    """

    label: str
    command: tuple[str, ...]
    expected_exit: int


@dataclass(frozen=True)
class LifecycleStage:
    number: int
    key: str
    title: str
    classification: str
    checks: tuple[StageCheck, ...] = ()
    prerequisite: str | None = None
    gate: str | None = None
    notes: str = ""


@dataclass
class CheckResult:
    label: str
    command: list[str]
    exit_code: int | None
    outcome: str
    duration_seconds: float
    stdout: str
    stderr: str


@dataclass
class StageResult:
    stage: LifecycleStage
    status: str
    reason: str
    checks: list[CheckResult] = field(default_factory=list)
    duration_seconds: float = 0.0

    @property
    def deviations(self) -> list[CheckResult]:
        return [c for c in self.checks if c.outcome != OUTCOME_MATCH]


@dataclass
class CampaignResult:
    mode: str
    repo_root: str
    revision: str
    started_utc: str
    finished_utc: str
    work_dir: str
    stage_results: list[StageResult] = field(default_factory=list)

    def summary(self) -> dict[str, object]:
        executed = [s for s in self.stage_results if s.status == STATUS_EXECUTED]
        checks = [c for s in executed for c in s.checks]
        return {
            "mode": self.mode,
            "repo_root": self.repo_root,
            "revision": self.revision,
            "started_utc": self.started_utc,
            "finished_utc": self.finished_utc,
            "work_dir": self.work_dir,
            "stage_count": len(self.stage_results),
            "executed_stages": len(executed),
            "pending_stages": sum(1 for s in self.stage_results if s.status == STATUS_PENDING),
            "not_run_stages": sum(1 for s in self.stage_results if s.status == STATUS_NOT_RUN),
            "checks_run": len(checks),
            "checks_match": sum(1 for c in checks if c.outcome == OUTCOME_MATCH),
            "checks_deviation": sum(1 for c in checks if c.outcome == OUTCOME_DEVIATION),
            "checks_timeout": sum(1 for c in checks if c.outcome == OUTCOME_TIMEOUT),
            "total_duration_seconds": round(sum(s.duration_seconds for s in self.stage_results), 1),
        }


def _stage_checks(*specs: tuple[str, tuple[str, ...], int]) -> tuple[StageCheck, ...]:
    return tuple(StageCheck(label=label, command=command, expected_exit=exit_code)
                 for label, command, exit_code in specs)


STAGES: tuple[LifecycleStage, ...] = (
    LifecycleStage(
        number=1,
        key="vehicle-needs",
        title="Vehicle needs capture and review",
        classification=CLASS_EXECUTABLE_LOCAL,
        checks=_stage_checks(
            ("need-review-candidate-audit",
             ("requirements", "check-need-review",
              "docs/design/engineering-services/need-review-candidate.json"), 0),
        ),
        notes=("Audits the candidate need-review record against the controlled needs and "
               "requirements blobs. Formal need acceptance remains owner-gated and is not "
               "claimed by this stage."),
    ),
    LifecycleStage(
        number=2,
        key="requirements-definition",
        title="Requirements definition baseline",
        classification=CLASS_EXECUTABLE_LOCAL,
        checks=_stage_checks(
            ("requirements-baseline-verification", ("requirements", "verify"), 0),
        ),
        notes=("Verifies the controlled requirements baseline (records, clauses, needs, "
               "vocabulary, DOCX rendering and artifact hashes). The tool itself prints "
               "approval PENDING and acceptance NOT RUN; those verdicts are recorded "
               "verbatim, never upgraded."),
    ),
    LifecycleStage(
        number=3,
        key="architecture-interface-allocation",
        title="Architecture and interface allocation",
        classification=CLASS_EXECUTABLE_LOCAL,
        checks=_stage_checks(
            ("architecture-package-consistency", ("architecture", "verify-architecture"), 0),
        ),
        notes=("Package consistency gate. The allocation-review disposition check "
               "(architecture verify-allocation-review) currently reports 170 open "
               "UNREVIEWED findings at the Wave-1 base; that open item is recorded as an "
               "integration item and is not hidden by this stage."),
    ),
    LifecycleStage(
        number=4,
        key="oaif-interface-selection",
        title="OAIF interface selection",
        classification=CLASS_PENDING,
        prerequisite=(
            "E08 OAIF release engineering (branch prog-e/e08-release-engineering) and the "
            "merged cross-repository compatibility increments (E01/E02 analysis). The "
            "registered checks (verification check-oaif-consumer-review, check-oaif-numeric, "
            "check-oaif-governed-history) require an exact clean OAIF and ZARC-Studio "
            "checkout pinned by docs/oaif-review-pin.json."),
        notes=("Wave-1 probe of check-oaif-governed-history against the read-only OAIF "
               "reference main returned 'exact clean OAIF checkout required'. No cross-repo "
               "result is simulated."),
    ),
    LifecycleStage(
        number=5,
        key="ecu-platform-configuration",
        title="ECU and platform configuration",
        classification=CLASS_EXECUTABLE_LOCAL,
        checks=_stage_checks(
            ("configuration-snapshot-at-head",
             ("evidence", "configuration-snapshot", "--revision", "{revision}",
              "--output", "{run_dir}/configuration-snapshot.json"), 1),
        ),
        notes=("Snapshots the controlled architecture and requirements configuration at "
               "the campaign revision. The tool exits 1 on a HOLD status; HOLD is the "
               "honest Wave-1 state (baseline metadata drift). A later exit 0 after "
               "baseline reconciliation surfaces as a deviation instead of passing "
               "silently."),
    ),
    LifecycleStage(
        number=6,
        key="application-software-development",
        title="Application software development",
        classification=CLASS_EXECUTABLE_LOCAL,
        checks=_stage_checks(
            ("implementation-register",
             ("pipeline", "generate-implementation-register",
              "--out", "{run_dir}/implementation-register.json"), 0),
        ),
        notes=("Builds the implementation register mapping controlled requirements and "
               "clauses onto components. Unmapped requirement identifiers are printed by "
               "the tool and recorded verbatim; acceptance is NOT RUN."),
    ),
    LifecycleStage(
        number=7,
        key="build-artifact-generation",
        title="Build and artifact generation",
        classification=CLASS_PENDING,
        prerequisite=(
            "B-track build/native increments (open PRs #1347-#1356, fixes #1343/#1344) must "
            "produce built binary artifacts. evidence generate-build-manifest and "
            "verification compare-release-artifacts require a real artifact inventory and "
            "release trees, which do not exist at the Wave-1 base."),
        notes="No build artifact is claimed; the stage is never faked with placeholder artifacts.",
    ),
    LifecycleStage(
        number=8,
        key="virtual-ecu-deployment",
        title="Virtual ECU deployment",
        classification=CLASS_EXECUTABLE_LOCAL,
        checks=_stage_checks(
            ("host-model-deployment-workflow", ("simulation", "vhl-orchestrator"), 1),
        ),
        notes=("Host-model workflow only: the orchestrator loads the ECU inventory and "
               "reports 0 native executions and verdict NOT RUN without an attached "
               "emulator, exiting 1 by design. This stage probes deployment readiness; it "
               "never claims a deployed virtual ECU."),
    ),
    LifecycleStage(
        number=9,
        key="distributed-runtime-execution",
        title="Distributed runtime execution",
        classification=CLASS_PENDING,
        prerequisite=(
            "Merged B-track distributed runtime increments and an attached emulator/native "
            "runtime host. Distributed execution verdicts are impossible on the Wave-1 tree "
            "alone."),
    ),
    LifecycleStage(
        number=10,
        key="synchronized-vehicle-simulation",
        title="Synchronized vehicle simulation",
        classification=CLASS_PENDING,
        prerequisite=(
            "A completed VHL campaign verdict chain. verification virtual-lab-campaign-"
            "verdict synchronized requires five campaign verdict inputs (smoke, vehicle, "
            "peripherals, ecosystem, synchronized) that cannot exist before stages 8 and 9 "
            "execute on merged increments."),
    ),
    LifecycleStage(
        number=11,
        key="digital-twin-3d",
        title="3D digital twin",
        classification=CLASS_PENDING,
        prerequisite=(
            "ZARC-Studio C-track twin/viewport increments (open PRs #632-#646) in the "
            "ZARC-Studio repository."),
        notes="Wave-1 forbids simulating twin rendering results.",
    ),
    LifecycleStage(
        number=12,
        key="network-diagnostic-observations",
        title="Network and diagnostic observations",
        classification=CLASS_PENDING,
        prerequisite=(
            "A live simulation/diagnostic session on the merged B runtime; the diagnostic "
            "and communication modules require an executed campaign host. Observation "
            "capture is unavailable on the Wave-1 tree alone."),
    ),
    LifecycleStage(
        number=13,
        key="measurement-debugging",
        title="Measurement and debugging",
        classification=CLASS_PENDING,
        prerequisite=(
            "Executed-campaign measurement evidence and a built executable: evidence "
            "execution-benchmark-report requires --source-commit, --configuration-sha256 "
            "and an executable. Profiling and benchmark runs follow stages 8-12."),
    ),
    LifecycleStage(
        number=14,
        key="recording-replay",
        title="Recording and replay",
        classification=CLASS_PENDING,
        prerequisite=(
            "A recorded observation session from runtime execution: local exchange "
            "observation replay and studio recording consume sessions produced by stages "
            "9-12. No recording exists at the Wave-1 base."),
    ),
    LifecycleStage(
        number=15,
        key="scenario-regression",
        title="Scenario regression",
        classification=CLASS_PENDING,
        prerequisite=(
            "A closed-loop scenario campaign verdict on the merged runtime; regression "
            "requires a baseline scenario run from stages 9 and 10."),
    ),
    LifecycleStage(
        number=16,
        key="requirements-verification",
        title="Requirements verification planning",
        classification=CLASS_EXECUTABLE_LOCAL,
        checks=_stage_checks(
            ("validation-plan-generation",
             ("requirements", "generate-validation-plan",
              "--out", "{run_dir}/validation-plan.json"), 0),
        ),
        notes=("Generates the structural validation plan over controlled needs, "
               "requirements and qualification records. The tool records that structural "
               "links and planned criteria exist only: no stakeholder confirmation or "
               "qualification execution."),
    ),
    LifecycleStage(
        number=17,
        key="evidence-generation",
        title="Evidence generation",
        classification=CLASS_EXECUTABLE_LOCAL,
        checks=_stage_checks(
            ("vhl-evidence-manifest",
             ("evidence", "collect-vhl-evidence", "--evidence-dir", "{repo_root}/build",
              "--out", "{run_dir}/vhl-evidence-manifest.json"), 0),
            ("publication-records", ("publication", "verify-publications"), 0),
        ),
        notes=("Collects the campaign-produced build evidence at the campaign revision and "
               "verifies the controlled publication records. Both tools print acceptance "
               "NOT RUN; recorded verbatim."),
    ),
    LifecycleStage(
        number=18,
        key="engineering-package-exchange",
        title="Engineering package exchange",
        classification=CLASS_EXECUTABLE_LOCAL,
        checks=_stage_checks(
            ("h0-exchange-demo", ("exchange", "demo"), 0),
        ),
        notes=("Executes the H0-01..H0-04 exchange hypotheses end to end and packages the "
               "result. Traceability closure remains BLOCKED (acceptance NOT RUN) at the "
               "Wave-1 base; recorded verbatim."),
    ),
    LifecycleStage(
        number=19,
        key="reproducible-software-release",
        title="Reproducible software release",
        classification=CLASS_NOT_RUN,
        gate=(
            "Owner-gated: a software release verdict requires formal release approval and "
            "owner signing-key enrolment (docs/governance/owner-signing-key-enrollment.md; "
            "the baseline approval state is NOT RECORDED) plus a built release tree from "
            "the B-track build increments. verification compare-release-artifacts awaits "
            "two release trees. No release is claimed or simulated in Wave-1."),
    ),
)


def get_stage(key: str) -> LifecycleStage:
    for stage in STAGES:
        if stage.key == key:
            return stage
    raise StageLookupError(f"unknown E06 stage key: {key!r}")


def validate_registry() -> None:
    """Fail loudly if the stage registry violates its own invariants."""
    numbers = [stage.number for stage in STAGES]
    if numbers != list(range(1, len(STAGES) + 1)):
        raise ValueError(f"stage numbers must be sequential from 1: {numbers}")
    keys = [stage.key for stage in STAGES]
    if len(set(keys)) != len(keys):
        raise ValueError(f"duplicate stage keys: {keys}")
    if len(STAGES) != REGISTERED_STAGE_COUNT:
        raise ValueError("registry does not match the declared registered stage count")
    for stage in STAGES:
        if stage.classification == CLASS_EXECUTABLE_LOCAL:
            if not stage.checks or stage.prerequisite or stage.gate:
                raise ValueError(f"executable stage {stage.key} must carry checks only")
        elif stage.classification == CLASS_PENDING:
            if stage.checks or not stage.prerequisite:
                raise ValueError(f"pending stage {stage.key} must name a prerequisite and run nothing")
        elif stage.classification == CLASS_NOT_RUN:
            if stage.checks or not stage.gate:
                raise ValueError(f"not-run stage {stage.key} must name its gate and run nothing")
        else:
            raise ValueError(f"unknown classification for stage {stage.key}")
        for check in stage.checks:
            if check.expected_exit < 0:
                raise ValueError(f"invalid expected exit for {stage.key}/{check.label}")
            if not check.command:
                raise ValueError(f"empty command for {stage.key}/{check.label}")


def resolve_command(check: StageCheck, repo_root: Path, run_dir: Path, revision: str) -> list[str]:
    values = {"run_dir": str(run_dir), "revision": revision, "repo_root": str(repo_root)}
    resolved = [part.format(**values) for part in check.command]
    return [sys.executable, "-m", "engineering", *resolved]


def campaign_environment(repo_root: Path) -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join((str(repo_root / "src"), str(repo_root)))
    return env


def current_revision(repo_root: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return "UNKNOWN"
    if proc.returncode != 0:
        return "UNKNOWN"
    return proc.stdout.strip() or "UNKNOWN"


def run_check(check: StageCheck, repo_root: Path, run_dir: Path, revision: str,
              timeout: int = DEFAULT_CHECK_TIMEOUT_SECONDS) -> CheckResult:
    command = resolve_command(check, repo_root, run_dir, revision)
    started = time.monotonic()
    try:
        proc = subprocess.run(command, cwd=str(repo_root), env=campaign_environment(repo_root),
                              capture_output=True, text=True, timeout=timeout, check=False)
        exit_code: int | None = proc.returncode
        stdout, stderr = proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as expired:
        elapsed = time.monotonic() - started
        stdout = expired.stdout if isinstance(expired.stdout, str) else ""
        stderr = expired.stderr if isinstance(expired.stderr, str) else ""
        return CheckResult(label=check.label, command=command, exit_code=None,
                           outcome=OUTCOME_TIMEOUT, duration_seconds=round(elapsed, 2),
                           stdout=stdout, stderr=stderr + f"\n[timeout after {timeout}s]")
    elapsed = time.monotonic() - started
    outcome = OUTCOME_MATCH if exit_code == check.expected_exit else OUTCOME_DEVIATION
    return CheckResult(label=check.label, command=command, exit_code=exit_code,
                       outcome=outcome, duration_seconds=round(elapsed, 2),
                       stdout=stdout, stderr=stderr)


def run_stage(stage: LifecycleStage, repo_root: Path, run_dir: Path, revision: str,
              timeout: int = DEFAULT_CHECK_TIMEOUT_SECONDS) -> StageResult:
    """Execute one stage. PENDING and NOT_RUN stages are refused, never run."""
    started = time.monotonic()
    if stage.classification == CLASS_PENDING:
        return StageResult(stage=stage, status=STATUS_PENDING,
                           reason=f"PENDING prerequisite: {stage.prerequisite}",
                           duration_seconds=round(time.monotonic() - started, 2))
    if stage.classification == CLASS_NOT_RUN:
        return StageResult(stage=stage, status=STATUS_NOT_RUN,
                           reason=f"NOT RUN gate: {stage.gate}",
                           duration_seconds=round(time.monotonic() - started, 2))
    run_dir.mkdir(parents=True, exist_ok=True)
    results = [run_check(check, repo_root, run_dir, revision, timeout) for check in stage.checks]
    return StageResult(stage=stage, status=STATUS_EXECUTED,
                       reason="executed locally against the current tree",
                       checks=results,
                       duration_seconds=round(time.monotonic() - started, 2))


def run_chain(repo_root: Path = REPO_ROOT, work_dir: Path | None = None,
             timeout: int = DEFAULT_CHECK_TIMEOUT_SECONDS,
             stage_keys: list[str] | None = None, mode: str = "integrated") -> CampaignResult:
    """Run stages individually or chained, in registry order."""
    validate_registry()
    stages = STAGES if stage_keys is None else tuple(get_stage(key) for key in stage_keys)
    if work_dir is None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        work_dir = repo_root / "build" / "e06-campaign" / f"{stamp}-{os.getpid()}"
    work_dir.mkdir(parents=True, exist_ok=True)
    revision = current_revision(repo_root)
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    results = [run_stage(stage, repo_root, work_dir, revision, timeout) for stage in stages]
    finished = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return CampaignResult(mode=mode, repo_root=str(repo_root), revision=revision,
                          started_utc=started, finished_utc=finished,
                          work_dir=str(work_dir), stage_results=results)


def write_reports(result: CampaignResult, work_dir: Path | None = None) -> tuple[Path, Path]:
    target = Path(work_dir) if work_dir is not None else Path(result.work_dir)
    target.mkdir(parents=True, exist_ok=True)
    json_path = target / "campaign-report.json"
    md_path = target / "campaign-report.md"
    payload = {
        "schema": "zarc.e06-lifecycle-campaign/1",
        "plan_stage_target": PLAN_STAGE_TARGET,
        "registered_stage_count": REGISTERED_STAGE_COUNT,
        "stage_count_gap_note": STAGE_COUNT_GAP_NOTE,
        "summary": result.summary(),
        "stages": [
            {
                "number": sr.stage.number,
                "key": sr.stage.key,
                "title": sr.stage.title,
                "classification": sr.stage.classification,
                "status": sr.status,
                "reason": sr.reason,
                "notes": sr.stage.notes,
                "duration_seconds": sr.duration_seconds,
                "checks": [
                    {
                        "label": c.label,
                        "command": c.command,
                        "exit_code": c.exit_code,
                        "outcome": c.outcome,
                        "duration_seconds": c.duration_seconds,
                        "stdout_verbatim": c.stdout,
                        "stderr_verbatim": c.stderr,
                    } for c in sr.checks
                ],
            } for sr in result.stage_results
        ],
    }
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                         encoding="utf-8", newline="")
    md_path.write_text(_render_markdown(result), encoding="utf-8", newline="")
    return json_path, md_path


_MD_VERBATIM_LIMIT = 6000


def _render_markdown(result: CampaignResult) -> str:
    summary = result.summary()
    lines = [
        "# E06 lifecycle campaign report",
        "",
        f"Mode: {summary['mode']}  ",
        f"Revision: {summary['revision']}  ",
        f"Started: {summary['started_utc']}  Finished: {summary['finished_utc']}  ",
        f"Work dir: {summary['work_dir']}  ",
        f"Stages: {summary['stage_count']} "
        f"(executed {summary['executed_stages']}, pending {summary['pending_stages']}, "
        f"not run {summary['not_run_stages']})  ",
        f"Checks: {summary['checks_run']} run, {summary['checks_match']} match, "
        f"{summary['checks_deviation']} deviation, {summary['checks_timeout']} timeout  ",
        f"Total duration: {summary['total_duration_seconds']}s  ",
        "",
        "Verbatim output is stored in full in campaign-report.json next to this file.",
        "",
        "| # | Stage | Classification | Status | Checks |",
        "| --- | --- | --- | --- | --- |",
    ]
    for sr in result.stage_results:
        check_text = ", ".join(
            f"{c.label} exit={c.exit_code} {c.outcome}" for c in sr.checks) or "-"
        lines.append(f"| {sr.stage.number} | {sr.stage.key} | {sr.stage.classification} "
                     f"| {sr.status} | {check_text} |")
    lines.append("")
    for sr in result.stage_results:
        lines.append(f"## Stage {sr.stage.number}: {sr.stage.title} (`{sr.stage.key}`)")
        lines.append("")
        lines.append(f"Status: {sr.status}. {sr.reason}")
        if sr.stage.notes:
            lines.append(f"Notes: {sr.stage.notes}")
        for c in sr.checks:
            lines.append("")
            lines.append(f"### {c.label} (exit {c.exit_code}, {c.outcome}, "
                         f"{c.duration_seconds}s)")
            lines.append("")
            lines.append("```")
            lines.append("$ " + " ".join(c.command))
            stdout = c.stdout if len(c.stdout) <= _MD_VERBATIM_LIMIT else (
                c.stdout[:_MD_VERBATIM_LIMIT]
                + f"\n[truncated in markdown; verbatim full output in campaign-report.json "
                  f"({len(c.stdout)} chars)]")
            lines.append(stdout.rstrip("\n"))
            if c.stderr.strip():
                lines.append("--- stderr ---")
                lines.append(c.stderr.rstrip("\n"))
            lines.append("```")
        lines.append("")
    return "\n".join(lines) + "\n"


def _print_summary(result: CampaignResult) -> None:
    summary = result.summary()
    print(f"E06 campaign ({summary['mode']}) at revision {summary['revision']}")
    for sr in result.stage_results:
        detail = "; ".join(f"{c.label}: exit={c.exit_code} {c.outcome}"
                           for c in sr.checks) or sr.reason
        print(f"  [{sr.stage.number:2d}] {sr.stage.key}: {sr.status} - {detail}")
    print(f"Stages: {summary['stage_count']} | executed: {summary['executed_stages']} | "
          f"pending: {summary['pending_stages']} | not run: {summary['not_run_stages']} | "
          f"checks: {summary['checks_run']} run, {summary['checks_match']} match, "
          f"{summary['checks_deviation']} deviation, {summary['checks_timeout']} timeout | "
          f"duration: {summary['total_duration_seconds']}s")
    print(f"Reports: {Path(result.work_dir) / 'campaign-report.json'} , "
          f"{Path(result.work_dir) / 'campaign-report.md'}")


def _exit_code_for(result: CampaignResult) -> int:
    deviations = [sr for sr in result.stage_results if sr.deviations]
    return 1 if deviations else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)

    sub.add_parser("list", help="list the stage registry")

    runner = sub.add_parser("run", help="execute a single stage")
    runner.add_argument("--stage", required=True)
    runner.add_argument("--timeout", type=int, default=DEFAULT_CHECK_TIMEOUT_SECONDS)
    runner.add_argument("--work-dir", type=Path, default=None)

    chain = sub.add_parser("chain", help="execute the integrated chained campaign")
    chain.add_argument("--timeout", type=int, default=DEFAULT_CHECK_TIMEOUT_SECONDS)
    chain.add_argument("--work-dir", type=Path, default=None)
    chain.add_argument("--only", default=None,
                       help="comma-separated stage keys (registry order preserved)")

    args = parser.parse_args(argv)
    try:
        validate_registry()
    except ValueError as error:
        print(f"E06 registry invalid: {error}", file=sys.stderr)
        return 2

    if args.mode == "list":
        for stage in STAGES:
            print(f"{stage.number:2d} {stage.key} [{stage.classification}] {stage.title}")
        print(f"Registered stages: {len(STAGES)}; plan target: {PLAN_STAGE_TARGET}.")
        print(STAGE_COUNT_GAP_NOTE)
        return 0

    stage_keys = None
    if args.mode == "run":
        try:
            get_stage(args.stage)
        except StageLookupError as error:
            print(str(error), file=sys.stderr)
            return 2
        stage_keys = [args.stage]
    elif args.only:
        stage_keys = [key.strip() for key in args.only.split(",") if key.strip()]
        try:
            for key in stage_keys:
                get_stage(key)
        except StageLookupError as error:
            print(str(error), file=sys.stderr)
            return 2

    mode = "individual" if args.mode == "run" else "integrated"
    result = run_chain(repo_root=REPO_ROOT, work_dir=args.work_dir,
                       timeout=args.timeout, stage_keys=stage_keys, mode=mode)
    write_reports(result)
    _print_summary(result)
    return _exit_code_for(result)


if __name__ == "__main__":
    raise SystemExit(main())