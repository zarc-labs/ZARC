"""Record exact-checkout Python unit outcomes and join explicit candidate test links."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import platform
import subprocess
import unittest

from .generate_independent_review_pack import CLAUSE_ROWS, REGISTER_ROWS
from .generate_implementation_register import make, make_test_trace

# Controlled inventory constant (docs/requirements).
_TOTAL_TRACE_ROWS = REGISTER_ROWS + CLAUSE_ROWS

# Selectors whose carrier is not a Python unittest case. `unittest` cannot import them and
# this run cannot execute them, so they are recorded as not joined here rather than dropped:
# a native selector is joined by a build (`evidence native-evidence`, `check_ctest_scope`) or
# by the Robot runner, never by this tool.
NATIVE_SELECTOR_PREFIXES = ("ctest:", "robot:")
NATIVE_STATE = "NATIVE SELECTOR NOT JOINED HERE"
MIXED_STATE = "LINKED UNIT TESTS PASSED; NATIVE SELECTOR NOT JOINED HERE"


def native_selectors(cases):
    """Selectors naming a non-Python carrier."""
    return [case for case in cases if case.startswith(NATIVE_SELECTOR_PREFIXES)]


def python_selectors(cases):
    """Selectors this tool can load and run."""
    return [case for case in cases if not case.startswith(NATIVE_SELECTOR_PREFIXES)]

STATES = {"PASS", "FAIL", "ERROR", "SKIPPED", "PARTIAL", "EXPECTED_FAILURE",
          "UNEXPECTED_SUCCESS", "INCOMPLETE"}
PRIORITY = {"PASS": 0, "SKIPPED": 1, "EXPECTED_FAILURE": 1, "PARTIAL": 2,
            "INCOMPLETE": 3, "UNEXPECTED_SUCCESS": 4, "FAIL": 5, "ERROR": 6}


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
        results = [{"test_id": case,
                    "execution": NATIVE_STATE
                    if case.startswith(NATIVE_SELECTOR_PREFIXES)
                    else outcomes.get(case, "NOT RUN")}
                   for case in cases]
        joined = [item for item in results if item["execution"] != NATIVE_STATE]
        if not cases:
            state = "NO EXPLICIT UNIT SELECTOR"
        elif not joined:
            state = NATIVE_STATE
        elif any(item["execution"] == "NOT RUN" for item in joined):
            state = "MISSING EXECUTION"
        elif all(item["execution"] == "PASS" for item in joined):
            state = MIXED_STATE if len(joined) != len(results) else "LINKED UNIT TESTS PASSED"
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
                            "A ctest: or robot: selector names a native carrier this run cannot "
                            "execute; it is recorded as not joined here, never as passed.",
                            "Unit test pass is not requirement acceptance, independent review or native execution."]}


def linked_suite(trace):
    """Load every explicitly linked unit selector exactly once."""
    names = sorted({case for row in trace["rows"] for case in python_selectors(row["unit_test_ids"])})
    if not names:
        raise ValueError("no explicit unit selectors")
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromNames(names)
    # A selector whose module cannot be imported (a missing declared dependency, for
    # instance) becomes a loader failure, and every failure collapses onto the same
    # synthetic identity. Report the loader's own diagnostic first: otherwise a host
    # without the dependency raised "duplicate discovered unit test identity", which
    # names neither the dependency nor the selector and hides that nothing ran.
    if loader.errors:
        reasons = sorted({str(error).strip().splitlines()[-1] for error in loader.errors})
        raise ValueError("linked unit selector could not be imported: " + "; ".join(reasons))
    discovered = discovered_test_ids(suite)
    if set(discovered) != set(names):
        unresolved = sorted(set(names) - set(discovered))
        raise ValueError("linked selector discovery differs from the declared inventory: "
                         + ", ".join(unresolved[:3]))
    return suite


def development_verdict(outcomes, linked_summary):
    """Derive development status from terminal unit outcomes and linked execution."""
    failed = {"FAIL", "ERROR", "UNEXPECTED_SUCCESS", "INCOMPLETE"}
    missing_or_failed_links = ("MISSING EXECUTION", "LINKED UNIT TESTS NOT ALL PASSED")
    if failed.intersection(outcomes.values()) or any(linked_summary.get(key, 0) for key in missing_or_failed_links):
        return "FAIL"
    return "PASS"


def run(root, output, linked_only=False):
    root, output = Path(root).resolve(), Path(output).resolve()
    revision = checkout_identity(root)
    register = make(root)
    trace = make_test_trace(register)
    suite = (linked_suite(trace) if linked_only else
             unittest.defaultTestLoader.discover(str(root / "tests"), top_level_dir=str(root)))
    discovered = discovered_test_ids(suite)
    result = unittest.TextTestRunner(verbosity=2, resultclass=RecordedResult).run(suite)
    if checkout_identity(root) != revision:
        raise ValueError("checkout revision changed during test execution")
    outcomes = dict(result.outcomes)
    for identity in discovered:
        outcomes.setdefault(identity, "INCOMPLETE")
    joined = join_outcomes(trace, outcomes, revision)
    if len(joined["rows"]) != _TOTAL_TRACE_ROWS:
        raise ValueError("incomplete requirement/section trace inventory")
    successful = result.wasSuccessful() and development_verdict(outcomes, joined["summary"]) == "PASS"
    report = {"schema": "zarc.unit-execution/1", "source_commit": revision,
              "requirements_manifest_sha256": trace["requirements_manifest_sha256"],
              # What a result is a result *on*: two hosts can disagree about a POSIX
              # directory name or a compiler and the record must say which one ran.
              "host": {"system": platform.system(), "machine": platform.machine(),
                       "python_version": platform.python_version(),
                       "python_implementation": platform.python_implementation(), "os_release": platform.release()},
              "test_count_discovered": len(discovered), "test_count_run": result.testsRun,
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
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--linked-only", action="store_true", help="run exact explicit unit selectors only")
    args = parser.parse_args()
    return 0 if run(Path.cwd(), args.output, args.linked_only) else 1


if __name__ == "__main__":
    raise SystemExit(main())
