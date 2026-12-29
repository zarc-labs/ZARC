# SPDX-License-Identifier: Apache-2.0
"""Measure Python line coverage for a bounded, explicitly listed test set.

This is the measured half of the coverage claim. Before it, no coverage tool
was ever invoked: `[tool.coverage.run]` in `pyproject.toml` was read by nobody,
and the only `--coverage` flag in the repository is the C `gcov` compiler flag
in `.github/workflows/verify-native-core.yml`, which has nothing to do with
Python.

The gate is deliberately narrow and deliberately refuses instead of passing:

* the test set is the literal `SELECTED_TESTS` tuple below, so coverage is a
  claim about named modules, never about whatever discovery happened to find.
* a selected test module that cannot be imported is a refusal, not a skip.
* a run that collects or executes zero tests is a failure, because a zero-test
  measurement reads as 100% or 0% depending on the tool and satisfies nobody.
* the recorded `tests_run` and `skipped` of the admitted measurement are a floor
  and a ceiling for every later run of the same selection: executing fewer tests,
  or skipping more of them, than that record is a refusal. This is not a claim
  about coverage being better -- it is the gate refusing to report a percentage
  over a selection that silently stopped running.
* coverage.py being absent is a refusal with the install command, not a silent
  pass: an unwired gate must not be mistaken for a green one.
* the floor lives in `coverage-floor.json` next to this module. It may rise and
  it may never fall; `--ratchet` raises it, `--bootstrap` establishes it once.
  While the file still says `NOT MEASURED` the gate refuses, because a floor
  invented without a measurement is decoration. A refused run writes a verdict
  and never a number, so whatever this file records came from a green run of the
  named selection.

Where the measurement is admitted: the `verify-coverage-ratchet` job of
`.github/workflows/verify-offline-review-gates.yml` installs coverage.py from
`.github/dependencies/verification-requirements.txt` (the hash-pinned lock that is
the only version authority for it) and runs this module with `--check`, so the
number is judged in the environment that pins the toolchain rather than on a
developer host. While no floor is committed that leg publishes the measurement and
a `--bootstrap` candidate of the floor file as a run artifact instead of writing a
number into the tree: the candidate is adopted by a commit, not typed. The leg
still hard-fails on a real regression, on a red selection and on any refusal to
measure, so it is enforcement rather than a report.

Reports land in `build/coverage/`: `coverage.json` is coverage.py's own JSON
report, `coverage-gate.json` is this gate's machine-readable verdict and
`coverage-document.json` is the per-file line inventory in the shape the existing
coverage evaluators consume.

Relationship to the other two coverage modules -- there is exactly one of each job
here, not three implementations of one job:

* `engineering.tooling.verification.structural_coverage_gate.evaluate` and
  `branch_coverage_gate.evaluate_branches` are *evaluators*. They are pure
  functions over already-pinned campaign artefacts: a
  `zarc.statement-coverage-plan/1` whose `source_commit`, build, configuration,
  execution and coverage records are each bound by a sha256, per-file
  `minimum_basis_points` policies and individually reviewed exclusions. Neither
  module runs a test, imports coverage.py, or has a `__main__` guard; both are
  catalogued `executable=False` for that reason, and they consume a coverage
  document rather than produce one.
* this module is that *producer*: it runs a named selection under coverage.py and
  reports the line-coverage total. It deliberately does not decide the scoped
  verdict -- it hands its output to the existing evaluators' vocabulary instead.

So the wiring runs one way: the per-file inventory this gate writes is validated
through `structural_coverage_gate.lines` and hashed through its `digest`, so both
mechanisms agree on what a coverage document means and no rival threshold
arithmetic exists here. This gate does not call `evaluate` itself: doing so would
mean inventing the plan, build and execution pins that give that verdict its
provenance, and a fabricated pin is worse than no verdict. Establishing the scoped
plan is the campaign track's job, not this one's.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import importlib
import json
import math
from pathlib import Path
import platform
import subprocess
import sys
import unittest

# Reuse the existing coverage evaluators' vocabulary rather than inventing a second
# one: `line_inventory` is the validator that says what an executed/missing/excluded
# line list means, and `canonical_digest` is the hash the plans are pinned with. Both
# come from the module that already owns the coverage document shape.
from engineering.tooling.verification.structural_coverage_gate import (
    digest as canonical_digest, lines as line_inventory)

FLOOR_SCHEMA = "zarc.coverage-floor/1"
REPORT_SCHEMA = "zarc.coverage-gate/1"

# parents: quality -> tooling -> engineering -> src -> repository root
REPO_ROOT = Path(__file__).resolve().parents[4]
FLOOR_REL = Path("src/engineering/tooling/quality/coverage-floor.json")
REPORT_DIR_REL = Path("build/coverage")
COVERAGE_JSON_NAME = "coverage.json"
GATE_JSON_NAME = "coverage-gate.json"
DATA_NAME = "python-coverage.dat"

# The bounded set: fast, offline, pure-Python unittest modules that exercise the
# engineering.tooling surface. The first draft of this list asserted that "every
# one of them passed" and that "the tuple sums to roughly half a minute", measured
# at the base revision. Neither survives as written, and both are restated here
# against what the tree says now rather than repeated:
#
# * the four base timings could not all be re-measured on this host, so the
#   per-entry seconds below are carried forward as base-revision measurements
#   except where marked; the four modules this change added were timed here.
# * every selected module passes at this revision. That was not true when the list
#   was written: `tests.test_generate_test_command_map` was then red, because the
#   test modules this change added were not yet in
#   `docs/verification/test-command-map.md`. That map has since been regenerated
#   and is current (627 suites; `--check` on
#   `engineering.tooling.verification.generate_test_command_map` exits clean), and
#   the module now passes. The rule the redness illustrated still holds and is the
#   reason to read the timings as a set: a red member makes the whole gate refuse
#   rather than average a partially executed suite, so no number here came from a
#   run where a selection failed.
# * the slowest member is 35.8s, not under eight seconds, so the tuple is nowhere
#   near half a minute. CI on a runner is the authority.
# Adding a member is a review decision: it widens what the floor means.
SELECTED_TESTS: tuple[str, ...] = (
    "tests.test_architecture_views",            # base 1.15s; not re-measured here
    "tests.test_branch_coverage_gate",          # base 0.46s; not re-measured here
    "tests.test_clause_review_verifier",        # base 3.76s; not re-measured here
    "tests.test_dependency_campaign_pins",      # base 1.03s; not re-measured here
    "tests.test_duplication_baseline_gate",     # base 0.49s; not re-measured here
    "tests.test_free_quota_gate",               # base 0.28s; not re-measured here
    "tests.test_generate_test_command_map",     # 5.49s here; passes (map is current)
    "tests.test_hosting_capacity",              # base 0.33s; not re-measured here
    "tests.test_interface_package_inventory",   # 35.79s here (new; slowest member)
    "tests.test_licensing_inventory",           # base 7.42s; not re-measured here
    "tests.test_migration_references",          # base 4.12s; not re-measured here
    "tests.test_oaif_yaml_subset_dialect",      # 0.2s here (added 2026-12-29; widens the set)
    "tests.test_repository_inventory",          # base 1.75s; not re-measured here
    "tests.test_requirement_volatility",        # base 0.65s; not re-measured here
    "tests.test_structural_coverage_gate",      # base 0.40s; not re-measured here
    "tests.test_test_category_gate",            # base 0.47s; not re-measured here
    "tests.test_tooling_catalog_reachability",  # 3.57s here (new in this change)
    "tests.test_typed_cbor_profile",            # 0.1s here (added 2026-12-29; widens the set)
    "tests.test_version_authority_reconciliation",  # 0.01s here (new in this change)
)

PYPROJECT_REL = Path("pyproject.toml")
COVERAGE_DOCUMENT_NAME = "coverage-document.json"
COVERAGE_DOCUMENT_SCHEMA = "zarc.python-coverage/1"

PYPROJECT_REL = Path("pyproject.toml")


class Refused(RuntimeError):
    """The gate cannot produce a trustworthy measurement; that is not a pass."""


@dataclass(frozen=True)
class Measurement:
    percent: float
    covered_lines: int
    num_statements: int
    tests_run: int
    coverage_version: str
    # Provenance the admitted record is required to carry: the numerator's partner,
    # how many selected tests were skipped rather than run, the exact revision the
    # number belongs to and the toolchain that produced it. Each defaults to a stated
    # unknown rather than a plausible zero, because a defaulted value in a measurement
    # record reads as evidence and is not.
    skipped: int = 0
    revision: str = "unknown"
    python_version: str = "unknown"
    runner_platform: str = "unknown"


def resolve_revision(root: Path) -> str:
    """The full commit this checkout measures, or `unknown`; never a guessed short id."""
    try:
        completed = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                                   capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    value = completed.stdout.strip()
    if completed.returncode != 0 or len(value) != 40:
        return "unknown"
    return value


def load_floor(path: Path) -> dict[str, object]:
    """Read the checked-in floor, refusing on a malformed or unknown schema."""
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise Refused(f"coverage floor file is missing: {path}") from error
    except json.JSONDecodeError as error:
        raise Refused(f"coverage floor file is not valid JSON: {path}: {error}") from error
    if document.get("schema") != FLOOR_SCHEMA:
        raise Refused(f"coverage floor schema is {document.get('schema')!r}, "
                      f"expected {FLOOR_SCHEMA!r}")
    if not isinstance(document.get("history", []), list):
        raise Refused(f"coverage floor history must be a list: {path}")
    return document


def _extract_totals(document: dict[str, object]) -> tuple[float, int, int]:
    """Pull (percent, covered, total) out of a coverage.py JSON report.

    coverage.py has moved these keys between releases; the shapes tried here are
    the flat and the per-metric nesting. Anything else is a refusal, because a
    defaulted zero would silently pass a floor of zero.
    """
    totals = document.get("totals")
    if not isinstance(totals, dict):
        raise Refused("coverage JSON report has no totals object")
    candidates = (totals, totals.get("lines") if isinstance(totals.get("lines"), dict) else {})
    for source in candidates:
        if "percent_covered" in source:
            try:
                return (float(source["percent_covered"]),
                        int(source.get("covered_lines", -1)),
                        int(source.get("num_statements", -1)))
            except (TypeError, ValueError) as error:
                raise Refused(f"coverage totals are not numeric: {source}") from error
    raise Refused(f"coverage JSON report carries no percent_covered in {sorted(totals)}")


def import_coverage_module() -> object:
    """Import coverage.py or refuse loudly; an absent tool must not read as green."""
    try:
        import coverage  # deliberately lazy: CI installs it, dev hosts may not
    except ImportError as error:
        raise Refused(
            "coverage.py is not importable, so no coverage number can be measured. "
            "Install the hash-pinned verification requirement before running this gate "
            "(the requirement file is owned by the dependency track, not by this gate). "
            f"Original error: {error}") from error
    return coverage


def collect_suite(names: tuple[str, ...]) -> unittest.TestSuite:
    """Load exactly the named modules; an unloadable name is a refusal."""
    for name in names:
        try:
            importlib.import_module(name)
        except ImportError as error:
            raise Refused(f"selected test module cannot be imported: {name}: {error}") from error
    loader = unittest.TestLoader()
    suite = unittest.TestSuite(loader.loadTestsFromNames(list(names)))
    errors = getattr(loader, "errors", [])
    if errors:
        raise Refused("selected test modules failed to load: "
                      + "; ".join(str(e) for e in errors))
    if suite.countTestCases() == 0:
        raise Refused(f"the selected test modules collected zero tests: {', '.join(names)}")
    return suite


def test_identity(case: object) -> str:
    """Name a failing case for the refusal: module, class and method, no traceback."""
    cls = type(case)
    return f"{cls.__module__}.{cls.__qualname__}.{getattr(case, '_testMethodName', '?')}"


def measure(root: Path, names: tuple[str, ...], report_dir: Path) -> Measurement:
    """Run the named tests under coverage.py and return the line-coverage result."""
    coverage = import_coverage_module()
    report_dir.mkdir(parents=True, exist_ok=True)
    config = root / PYPROJECT_REL
    cov = coverage.Coverage(
        config_file=str(config) if config.is_file() else False,
        data_file=str(report_dir / DATA_NAME))
    stream = _QuietStream()
    cov.start()
    try:
        suite = collect_suite(names)
        result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)
    finally:
        cov.stop()
    cov.save()
    if result.testsRun == 0:
        raise Refused("the selected test modules ran zero tests; refusing to report coverage")
    if result.errors or result.failures:
        # A red test set is not a coverage result: the number would describe a
        # partially executed suite. The names go in the refusal because the gate swallows
        # the runner's own output, and an unlabelled "1 error" in a CI log leaves the
        # reader to re-run the whole selection by hand to find it.
        culprits = ", ".join(test_identity(case)
                             for case, _ in (list(result.errors) + list(result.failures))[:10])
        raise Refused(f"the selected test modules are not green: "
                      f"{len(result.errors)} errors, {len(result.failures)} failures"
                      f" -- {culprits}")
    json_path = report_dir / COVERAGE_JSON_NAME
    # coverage.py spells this argument `outfile`; a keyword called `output` is not in
    # its signature and raises TypeError, which is why the fake backend in
    # tests/test_coverage_measurement_gate.py mirrors the real signature.
    cov.json_report(outfile=str(json_path))
    document = json.loads(json_path.read_text(encoding="utf-8"))
    percent, covered, total = _extract_totals(document)
    version = str(getattr(coverage, "__version__", "unknown"))
    emit_coverage_document(report_dir, document, version)
    return Measurement(percent=percent, covered_lines=covered, num_statements=total,
                       tests_run=result.testsRun, coverage_version=version,
                       skipped=len(result.skipped), revision=resolve_revision(root),
                       python_version=platform.python_version(),
                       runner_platform=f"{platform.system()}-{platform.machine()}")


def emit_coverage_document(report_dir: Path, report: dict, coverage_version: str) -> Path | None:
    """Rewrite coverage.py's per-file report into the evaluators' document shape.

    `structural_coverage_gate.evaluate` and `branch_coverage_gate.evaluate_branches`
    consume `{"files": {path: {executed_lines, missing_lines, excluded_lines}}}` plus a
    `meta.branch_coverage` flag, and they validate every inventory through `lines()` and
    pin the whole document through `digest()`. Emitting exactly that -- and refusing on
    anything that fails those same validators -- is what keeps one coverage document
    format in this repository instead of two. A report without a per-file `files` map is
    not a measurement of anything scoping, so no document is written.
    """
    per_file = report.get("files")
    if not isinstance(per_file, dict) or not per_file:
        return None
    files: dict[str, dict[str, list[int]]] = {}
    for path, entry in sorted(per_file.items()):
        if not isinstance(entry, dict):
            raise Refused(f"coverage report entry for {path} is not an object")
        row = {}
        for key in ("executed_lines", "missing_lines", "excluded_lines"):
            value = entry.get(key, [])
            if not isinstance(value, list):
                raise Refused(f"coverage report {path}.{key} is not a line inventory")
            # The shared validator, so an inventory this gate accepts is one that the
            # existing evaluator accepts too: positive ints, no duplicates.
            row[key] = sorted(line_inventory(value))
        files[str(path)] = row
    meta = report.get("meta") if isinstance(report.get("meta"), dict) else {}
    document = {"schema": COVERAGE_DOCUMENT_SCHEMA,
                "meta": {"branch_coverage": bool(meta.get("branch_coverage", False)),
                         "coverage_version": coverage_version},
                "totals": report.get("totals"), "files": files}
    document["sha256"] = canonical_digest(document)
    target = report_dir / COVERAGE_DOCUMENT_NAME
    target.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8", newline="\n")
    return target


class _QuietStream:
    """Absorb test chatter while keeping the gate's own stdout clean."""

    def __init__(self) -> None:
        self.buffer = ""

    def write(self, text: str) -> int:
        self.buffer += text
        return len(text)

    def flush(self) -> None:  # pragma: no cover - stream protocol
        return


def floor_step(percent: float) -> float:
    """The largest 0.1 step that a measurement actually reaches.

    A floor is a claim of achievement, so it is rounded *down* to the step. Rounding
    to the nearest step would let `--bootstrap` record a figure higher than the
    measurement that produced it -- measured 2.65346 would publish 2.7 -- and the
    next `--check` of the same unchanged tree would then report a regression. That is
    an invented number wearing the costume of a measured one, which is what this gate
    exists to refuse.
    """
    return math.floor(percent * 10 + 1e-9) / 10


def recorded_execution(floor: dict[str, object]) -> dict[str, int] | None:
    """The execution counts the floor file's own admitted measurement recorded.

    `measure()` has always collected `tests_run` and `skipped`, and `ratchet()` has
    always written them into `measurement.python_provenance` and the matching history
    row. Nothing read them back, so a run of one test and a run of the whole selection
    produced the same kind of verdict. This is the read side: the committed record is a
    minimum for how many tests the named selection must execute and a maximum for how
    many of them may skip.

    None means the file carries no execution provenance. The caller has to report that
    as *not assessed*; treating it as a satisfied assertion, or comparing against a
    defaulted zero, is the invented-evidence failure this module refuses elsewhere.
    """
    rows: list[dict[str, object]] = []
    measurement = floor.get("measurement")
    if isinstance(measurement, dict) and isinstance(measurement.get("python_provenance"), dict):
        rows.append(measurement["python_provenance"])
    history = floor.get("history")
    if isinstance(history, list) and history and isinstance(history[-1], dict):
        rows.append(history[-1])
    for row in rows:
        if "tests_run" not in row or "skipped" not in row:
            continue
        counts: dict[str, int] = {}
        for key in ("tests_run", "skipped"):
            value = row[key]
            if isinstance(value, bool) or not isinstance(value, (int, str)):
                raise Refused(f"the coverage floor records a non-numeric {key!r}: {value!r}")
            try:
                counts[key] = int(str(value))
            except ValueError as error:
                raise Refused(f"the coverage floor records a non-numeric "
                              f"{key!r}: {value!r}") from error
        return counts
    return None


def assess_execution(floor: dict[str, object], measured: Measurement,
                     assess: bool) -> dict[str, object]:
    """Refuse when the selection ran fewer tests, or skipped more, than the floor admits."""
    if not assess:
        return {"assessed": False,
                "reason": "--assume-percent executes nothing, so its counts prove nothing"}
    recorded = recorded_execution(floor)
    if recorded is None:
        return {"assessed": False,
                "reason": "the floor file records no tests_run/skipped provenance to compare"}
    minimum_tests = recorded["tests_run"]
    maximum_skipped = recorded["skipped"]
    if measured.tests_run < minimum_tests:
        raise Refused(
            f"the selection executed {measured.tests_run} tests against an execution floor of "
            f"{minimum_tests}: a floor is a minimum, and a measurement taken over fewer tests is "
            "not a smaller number but a suite that stopped seeing its own code. Restore what "
            "stopped executing, or move the floor deliberately with --ratchet once the selection "
            "change is itself the reviewed decision.")
    if measured.skipped > maximum_skipped:
        raise Refused(
            f"the selection skipped {measured.skipped} tests against the skip ceiling of "
            f"{maximum_skipped} the floor records. A percentage measured over tests that did not "
            "run describes nothing, so it is refused rather than reported.")
    return {"assessed": True, "satisfied": True,
            "tests_run_floor": minimum_tests, "tests_run_measured": measured.tests_run,
            "skipped_ceiling": maximum_skipped, "skipped_measured": measured.skipped}


def decide(floor: dict[str, object], measured: Measurement,
           *, execution_check: bool = True) -> dict[str, object]:
    """Compare the measurement with the floor without ever mutating it."""
    status = floor.get("status")
    floor_value = floor.get("line_floor")
    if status == "NOT MEASURED" or floor_value is None:
        raise Refused(
            "no coverage baseline is recorded yet. Run this gate once with --bootstrap in "
            "the verification environment to turn a measurement into a reviewed floor; "
            "refusing to assert a floor that was never measured.")
    floor_percent = float(floor_value)
    return {
        "floor_percent": floor_percent,
        "measured_percent": round(measured.percent, 2),
        "breaches_floor": measured.percent + 1e-9 < floor_percent,
        "floor_may_rise_to": floor_step(measured.percent),
        "headroom_above_floor": round(measured.percent - floor_percent, 2),
        "execution": assess_execution(floor, measured, execution_check),
    }


def ratchet(path: Path, floor: dict[str, object], measured: Measurement,
            mode: str) -> dict[str, object]:
    """Raise the floor or establish it once. Lowering it is not an available mode."""
    if mode == "check":
        return {"changed": False, "mode": mode}
    candidate = floor_step(measured.percent)
    current = floor.get("line_floor")
    if mode == "bootstrap":
        if current is not None or floor.get("status") != "NOT MEASURED":
            raise Refused("--bootstrap only establishes a floor that is not recorded yet; "
                          f"this file already carries {current!r} with status "
                          f"{floor.get('status')!r}. Use --ratchet.")
        new_floor = candidate
    elif mode == "ratchet":
        if current is None:
            raise Refused("--ratchet needs an established floor; run --bootstrap first")
        if candidate <= float(current):
            return {"changed": False, "mode": mode,
                    "reason": f"measured {candidate} does not exceed floor {current}; "
                              "the floor only rises"}
        new_floor = candidate
    else:  # pragma: no cover - argparse restricts the choices
        raise Refused(f"unknown write mode {mode!r}")
    if current is not None and new_floor < float(current):
        raise Refused(f"refusing to lower the coverage floor from {current} to {new_floor}")
    updated = dict(floor)
    history = list(updated.get("history") or [])
    history.append({"line_floor": new_floor, "measured_percent": round(measured.percent, 2),
                    "covered_lines": measured.covered_lines,
                    "num_statements": measured.num_statements,
                    "tests_run": measured.tests_run, "skipped": measured.skipped,
                    "mode": mode, "revision": measured.revision,
                    "coverage_version": measured.coverage_version,
                    "python_version": measured.python_version,
                    "runner_platform": measured.runner_platform})
    updated["status"] = "MEASURED"
    updated["line_floor"] = new_floor
    # Keep the human-readable measurement block from contradicting the number the same
    # write records. The native figure is deliberately untouched: gcov runs over one C
    # translation unit in `.github/workflows/verify-native-core.yml` with no threshold,
    # so Python line coverage says nothing about it and it stays NOT MEASURED here.
    measurement = dict(updated.get("measurement") or {})
    measurement["python_line_percent"] = round(measured.percent, 2)
    measurement["python_provenance"] = {
        "revision": measured.revision, "coverage_version": measured.coverage_version,
        "python_version": measured.python_version, "runner_platform": measured.runner_platform,
        "covered_lines": measured.covered_lines, "num_statements": measured.num_statements,
        "tests_run": measured.tests_run, "skipped": measured.skipped,
        "selected_test_modules": len(SELECTED_TESTS)}
    updated["measurement"] = measurement
    updated["history"] = history[-20:]
    path.write_text(json.dumps(updated, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8", newline="\n")
    return {"changed": True, "mode": mode, "previous_floor": current, "new_floor": new_floor}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the bounded Python test set under coverage.py and police the floor.")
    parser.add_argument("--root", default=str(REPO_ROOT), help="repository root")
    parser.add_argument("--floor", default=None, help="coverage floor file (default: checked-in)")
    parser.add_argument("--report-dir", default=None, help="default: <root>/build/coverage")
    parser.add_argument("--check", action="store_true",
                        help="compare the live measurement with the committed floor and write "
                             "nothing. This is the default and the mode CI runs; it is named "
                             "explicitly so the admitted step says what it enforces.")
    parser.add_argument("--bootstrap", action="store_true",
                        help="record the measured value as the initial floor")
    parser.add_argument("--ratchet", action="store_true",
                        help="raise the floor to the measured value when it is higher")
    parser.add_argument("--assume-percent", type=float, default=None, metavar="PCT",
                        help="judge PCT instead of running anything; exercises the floor "
                             "logic where coverage.py is unavailable. Reported as "
                             "measurement_source=assumed so it cannot be mistaken for a "
                             "measurement, and it may never write the floor.")
    return parser


def main(argv: list[str] | None = None, root: Path | None = None) -> int:
    args = build_parser().parse_args(argv)
    repo = root or Path(args.root).resolve()
    floor_path = Path(args.floor) if args.floor else repo / FLOOR_REL
    report_dir = Path(args.report_dir) if args.report_dir else repo / REPORT_DIR_REL
    mode = "bootstrap" if args.bootstrap else ("ratchet" if args.ratchet else "check")
    if args.check and mode != "check":
        # Naming a read-only mode next to a write mode is an ambiguous instruction; the
        # gate does not guess which one the caller meant.
        _emit(report_dir, {"verdict": "REFUSED",
                           "reason": "--check cannot be combined with "
                                     f"{'--bootstrap' if args.bootstrap else '--ratchet'}",
                           "selected_test_modules": list(SELECTED_TESTS)})
        print("Coverage gate refused: --check cannot be combined with a write mode.",
              file=sys.stderr)
        return 2
    assumed = args.assume_percent is not None
    if assumed and mode != "check":
        _emit(report_dir, {"verdict": "REFUSED",
                           "reason": "--assume-percent never writes the floor file",
                           "selected_test_modules": list(SELECTED_TESTS)})
        print("Coverage gate refused: --assume-percent never writes the floor file.",
              file=sys.stderr)
        return 2
    try:
        floor = load_floor(floor_path)
        if assumed:
            measured = Measurement(percent=args.assume_percent, covered_lines=-1,
                                   num_statements=-1, tests_run=0,
                                   coverage_version="not-run")
        else:
            measured = measure(repo, SELECTED_TESTS, report_dir)
        if mode == "bootstrap":
            verdict = {"floor_percent": None, "measured_percent": round(measured.percent, 2),
                       "breaches_floor": False,
                       "floor_may_rise_to": floor_step(measured.percent),
                       "headroom_above_floor": None}
        else:
            verdict = decide(floor, measured, execution_check=not assumed)
        write = ratchet(floor_path, floor, measured, mode)
    except Refused as error:
        _emit(report_dir, {"verdict": "REFUSED", "reason": str(error),
                           "selected_test_modules": list(SELECTED_TESTS)})
        print(f"Coverage gate refused: {error}", file=sys.stderr)
        return 2
    outcome = {
        "verdict": "FAIL" if verdict["breaches_floor"] else "PASS",
        "measurement_source": "assumed" if assumed else "coverage.py",
        "selected_test_modules": list(SELECTED_TESTS),
        "measurement": {"line_percent": measured.percent,
                        "covered_lines": measured.covered_lines,
                        "num_statements": measured.num_statements,
                        "tests_run": measured.tests_run,
                        "skipped": measured.skipped,
                        "coverage_version": measured.coverage_version,
                        "revision": measured.revision,
                        "python_version": measured.python_version,
                        "runner_platform": measured.runner_platform},
        "floor": verdict,
        "floor_write": write,
    }
    _emit(report_dir, outcome)
    print(json.dumps(outcome, indent=2, sort_keys=True))
    return 1 if verdict["breaches_floor"] else 0


def _emit(report_dir: Path, payload: dict[str, object]) -> None:
    """Write the machine-readable verdict; report files are evidence, not stdout."""
    document = {"schema": REPORT_SCHEMA, **payload}
    text = json.dumps(document, indent=2, sort_keys=True) + "\n"
    try:
        report_dir.mkdir(parents=True, exist_ok=True)
        (report_dir / GATE_JSON_NAME).write_text(text, encoding="utf-8", newline="\n")
    except OSError as error:  # pragma: no cover - disk failure is reported on stderr
        print(f"Coverage gate could not write its report: {error}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
