# SPDX-License-Identifier: Apache-2.0
"""Measure Python line coverage for a bounded, explicitly listed test set.

This is the measured half of the coverage claim. Before it, no coverage tool
was ever invoked: `[tool.coverage.run]` in `pyproject.toml` was read by nobody,
and the only `--coverage` in the repository is the C compiler flag in
`.github/scripts/generate_test_command_map.py`, which has nothing to do with
Python.

The gate is deliberately narrow and deliberately refuses instead of passing:

* the test set is the literal `SELECTED_TESTS` tuple below, so coverage is a
  claim about named modules, never about whatever discovery happened to find.
* a selected test module that cannot be imported is a refusal, not a skip.
* a run that collects or executes zero tests is a failure, because a zero-test
  measurement reads as 100% or 0% depending on the tool and satisfies nobody.
* coverage.py being absent is a refusal with the install command, not a silent
  pass: an unwired gate must not be mistaken for a green one.
* the floor lives in `coverage-floor.json` next to this module. It may rise and
  it may never fall; `--ratchet` raises it, `--bootstrap` establishes it once.
  While the file still says `NOT MEASURED` the gate refuses, because a floor
  invented without a measurement is decoration. A refused run writes a verdict
  and never a number, so whatever this file records came from a green run of the
  named selection.

Reports land in `build/coverage/`: `coverage.json` is coverage.py's own JSON
report, `coverage-gate.json` is this gate's machine-readable verdict.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import importlib
import json
from pathlib import Path
import sys
import unittest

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
# engineering.tooling surface. Each was timed individually in the review
# worktree at base 38927068 on a Windows dev host and every one of them passed;
# the slowest is under eight seconds and the tuple sums to roughly half a
# minute. CI is the authority for elapsed time on a runner, not this comment.
# Adding a member is a review decision: it widens what the floor means.
SELECTED_TESTS: tuple[str, ...] = (
    "tests.test_architecture_views",            # 1.15s
    "tests.test_branch_coverage_gate",          # 0.46s
    "tests.test_clause_review_verifier",        # 3.76s
    "tests.test_dependency_campaign_pins",      # 1.03s
    "tests.test_duplication_baseline_gate",     # 0.49s
    "tests.test_free_quota_gate",               # 0.28s
    "tests.test_generate_test_command_map",     # 6.18s
    "tests.test_hosting_capacity",              # 0.33s
    "tests.test_interface_package_inventory",   # timing NOT MEASURED (new in this change)
    "tests.test_licensing_inventory",           # 7.42s
    "tests.test_migration_references",          # 4.12s
    "tests.test_repository_inventory",          # 1.75s
    "tests.test_requirement_volatility",        # 0.65s
    "tests.test_structural_coverage_gate",      # 0.40s
    "tests.test_test_category_gate",            # 0.47s
    "tests.test_tooling_catalog_reachability",  # timing NOT MEASURED (new in this change)
    "tests.test_version_authority_reconciliation",  # timing NOT MEASURED (new in this change)
)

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
        import coverage  # noqa: PLC0415 (deliberately lazy: CI installs it, dev hosts may not)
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
        # partially executed suite.
        raise Refused(f"the selected test modules are not green: "
                      f"{len(result.errors)} errors, {len(result.failures)} failures")
    json_path = report_dir / COVERAGE_JSON_NAME
    cov.json_report(output=str(json_path))
    document = json.loads(json_path.read_text(encoding="utf-8"))
    percent, covered, total = _extract_totals(document)
    version = str(getattr(coverage, "__version__", "unknown"))
    return Measurement(percent=percent, covered_lines=covered, num_statements=total,
                       tests_run=result.testsRun, coverage_version=version)


class _QuietStream:
    """Absorb test chatter while keeping the gate's own stdout clean."""

    def __init__(self) -> None:
        self.buffer = ""

    def write(self, text: str) -> int:
        self.buffer += text
        return len(text)

    def flush(self) -> None:  # pragma: no cover - stream protocol
        return


def decide(floor: dict[str, object], measured: Measurement) -> dict[str, object]:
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
        "floor_may_rise_to": round(measured.percent, 1),
        "headroom_above_floor": round(measured.percent - floor_percent, 2),
    }


def ratchet(path: Path, floor: dict[str, object], measured: Measurement,
            mode: str) -> dict[str, object]:
    """Raise the floor or establish it once. Lowering it is not an available mode."""
    if mode == "check":
        return {"changed": False, "mode": mode}
    candidate = round(measured.percent, 1)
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
                    "tests_run": measured.tests_run, "mode": mode,
                    "coverage_version": measured.coverage_version,
                    "num_statements": measured.num_statements})
    updated["status"] = "MEASURED"
    updated["line_floor"] = new_floor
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
                       "floor_may_rise_to": round(measured.percent, 1),
                       "headroom_above_floor": None}
        else:
            verdict = decide(floor, measured)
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
                        "coverage_version": measured.coverage_version},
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
