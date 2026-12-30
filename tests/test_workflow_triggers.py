"""Check literal tracked path references against workflow trigger filters."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"

# Only tracked source areas are matched. Host-provided inputs live under
# $RUNNER_TEMP or $GITHUB_WORKSPACE and carry a `$`, so they fall outside this.
REFERENCE = re.compile(
    r"(?<![\w/{.$-])((?:src|tests|simulation|docs|interfaces|website|\.github)/[\w./-]*[\w/])")


def path_filters(text):
    """All pull-request and push filters of a workflow; None when it filters nothing."""
    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.rstrip() == "on:")
    except StopIteration:
        return None
    filters, in_paths = [], False
    for line in lines[start + 1:]:
        if line and not line.startswith(" "):
            break
        stripped = line.strip()
        if stripped.endswith("paths:"):
            in_paths = True
            continue
        if in_paths:
            match = re.fullmatch(r"-\s+'([^']+)'", stripped)
            if match:
                filters.append(match.group(1))
            else:
                in_paths = False
    return filters or None


def covered(path, patterns):
    for pattern in patterns:
        # `dir/**` also covers the directory itself, which is how commands tend
        # to name it (`python3 simulation/.../target-boot/run.py`).
        base = pattern[:-3] if pattern.endswith("/**") else pattern.rstrip("/")
        if path == base or path.startswith(base + "/"):
            return True
        regex = (re.escape(pattern).replace(r"\*\*/", "(?:.*/)?")
                 .replace(r"\*\*", ".*").replace(r"\*", "[^/]*"))
        if re.fullmatch(regex, path):
            return True
    return False


def referenced(text):
    """Repository paths named by the commands the workflow runs."""
    names = set()
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#") or stripped.startswith("- '"):
            continue
        for match in REFERENCE.finditer(line):
            names.add(match.group(1).rstrip(".,:"))
    return names


class WorkflowTriggerTests(unittest.TestCase):
    def test_executed_paths_are_inside_the_workflows_own_filters(self):
        # A workflow that executes a file but does not trigger on it re-runs a
        # stale command after that file changes, and reports the earlier result.
        violations = []
        for workflow in sorted(WORKFLOWS.glob("*.yml")):
            text = workflow.read_text(encoding="utf-8")
            filters = path_filters(text)
            if filters is None:
                continue
            for path in sorted(referenced(text)):
                if (ROOT / path).exists() and not covered(path, filters):
                    violations.append(f"{workflow.name}: {path}")
        self.assertEqual(violations, [])

    def test_filter_scan_detects_filtered_workflow_and_rejects_uncovered_paths(self):
        fixture = """on:
  pull_request:
    paths:
      - 'simulation/virtual-lab/**'
      - '.github/scripts/install-native-host-tools.sh'
jobs:
  host:
    runs-on: ubuntu-latest
    steps:
      - run: python3 simulation/virtual-lab/verification/test_p01_images.py
"""
        filters = path_filters(fixture)
        self.assertIsNotNone(filters)
        self.assertTrue(covered("simulation/virtual-lab/verification/test_p01_images.py", filters))
        self.assertTrue(covered(".github/scripts/install-native-host-tools.sh", filters))
        self.assertFalse(covered("docs/glossary.md", filters))
        self.assertIn("simulation/virtual-lab/verification/test_p01_images.py", referenced(fixture))

    def test_consolidated_entrypoint_reaches_target_boot_without_path_filters(self):
        entry = (WORKFLOWS / "main-verification.yml").read_text(encoding="utf-8")
        trigger = entry.split("permissions:", 1)[0]
        self.assertIn("  push:\n    branches: [main]", trigger)
        # Estate CI model (2026-12): per-PR verification was stopped in favour of
        # one consolidated run on push to main; the trigger shape below is the
        # reviewed successor of the original pull_request assertion. The
        # substantive claims of this test (no path filters, target-boot reached
        # through the call graph) are unchanged.
        self.assertIn("  workflow_dispatch:", trigger)
        self.assertNotIn("pull_request", trigger)
        self.assertNotIn("paths:", trigger)
        self.assertNotIn("paths-ignore:", trigger)
        self.assertIn("uses: ./.github/workflows/verify-vhl-target-boot.yml", entry)
        boot = (WORKFLOWS / "verify-vhl-target-boot.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_call", boot.split("permissions:", 1)[0])
        self.assertIsNone(path_filters(boot))
        for path in (".github/scripts/install-native-host-tools.sh",
                     "simulation/virtual-lab/verification/test_p01_images.py"):
            self.assertTrue((ROOT / path).is_file(), path)

    def test_no_workflow_discards_an_in_flight_verdict(self):
        """A cancelled consolidated run leaves the promoted commit with no verdict at all.

        Measured on 2026-12-18: 22 of the last 25 `Consolidated main verification`
        runs ended `cancelled`, because each push to `main` superseded the run still
        in flight. `publish-engineering-portal.yml`, `smoke-test.yml`,
        `verify-renode.yml`, `verify-vehicle-demonstrator.yml` and
        `verify-vhl-target-boot.yml` already use `cancel-in-progress: false`, so this
        holds the one remaining workflow to the repository's own convention.

        Corrected 2026-12-29: that convention alone was not enough, because
        `cancel-in-progress: false` protects only a run that has already started. A
        concurrency group keeps at most one *queued* run, so each new push to `main`
        discarded the previous queued run. Seven runs on 2026-12-29 ended `cancelled`
        with zero jobs dispatched, each cancellation landing 1-2s after the next run's
        creation, while the single run that had already dispatched jobs survived. With
        queue latency around 40 minutes against a burst merging every 7-15 minutes, a
        ref-scoped group left `main` with no completed verdict. The group is therefore
        revision-scoped, as `verify-renode-peripherals.yml` already is.
        """
        offenders = sorted(path.name for path in WORKFLOWS.glob("*.yml")
                           if re.search(r"^\s*cancel-in-progress:\s*true\s*$",
                                        path.read_text(encoding="utf-8"), re.M))
        self.assertEqual([], offenders,
                         "a workflow cancels in-flight runs, so a commit can reach main "
                         "with no completed verification and no recorded reason")
        entry = (WORKFLOWS / "main-verification.yml").read_text(encoding="utf-8")
        self.assertIn("  cancel-in-progress: false", entry)
        block = re.search(r"^concurrency:\n((?:[ \t].*\n)+)", entry, re.M)
        self.assertIsNotNone(block, "the consolidated workflow lost its concurrency block")
        group = re.search(r"^[ \t]+group:[ \t]*(.+?)[ \t]*$", block.group(1), re.M)
        self.assertIsNotNone(group, "the concurrency block declares no group")
        self.assertIn("github.sha", group.group(1),
                      "a ref-scoped group discards the queued run on the next push, so a "
                      "revision can reach main with no verdict; the group must be per revision")
        self.assertNotIn("github.ref", group.group(1),
                         "the group is scoped by both ref and revision, which keeps the "
                         "supersession behaviour the 2026-12-29 measurement exposed")
        # The 2026-12-18 fix must not be quietly reverted while the group is being changed.
        self.assertFalse(re.search(r"^[ \t]+cancel-in-progress:[ \t]*true", block.group(1), re.M))


if __name__ == "__main__":
    unittest.main()
