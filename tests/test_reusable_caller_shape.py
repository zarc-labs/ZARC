# SPDX-License-Identifier: Apache-2.0
"""Regression gate for the reusable-workflow caller zero-job failure class.

A job that calls a reusable workflow may carry only uses/with/secrets/needs/if/
name. Any extra key (the observed defect was timeout-minutes) makes the whole
workflow file fail GitHub Actions validation, and every run of that workflow
then completes as a zero-job "failure" with the 'workflow file issue'
signature. That is exactly the recurring failure seen at 0f14b370/5e77dc0a
(runs 50112552443, 50111460046, ...), root-caused and repaired in 75af357d.
This gate keeps the class from returning: it validates every workflow file in
the narrow repository layout and proves the validator rejects broken input.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"

# The complete set of keys a reusable-workflow caller job may carry.
ALLOWED_CALLER_KEYS = {"uses", "with", "secrets", "needs", "if", "name"}

JOB_HEADER = re.compile(r"  ([A-Za-z0-9_-]+):")
JOB_KEY = re.compile(r"    ([A-Za-z0-9_-]+):")


def job_blocks(source):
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
        match = JOB_HEADER.fullmatch(line)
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


def caller_violations(source):
    """Every disallowed key on a job that calls a reusable workflow."""
    violations = []
    for job, lines in job_blocks(source).items():
        if not any(line.startswith("    uses:") for line in lines):
            continue
        for line in lines:
            match = JOB_KEY.match(line)
            if match and match[1] not in ALLOWED_CALLER_KEYS:
                violations.append((job, match[1]))
    return violations


class ReusableCallerShapeTests(unittest.TestCase):
    def test_every_real_workflow_caller_job_is_conformant(self):
        violations = []
        for path in sorted(WORKFLOWS.glob("*.yml")):
            with self.subTest(workflow=path.name):
                violations.extend((path.name, job, key)
                                  for job, key in caller_violations(
                                      path.read_text(encoding="utf-8")))
        self.assertEqual(violations, [])

    def test_timeout_minutes_on_a_caller_job_is_rejected(self):
        broken = """\
name: Broken caller
on: workflow_dispatch
permissions:
  contents: read
jobs:
  test:
    timeout-minutes: 10
    uses: ./.github/workflows/reusable.yml
    with:
      selection: all
"""
        self.assertEqual(caller_violations(broken), [("test", "timeout-minutes")])

    def test_runs_on_and_steps_on_a_caller_job_are_rejected(self):
        broken = """\
name: Broken caller
on: workflow_dispatch
jobs:
  mix:
    runs-on: ubuntu-latest
    uses: ./.github/workflows/reusable.yml
    steps:
      - run: echo nope
"""
        self.assertEqual(caller_violations(broken),
                         [("mix", "runs-on"), ("mix", "steps")])

    def test_a_conformant_caller_job_passes(self):
        conformant = """\
name: Good caller
on: workflow_dispatch
jobs:
  test:
    name: Delegated gate
    needs: other
    if: always()
    uses: ./.github/workflows/reusable.yml
    with:
      selection: all
    secrets:
      token: x
"""
        self.assertEqual(caller_violations(conformant), [])

    def test_unsupported_layout_is_refused_not_skipped(self):
        with self.assertRaises(ValueError):
            caller_violations("name: No jobs\non: workflow_dispatch\n")


if __name__ == "__main__":
    unittest.main()
