"""Join one native host test run to the obligations whose links name those tests.

`record-unit-execution` can only join Python selectors, so every obligation whose
candidate link names a C or C++ test stayed "no explicit unit selector" even where
`native-review.yml` compiled and ran that test. The three facts needed to close
that join are produced by the build itself: `compile_commands.json` says which
target compiled the file the link names, `ctest --show-only=json-v1` says which
executable each test runs, and the JUnit report says which tests passed.

A selector whose file no target compiles, or whose target no test runs, is
reported as `NO HOST TARGET` rather than assumed to pass. The exit status is
non-zero only for a failing native test; a file no target compiles is a recorded
route gap, not a failing one.

Run:  python -m engineering evidence native-evidence --build build/native-review-host
"""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
import json
import subprocess
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

LINKS = Path("docs/design/engineering-services/candidate-implementation-links.json")
NATIVE = (".c", ".cc", ".cpp", ".cxx")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def targets(entries):
    """Target -> the source files it compiled, from a CMake compile_commands.json."""
    result = {}
    for entry in entries:
        command = entry.get("command") or " ".join(entry.get("arguments") or [])
        for token in command.split():
            if token.startswith("CMakeFiles/") and ".dir/" in token:
                name = token.split(".dir/")[0].rsplit("/", 1)[-1]
                result.setdefault(name, set()).add(entry["file"])
    return result


def inventory(path):
    """Test name -> executable file name, from `ctest --show-only=json-v1`."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    tests = data.get("tests")
    require(isinstance(tests, list) and tests, "empty native test inventory")
    observed = {}
    for test in tests:
        name, command = test.get("name"), test.get("command")
        require(isinstance(name, str) and name and name not in observed,
                "invalid or repeated native test inventory name")
        require(isinstance(command, list) and command and isinstance(command[0], str)
                and command[0], f"{name}: missing test executable")
        observed[name] = Path(command[0]).name
    return observed


def results(path):
    """Test name -> outcome, from the JUnit report the run wrote."""
    root = ElementTree.parse(path).getroot()
    outcomes = {}
    for case in root.iter("testcase"):
        name = case.get("name")
        require(isinstance(name, str) and name, "invalid native test name")
        if case.find("failure") is not None or case.find("error") is not None:
            outcome = "FAIL"
        elif case.find("skipped") is not None or case.get("status") in {"disabled", "notrun", "not_run"}:
            outcome = "SKIP"
        else:
            outcome = "PASS"
        # A later PASS must never conceal a failed or skipped earlier result.
        severity = {"PASS": 0, "SKIP": 1, "FAIL": 2}
        prior = outcomes.get(name, "PASS")
        outcomes[name] = max((prior, outcome), key=severity.get)
    require(outcomes, "empty native test report")
    return outcomes


def declared(links):
    """Obligation -> the native test selectors its candidate link declares."""
    result = {}
    for link in links:
        refs = [ref for ref in link.get("workflow_test_refs") or []
                if str(ref.get("test_path", "")).endswith(NATIVE)]
        if refs:
            result[link["requirement_id"]] = refs
    return result


def resolve(ref, target_sources, executables, outcomes):
    """One declared selector -> the test that runs its file and what that test did."""
    path = ref["test_path"]
    owners = sorted(name for name, sources in target_sources.items()
                    if any(source.replace("\\", "/").endswith("/" + path) for source in sources))
    if not owners:
        return "NO HOST TARGET", ""
    tests = sorted(name for name, executable in executables.items() if executable in owners)
    if not tests:
        return "NO HOST TEST", ""
    states = [outcomes.get(name, "NOT RUN") for name in tests]
    for state in ("FAIL", "NOT RUN", "SKIP"):
        if state in states:
            return state, ", ".join(tests)
    return "PASS", ", ".join(tests)


def join(refs, target_sources, executables, outcomes):
    """Obligation -> the state of every native selector its link declares."""
    return {requirement_id: [{"test_path": ref["test_path"], "state": state, "tests": tests}
                             for ref, (state, tests) in
                             ((ref, resolve(ref, target_sources, executables, outcomes))
                              for ref in entries)]
            for requirement_id, entries in refs.items()}


def summarise(rows):
    """The obligation is as weak as its weakest declared selector."""
    states = [item["state"] for items in rows.values() for item in items]
    if not states:
        return {}
    return dict(Counter(states))


def render(revision, rows, tests_seen):
    lines = ["# Native host execution evidence", "",
             f"Revision: `{revision}`",
             f"Native tests observed: {tests_seen}", "",
             "| Evidence state | Declared selectors |", "| --- | --- |"]
    lines += [f"| {state} | {count} |" for state, count in sorted(summarise(rows).items())]
    passing = sorted(requirement_id for requirement_id, items in rows.items()
                     if items and all(item["state"] == "PASS" for item in items))
    lines += ["", f"Obligations whose every declared native selector passed: {len(passing)} of {len(rows)}.",
              "", "## Obligations", "", "| Obligation | Path | State | Test |", "| --- | --- | --- | --- |"]
    lines += [f"| {requirement_id} | `{item['test_path']}` | {item['state']} | {item['tests']} |"
              for requirement_id in sorted(rows) for item in rows[requirement_id]]
    lines += ["", "## Reading", "",
              "- `NO HOST TARGET` means no target in this build compiled the file the link names:",
              "  the register points at a test the host build does not run.",
              "- A profile, header fragment or target-simulator fixture is not a host test; those",
              "  routes stay with the workflow that runs them and are not joined here.",
              "- Native host execution is not target execution, hardware qualification or acceptance.",
              ""]
    return "\n".join(lines)


def run(build, revision, summary=None, links=None):
    build = Path(build)
    for name in ("compile_commands.json", "ctest-tests.json", "junit.xml"):
        require((build / name).is_file(),
                f"no {name} in {build}: the native build did not record the run")
    target_sources = targets(json.loads((build / "compile_commands.json").read_text(encoding="utf-8")))
    executables = inventory(build / "ctest-tests.json")
    outcomes = results(build / "junit.xml")
    if links is None:
        links = json.loads((Path(__file__).resolve().parents[4] / LINKS).read_text(encoding="utf-8"))["links"]
    rows = join(declared(links), target_sources, executables, outcomes)
    text = render(revision, rows, len(outcomes))
    print(text)
    if summary:
        Path(summary).write_text(text, encoding="utf-8")
    failing = sorted(requirement_id for requirement_id, items in rows.items()
                     if any(item["state"] == "FAIL" for item in items))
    if failing:
        print("failing native selectors: " + ", ".join(failing))
    return 1 if failing else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, required=True, help="CTest build directory")
    parser.add_argument("--commit", default=None)
    parser.add_argument("--summary", type=Path, default=None)
    args = parser.parse_args(argv)
    revision = args.commit or subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=Path(__file__).resolve().parents[4], text=True).strip()
    return run(args.build, revision, args.summary)


if __name__ == "__main__":
    raise SystemExit(main())
