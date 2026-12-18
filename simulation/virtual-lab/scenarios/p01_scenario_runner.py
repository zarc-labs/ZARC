"""Bind P01 scenario steps to retained native evidence; never infer a verdict.

Each step may declare an `observation` binding: a relative artifact glob under
--evidence plus either a firmware UART marker or a Robot test name. A step is
PASS only when a retained artifact actually records it, FAIL when retained
evidence contradicts it, and NOT_RUN when the artifact or record is absent, the
recorded Robot test was skipped, or the step is unbound. This tool cannot execute
firmware, promote acceptance, or close a requirement.
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import csv
import fnmatch
import hashlib
import json
import ntpath
import os
import posixpath
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[3]
CONTROLLED = ROOT / "docs/requirements/5.0.0"
MAX_ARTIFACT = 16 * 1024 * 1024
STEP_FIELDS = ("action", "expected")


class AbsentEvidence(Exception):
    """No retained artifact matches the binding, so nothing was observed."""


def fail(condition, reason):
    if not condition:
        raise ValueError(reason)


def controlled_ids():
    ids = set()
    with (CONTROLLED / "requirements.csv").open(encoding="utf-8-sig", newline="") as stream:
        ids |= {row["ID"] for row in csv.DictReader(stream)}
    with (CONTROLLED / "clauses.csv").open(encoding="utf-8-sig", newline="") as stream:
        ids |= {row["Clause_ID"] for row in csv.DictReader(stream)}
    fail(ids, "controlled register is empty")
    return ids


def sha256(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def relative(path, evidence):
    return path.relative_to(evidence).as_posix()


class EvidenceIndex(list):
    """The discovered file list, plus each path's evidence-relative name.

    A retained CI `build` tree holds the whole buildroot and toolchain output, so
    resolving bindings by recomputing relative paths once per binding costs more
    than the observations themselves. The names are derived during the single walk
    and reused by every binding; the list stays an ordinary ordered list of paths,
    so callers that build their own list still resolve through the slow path.
    """

    names = ()


def discover(evidence):
    """Index regular evidence files so bindings resolve against disk."""
    evidence = Path(evidence)
    found = []
    names = []
    directories = [evidence]
    while directories:
        current = directories.pop()
        try:
            entries = list(os.scandir(current))
        except OSError:
            continue
        for entry in entries:
            if entry.is_symlink():
                continue
            if entry.is_dir(follow_symlinks=False):
                directories.append(Path(entry.path))
                continue
            if not entry.is_file(follow_symlinks=False):
                continue
            try:
                size = entry.stat(follow_symlinks=False).st_size
            except OSError:
                continue
            if not size or size > MAX_ARTIFACT:
                continue
            path = Path(entry.path)
            found.append(path)
            names.append(path.relative_to(evidence).as_posix())
    pairs = sorted(zip(found, names), key=lambda pair: pair[0])
    index = EvidenceIndex(path for path, _ in pairs)
    index.names = tuple(name for _, name in pairs)
    return index


def matching(files, evidence, pattern):
    # Reject absolute and traversal forms on every host, because a POSIX-looking
    # path is not absolute under Windows path rules but still names an escape.
    if not isinstance(pattern, str) or not pattern or posixpath.isabs(pattern) \
            or ntpath.isabs(pattern) or ".." in PurePosixPath(pattern).parts:
        raise ValueError("binding artifact must be a relative glob: " + repr(pattern))
    names = getattr(files, "names", ())
    if len(names) == len(files):
        return [path for path, name in zip(files, names)
                if fnmatch.fnmatch(name, pattern)
                or fnmatch.fnmatch(name, "*/" + pattern)]
    return sorted(p for p in files
                  if fnmatch.fnmatch(relative(p, evidence), pattern)
                  or fnmatch.fnmatch(relative(p, evidence), "*/" + pattern))


def read_text(path):
    try:
        return path.read_text(encoding="utf-8", errors="strict")
    except UnicodeDecodeError:
        return None


def observe_uart(files, evidence, binding):
    """Require a firmware marker line in a retained native capture."""
    compiled = re.compile(binding["pattern"])
    candidates = matching(files, evidence, binding["artifact"])
    if not candidates:
        raise AbsentEvidence(f"no retained artifact matches {binding['artifact']}")
    texts = {path: read_text(path) for path in candidates}
    readable = [path for path in candidates if texts[path] is not None]
    fail(readable, f"retained artifacts are not text captures: {binding['artifact']}")
    hits = []
    for path in readable:
        artifact = relative(path, evidence)
        for line in texts[path].splitlines():
            if compiled.fullmatch(line.strip()):
                hits.append({"artifact": artifact, "sha256": sha256(path), "line": line.strip()})
    fail(hits, f"no retained native line matches {binding['pattern']!r} "
               f"in {binding['artifact']}")
    return {"kind": "UART_MARKER", "pattern": binding["pattern"], "captures": len(readable),
            "matches": len(hits), "observations": hits[:5]}


def robot_tests(path):
    raw = read_text(path)
    fail(raw is not None, f"Robot report is not text: {path}")
    fail("<!DOCTYPE" not in raw and "<!ENTITY" not in raw, "unexpected XML declaration")
    root = ET.fromstring(raw)
    fail(root.tag == "robot", f"not a Robot result: {path}")
    passed, skipped, failed = set(), set(), set()
    for case in root.iter("test"):
        status = case.find("status")
        if status is None:
            continue
        name = case.get("name")
        verdict = status.get("status")
        if verdict == "PASS":
            passed.add(name)
        elif verdict == "SKIP":
            # A skipped test observed nothing, so it is neither a pass nor a
            # contradiction of the retained evidence.
            skipped.add(name)
        else:
            failed.add(name)
    return passed, skipped, failed


def observe_robot(files, evidence, binding):
    """Require a named test to appear as PASS in a retained Robot report."""
    reports = [p for p in matching(files, evidence, binding["artifact"])
               if p.name == "robot_output.xml"]
    if not reports:
        raise AbsentEvidence(f"no retained Robot report matches {binding['artifact']}")
    name = binding["test"]
    skipped = False
    for path in reports:
        passed, skipped_tests, failed = robot_tests(path)
        if name in passed:
            return {"kind": "ROBOT_TEST", "test": name,
                    "artifact": relative(path, evidence), "sha256": sha256(path),
                    "passing_tests": len(passed), "skipped_tests": len(skipped_tests),
                    "failing_tests": len(failed)}
        if name in failed:
            raise ValueError(f"retained Robot test did not pass: {name}")
        skipped = skipped or name in skipped_tests
    if skipped:
        raise AbsentEvidence(f"retained Robot test was skipped, so it records nothing: {name}")
    raise AbsentEvidence(f"no retained report records the test {name}")


OBSERVERS = {"uart_marker": observe_uart, "robot_test": observe_robot}


def run_step(step, files, evidence):
    """Return one step outcome. Absence of a binding is NOT_RUN, never PASS."""
    outcome = {field: step[field] for field in STEP_FIELDS}
    binding = step.get("observation")
    if binding is None:
        return {**outcome, "verdict": "NOT_RUN", "reason": "UNBOUND_STEP"}
    observer = OBSERVERS.get(binding.get("kind")) if isinstance(binding, dict) else None
    if observer is None:
        return {**outcome, "verdict": "ERROR",
                "reason": f"unsupported observation: {binding!r}"}
    try:
        evidence_record = observer(files, evidence, binding)
    except AbsentEvidence as error:
        return {**outcome, "verdict": "NOT_RUN", "reason": str(error), "binding": binding}
    except (OSError, ValueError, KeyError, TypeError, re.error, ET.ParseError) as error:
        return {**outcome, "verdict": "FAIL", "reason": str(error), "binding": binding}
    return {**outcome, "verdict": "PASS", "binding": binding, "evidence": evidence_record}


def classify(steps):
    verdicts = {step["verdict"] for step in steps}
    if not steps:
        return "NOT_RUN"
    if {"ERROR", "FAIL"} & verdicts:
        return "FAIL"
    return "NOT_RUN" if "NOT_RUN" in verdicts else "PASS"


def provenance(files, evidence, commit):
    """Bind the tree to a revision-stamped CI evidence directory when present."""
    stamped = [p for p in files if p.name == "source-commit.txt"
               and (read_text(p) or "").strip() == commit]
    if stamped:
        return "REVISION_STAMPED", sorted(relative(p, evidence) for p in stamped)
    return "UNTRACED", []


def run(scenario_path, files, evidence, known, commit):
    scenario = json.loads(scenario_path.read_text(encoding="utf-8"))
    sid = scenario.get("id")
    fail(isinstance(sid, str) and re.fullmatch(r"SCN-[A-Z]+-\d{3}", sid),
         f"{scenario_path.name}: invalid scenario id")
    refs = scenario.get("requirements")
    fail(isinstance(refs, list) and refs, f"{sid}: no requirement context")
    unknown = sorted(set(refs) - known)
    fail(not unknown, f"{sid}: identifiers absent from the controlled register: {unknown}")
    steps = scenario.get("steps", [])
    for step in steps:
        for field in STEP_FIELDS:
            fail(isinstance(step.get(field), str) and step[field], f"{sid}: step missing {field}")
    outcomes = [run_step(step, files, evidence) for step in steps]
    observed = sum(1 for step in outcomes if step["verdict"] == "PASS")
    return {"schema": "zarc.vhl-scenario-observation/1", "id": sid,
            "name": scenario.get("name"), "source_commit": commit,
            "scenario_file": scenario_path.name, "requirements": sorted(refs),
            "declared_status": scenario.get("status", "DEFINED"), "environment": "SIL",
            "observation_verdict": classify(outcomes), "steps_bound": observed,
            "steps_total": len(outcomes), "steps": outcomes,
            "acceptance": "NOT RUN", "verification_disposition": "NOT RUN",
            "limitation": "A bound observation records only that a retained native artifact "
                          "contains the expected marker. It is not an acceptance decision, a "
                          "physical measurement, or an independent disposition."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenarios", type=Path,
                        default=ROOT / "simulation/virtual-lab/scenarios")
    parser.add_argument("--evidence", type=Path, required=True,
                        help="Retained native evidence tree, e.g. the downloaded build directory")
    parser.add_argument("--commit", help="Defaults to git rev-parse HEAD")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("select", nargs="*", help="Scenario file names; default all p01-*.json")
    args = parser.parse_args()
    evidence = args.evidence.resolve(strict=True)
    fail(evidence.is_dir(), "--evidence must be a directory")
    commit = args.commit or subprocess.check_output(
        ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    fail(re.fullmatch(r"[0-9a-f]{40}", commit) is not None, "invalid commit")
    started = time.monotonic()
    print(f"Indexing retained evidence under {evidence} ...", flush=True)
    files = discover(evidence)
    print(f"Evidence index complete: {len(files)} retained files in "
          f"{time.monotonic() - started:.1f}s", flush=True)
    known = controlled_ids()
    origin, stamps = provenance(files, evidence, commit)
    names = args.select or sorted(p.name for p in args.scenarios.glob("p01-*.json"))
    fail(names, "no scenario definitions selected")
    results, errors = [], []
    for name in names:
        try:
            results.append(run(args.scenarios / name, files, evidence, known, commit))
        except (OSError, ValueError, KeyError, TypeError) as error:
            errors.append({"scenario_file": name, "error": str(error)})
    passed = [r["id"] for r in results if r["observation_verdict"] == "PASS"]
    not_run = [r["id"] for r in results if r["observation_verdict"] == "NOT_RUN"]
    failed = [r["id"] for r in results if r["observation_verdict"] == "FAIL"]
    report = {"schema": "zarc.vhl-scenario-observations/1", "source_commit": commit,
              "environment": "SIL", "evidence_root": str(evidence), "evidence_files": len(files),
              "evidence_provenance": origin, "provenance_manifests": stamps,
              "scenarios": results, "definition_errors": errors,
              "summary": {"declared": len(names), "observed_pass": len(passed),
                          "not_run": len(not_run), "failed": len(failed), "errors": len(errors),
                          "passed_ids": passed, "not_run_ids": not_run, "failed_ids": failed,
                          "steps_observed": sum(r["steps_bound"] for r in results),
                          "steps_total": sum(r["steps_total"] for r in results)},
              "acceptance": "NOT RUN", "product_acceptance": "NOT RUN",
              "full_virtual_acceptance": "BLOCKED",
              "blockers": ["Steps without a declared observation binding remain NOT RUN.",
                           "Retained evidence covers the selected P01 scope only.",
                           "Obligations scoped P carry physical acceptance criteria.",
                           "Independent review and physical correlation are separate gates."]}
    if origin == "UNTRACED":
        report["blockers"].insert(0, "No retained source-commit manifest matches the requested "
                                     "revision, so this evidence tree is not provenance-bound.")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Scenario observations: {len(passed)} passed, {len(not_run)} NOT RUN, "
          f"{len(failed)} failed, {len(errors)} definition errors; "
          f"provenance {origin}; acceptance NOT RUN")
    if errors:
        return 1
    return 0 if origin == "REVISION_STAMPED" and results and len(passed) == len(results) else 2


if __name__ == "__main__":
    raise SystemExit(main())
