"""Ratchet the declared and reported skip surface of the Python test suite.

Audit row PRD-222 (Z4-022) measured the skip population of `tests/`: 95
`@unittest.skipUnless`, 70 `self.skipTest`, 15 `@unittest.skipIf`, 2
`unittest.expectedFailure` and 1 `@unittest.skip`, dominated by tool availability and
platform conditions rather than product state. The only recorded ceiling was
`quality/coverage-floor.json`, whose `skipped` field counts the 151 tests of the
seventeen-module coverage selection and says nothing about the rest of the suite.

This module states the ceiling for the whole suite in two directions:

* `declared_census` counts, from the source, every skip and expected-failure decorator or
  call in a test file, so a new skip cannot be added without a recorded decision;
* `reported_census` reads the `test_summary` block that
  `engineering.pipeline.record_unit_execution` already publishes from an aggregate
  discovery run, so the runtime skips an admitted environment observed are bounded by the
  same record rather than by an undocumented expectation.

`check` compares a census with the committed budget and names every regression. A budget
is a ceiling, never a target: the numbers in `skip-budget.json` are measurements, and
lowering them is the direction the ratchet wants.
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import ast
from collections import Counter
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[4]
BUDGET_PATH = ROOT / "src" / "engineering" / "tooling" / "quality" / "skip-budget.json"
SCHEMA = "zarc.skip-budget/1"
DECORATOR_STATES = {
    "skip": "SKIP_DECORATOR",
    "skipIf": "SKIP_CONDITION",
    "skipUnless": "SKIP_CONDITION",
    "expectedFailure": "EXPECTED_FAILURE",
}


def _dotted(node: ast.AST) -> str:
    """Render an attribute chain as dotted text, or empty text when it is not one."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    elif isinstance(node, ast.Attribute):
        return ""
    return ".".join(reversed(parts))


def _state(name: str) -> str | None:
    """Map a decorator name onto the state it records; the tail catches both spellings."""
    return DECORATOR_STATES.get(name.rsplit(".", 1)[-1]) if name else None


def _condition(node: ast.AST) -> str:
    """The guard text of a conditional skip, normalised so equal guards group together."""
    source = ast.unparse(node)
    return " ".join(source.split())[:160]


def declared_census(tests_dir: Path) -> dict[str, object]:
    """Count every declared skip and expected failure in the test tree, by file and kind."""
    totals: Counter[str] = Counter()
    conditions: Counter[str] = Counter()
    files = 0
    per_file: dict[str, dict[str, int]] = {}
    for path in sorted(Path(tests_dir).rglob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8", errors="surrogateescape"), filename=str(path))
        rows: Counter[str] = Counter()
        for node in ast.walk(tree):
            decorators = getattr(node, "decorator_list", []) or []
            for decorator in decorators:
                name = _dotted(decorator.func if isinstance(decorator, ast.Call) else decorator)
                state = _state(name)
                if state is None:
                    continue
                rows[state] += 1
                if isinstance(decorator, ast.Call) and decorator.args and state == "SKIP_CONDITION":
                    conditions[_condition(decorator.args[0])] += 1
            if isinstance(node, ast.Call) and _dotted(node.func).endswith("skipTest"):
                rows["SKIP_CALL"] += 1
        if rows:
            files += 1
            per_file[path.relative_to(Path(tests_dir)).as_posix()] = dict(sorted(rows.items()))
            totals.update(rows)
    return {"states": dict(sorted(totals.items())), "total": sum(totals.values()),
            "files_with_skips": files, "top_conditions": dict(conditions.most_common(12)),
            "per_file": per_file}


def reported_census(report: dict) -> dict[str, object]:
    """Read the unittest summary an aggregate discovery run published."""
    summary = report.get("test_summary")
    if not isinstance(summary, dict):
        raise ValueError("the execution report publishes no test_summary block")
    states = {str(key): int(value) for key, value in summary.items()}
    return {"states": dict(sorted(states.items())),
            "total": sum(states.values()),
            "test_count_run": report.get("test_count_run"),
            "source_commit": report.get("source_commit")}


def load_budget(path: Path = BUDGET_PATH) -> dict[str, object]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def check(budget: dict[str, object], census: dict[str, object], *, kind: str) -> list[str]:
    """Name every ceiling the census exceeds; equal or lower is compliant."""
    findings = []
    recorded = {str(key): int(value) for key, value in budget[kind].items()}
    measured = {str(key): int(value) for key, value in census["states"].items()}
    for state, ceiling in sorted(recorded.items()):
        if measured.get(state, 0) > ceiling:
            findings.append(f"{kind} {state}: {measured.get(state, 0)} declared exceeds the "
                            f"budgeted ceiling {ceiling}")
    for state, count in sorted(measured.items()):
        if state not in recorded and count:
            findings.append(f"{kind} {state}: {count} sites have no budgeted ceiling at all")
    return findings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Ratchet the Python test skip surface [PRD-222]")
    parser.add_argument("--tests-dir", type=Path, default=ROOT / "tests")
    parser.add_argument("--budget", type=Path, default=BUDGET_PATH)
    parser.add_argument("--execution-report", type=Path,
                        help="unit-execution report whose test_summary bounds runtime skips")
    parser.add_argument("--bootstrap", action="store_true",
                        help="print the census as a budget document instead of checking it")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    budget_path = Path(args.budget)
    declared = declared_census(args.tests_dir)
    if args.bootstrap:
        print(json.dumps({"schema": SCHEMA, "declared": declared["states"],
                          "runtime": {}, "measurement": declared["top_conditions"]},
                         indent=2, sort_keys=True))
        return 0
    if not budget_path.exists():
        print(f"REFUSED: no skip budget at {budget_path}; the ceiling must be recorded, "
              "not assumed", file=sys.stderr)
        return 1
    budget = load_budget(budget_path)
    findings = check(budget, declared, kind="declared")
    runtime = None
    if args.execution_report:
        runtime = reported_census(json.loads(Path(args.execution_report).read_text(encoding="utf-8")))
        findings += check({"runtime": budget.get("runtime", {})}, runtime, kind="runtime")
    payload = {"declared": declared["states"], "declared_total": declared["total"],
               "files_with_skips": declared["files_with_skips"],
               "runtime": runtime["states"] if runtime else None,
               "findings": findings, "verdict": "FAIL" if findings else "PASS",
               "acceptance": "NOT RUN"}
    print(json.dumps(payload, indent=2, sort_keys=True))
    print("A skip budget is a ceiling on declared skips, not an admission that they are correct.")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
