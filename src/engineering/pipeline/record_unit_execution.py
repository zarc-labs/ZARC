"""Record exact-checkout Python unit outcomes and join explicit candidate test links."""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from importlib import metadata
from pathlib import Path

from .generate_implementation_register import make, make_test_trace

STATES = {"PASS", "FAIL", "ERROR", "SKIPPED", "PARTIAL", "EXPECTED_FAILURE",
          "UNEXPECTED_SUCCESS", "INCOMPLETE"}
PRIORITY = {"PASS": 0, "SKIPPED": 1, "EXPECTED_FAILURE": 1, "PARTIAL": 2,
            "INCOMPLETE": 3, "UNEXPECTED_SUCCESS": 4, "FAIL": 5, "ERROR": 6}
UNSUCCESSFUL = {"FAIL", "ERROR", "UNEXPECTED_SUCCESS"}
DEADLINE_SECONDS = 1800.0


class RecordedResult(unittest.TextTestResult):
    """Preserve unittest outcomes without serializing exception text or test data."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.outcomes = {}

    def record(self, test, state):
        identity = test.id()
        prior = self.outcomes.get(identity)
        if prior is None or PRIORITY[state] >= PRIORITY[prior]:
            self.outcomes[identity] = state

    def startTest(self, test):
        super().startTest(test)
        # A completed method must subsequently produce a terminal event.
        self.outcomes.setdefault(test.id(), "INCOMPLETE")

    def complete(self, test, state):
        if self.outcomes.get(test.id()) == "INCOMPLETE":
            self.outcomes.pop(test.id())
        self.record(test, state)

    def addSuccess(self, test):
        super().addSuccess(test)
        self.complete(test, "PASS")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.complete(test, "FAIL")

    def addError(self, test, err):
        super().addError(test, err)
        self.complete(test, "ERROR")

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        parent = getattr(test, "test_case", None)
        self.complete(parent if parent is not None else test,
                      "PARTIAL" if parent is not None else "SKIPPED")

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self.complete(test, "EXPECTED_FAILURE")

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self.complete(test, "UNEXPECTED_SUCCESS")

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self.complete(test, "FAIL" if issubclass(err[0], test.failureException) else "ERROR")


def _suite_ids(suite):
    if isinstance(suite, unittest.TestSuite):
        for item in suite:
            yield from _suite_ids(item)
    else:
        yield suite.id()


def discovered_test_ids(suite):
    """Reject empty discovery and invalid or duplicate unit-test identities."""
    discovered = list(_suite_ids(suite))
    if not discovered:
        raise ValueError("empty discovered unit test inventory")
    if any(not isinstance(case, str) or not case.strip() for case in discovered):
        raise ValueError("invalid discovered unit test identity")
    if len(set(discovered)) != len(discovered):
        raise ValueError("duplicate discovered unit test identity")
    return discovered


def checkout_identity(root):
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root,
                                       text=True).strip()
    changes = subprocess.check_output(["git", "status", "--porcelain",
                                       "--untracked-files=no"], cwd=root, text=True)
    if changes:
        raise ValueError("tracked checkout changes prevent exact-revision execution record")
    return revision


def environment():
    """The interpreter and installed distributions, so the run can be reproduced."""
    distributions = {}
    for distribution in metadata.distributions():
        name = distribution.metadata["Name"]
        if name:
            distributions[name.lower()] = distribution.version or ""
    return {"python_version": platform.python_version(),
            "python_implementation": platform.python_implementation(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "distributions": dict(sorted(distributions.items()))}


def confined_output(root, output):
    """An execution record is a build product; a controlled path is not an output."""
    build = (Path(root) / "build").resolve()
    target = Path(output).resolve()
    if target == build or not target.is_relative_to(build):
        raise ValueError(f"{output}: execution reports must be written under build/")
    return target


def join_outcomes(trace, outcomes, revision):
    """Join only explicit test selectors; never inherit a parent's outcome."""
    if trace["source_commit"] != revision:
        raise ValueError("trace revision differs from execution revision")
    if len(trace["rows"]) != len({r["requirement_id"] for r in trace["rows"]}):
        raise ValueError("duplicate requirement or clause trace row")
    if any(v not in STATES for v in outcomes.values()):
        raise ValueError("invalid test execution state")
    rows = []
    for row in trace["rows"]:
        cases = row["unit_test_ids"]
        if (not isinstance(cases, list)
                or any(not isinstance(case, str) or not case.strip() for case in cases)
                or len(set(cases)) != len(cases)):
            raise ValueError("invalid or duplicate explicit unit test selector")
        results = [{"test_id": case, "execution": outcomes.get(case, "NOT RUN")}
                   for case in cases]
        if not cases:
            state = "NO EXPLICIT UNIT SELECTOR"
        elif any(item["execution"] == "NOT RUN" for item in results):
            state = "MISSING EXECUTION"
        elif all(item["execution"] == "PASS" for item in results):
            state = "LINKED UNIT TESTS PASSED"
        else:
            state = "LINKED UNIT TESTS NOT ALL PASSED"
        rows.append({"requirement_id": row["requirement_id"], "kind": row["kind"],
                     "parent_id": row["parent_id"], "candidate_scope": row["candidate_scope"],
                     "test_execution": results, "execution_state": state,
                     "acceptance": "NOT RUN"})
    return {"schema": "zarc.requirement-unit-execution/1", "source_commit": revision,
            "requirements_manifest_sha256": trace["requirements_manifest_sha256"],
            "summary": dict(Counter(r["execution_state"] for r in rows)),
            "rows": rows, "acceptance": "NOT RUN",
            "limitations": ["Only explicit unit selectors are joined; no parent-to-clause inference.",
                            "Unit test pass is not requirement acceptance, independent review or native execution."]}


def execute(root, output, stream=None):
    """Discover and run the suite in this process, then record the raw outcomes."""
    suite = unittest.defaultTestLoader.discover(str(root / "tests"), top_level_dir=str(root))
    discovered = discovered_test_ids(suite)
    result = unittest.TextTestRunner(verbosity=2, resultclass=RecordedResult,
                                     stream=sys.stderr if stream is None else stream).run(suite)
    outcomes = dict(result.outcomes)
    for identity in discovered:
        outcomes.setdefault(identity, "INCOMPLETE")
    record = {"discovered": len(discovered), "run": result.testsRun,
              "successful": result.wasSuccessful(), "environment": environment(),
              "outcomes": dict(sorted(outcomes.items()))}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as target:
        json.dump(record, target, indent=2, sort_keys=True)
        target.write("\n")
    return record


def measured(root, deadline):
    """Run the suite in a child process, so the deadline can stop a nonterminating test."""
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "outcomes.json"
        inherited = os.environ.get("PYTHONPATH")
        search = [str(root / "src"), str(root)] + ([inherited] if inherited else [])
        command = [sys.executable, "-m", "engineering.pipeline.record_unit_execution",
                   "--execute", str(path)]
        try:
            subprocess.run(command, cwd=root, check=True,
                           env=dict(os.environ, PYTHONPATH=os.pathsep.join(search)),
                           timeout=deadline)
        except subprocess.TimeoutExpired:
            raise ValueError(
                f"unit execution exceeded the {deadline:g}s overall deadline") from None
        except subprocess.CalledProcessError as error:
            raise ValueError(f"unit execution process failed: {error.returncode}") from None
        if not path.is_file():
            raise ValueError("unit execution process recorded no outcomes")
        return json.loads(path.read_text(encoding="utf-8"))


def run(root, output, deadline=DEADLINE_SECONDS):
    root, output = Path(root).resolve(), Path(output)
    # The recorded outcomes must come from the checkout under test, not a copy.
    if not Path(__file__).resolve().is_relative_to(root):
        raise ValueError("this module must run from the checkout it records")
    output = confined_output(root, output)
    if deadline <= 0:
        raise ValueError("the execution deadline must be positive")
    revision = checkout_identity(root)
    register = make(root)
    trace = make_test_trace(register)
    measured_record = measured(root, deadline)
    if checkout_identity(root) != revision:
        raise ValueError("checkout revision changed during test execution")
    outcomes = measured_record["outcomes"]
    if not isinstance(outcomes, dict) or any(v not in STATES for v in outcomes.values()):
        raise ValueError("invalid recorded test outcome")
    # The child's aggregate result is carried across a process boundary, so it is
    # recomputed from the recorded outcomes rather than trusted.
    unsuccessful = UNSUCCESSFUL & set(outcomes.values())
    if measured_record["successful"] != (not unsuccessful):
        raise ValueError("execution result contradicts recorded outcomes")
    joined = join_outcomes(trace, outcomes, revision)
    if len(joined["rows"]) != 426:
        raise ValueError("incomplete requirement/section trace inventory")
    failed_links = sum(joined["summary"].get(s, 0) for s in
                       ("MISSING EXECUTION", "LINKED UNIT TESTS NOT ALL PASSED"))
    complete = not any(state == "INCOMPLETE" for state in outcomes.values())
    successful = measured_record["successful"] and complete and failed_links == 0
    report = {"schema": "zarc.unit-execution/1", "source_commit": revision,
              "requirements_manifest_sha256": trace["requirements_manifest_sha256"],
              "test_count_discovered": measured_record["discovered"],
              "test_count_run": measured_record["run"],
              "environment": measured_record["environment"],
              "deadline_seconds": deadline,
              "test_summary": dict(Counter(outcomes.values())),
              "test_outcomes": dict(sorted(outcomes.items())),
              "trace": joined, "development_verdict": "PASS" if successful else "FAIL",
              "acceptance": "NOT RUN"}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as target:
        json.dump(report, target, indent=2, sort_keys=True)
        target.write("\n")
    return successful


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--deadline", type=float, default=DEADLINE_SECONDS)
    parser.add_argument("--execute", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.execute is not None:
        execute(Path.cwd(), args.execute)
        return 0
    if args.output is None:
        parser.error("--output is required")
    return 0 if run(Path.cwd(), args.output, args.deadline) else 1


if __name__ == "__main__":
    raise SystemExit(main())
