# SPDX-License-Identifier: Apache-2.0
"""Regression gate for the offline-gate selection triplicate.

``verify-offline-review-gates.yml`` is one reusable workflow that carries eleven
named gate jobs plus an ``all`` selection. The same twelve names are written in
three places in that file - the ``workflow_dispatch`` choice list, the
``admit-selection`` case pattern, and the per-job ``if: inputs.selection ==``
guards - and five standalone ``workflow_dispatch`` wrappers pass one of those
names each. The dangerous direction is silent: an option that no job guards runs
nothing and reports success, while a job guard with no option is only reachable
by API dispatch. This test pins the three copies and the wrappers to each other.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
TARGET = WORKFLOWS / "verify-offline-review-gates.yml"
WRAPPERS = (
    "verify-free-quota-gate.yml",
    "verify-hosting-capacity.yml",
    "verify-outreach-review.yml",
    "verify-physical-readiness-inventory.yml",
    "verify-profiling-capture-integration.yml",
)
JOB_IF = re.compile(r"inputs\.selection\s*==\s*'([a-z0-9-]+)'")
JOB_ID = re.compile(r"^  ([a-z0-9-]+):\s*$")
OPTION = re.compile(r"^          - ([a-z0-9-]+)\s*$")


def selection_options(text):
    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line == "        options:")
    except StopIteration:
        raise AssertionError("no workflow_dispatch selection choice list found") from None
    names = []
    for line in lines[start + 1:]:
        match = OPTION.match(line)
        if match:
            names.append(match.group(1))
        elif line.strip() and not line.startswith("          "):
            break
    return names


def admitted_selections(text):
    match = re.search(r'case "\$SELECTION" in\n\s+([^&]*?)\) ;;', text)
    if not match:
        raise AssertionError("no admit-selection case pattern found")
    return [name for name in match.group(1).strip().split("|") if name]


def guarded_selections(text):
    """Map each job id to the selection names its ``if:`` guard enables."""
    guards = {}
    current = None
    for line in text.splitlines():
        job = JOB_ID.match(line)
        if job:
            current = job.group(1)
            continue
        if current and re.match(r"^\s+if:", line):
            names = JOB_IF.findall(line)
            if names:
                guards.setdefault(current, set()).update(names)
    return guards


class OfflineGateSelectionParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = TARGET.read_text(encoding="utf-8")
        cls.options = selection_options(cls.text)
        cls.admitted = admitted_selections(cls.text)
        cls.guards = guarded_selections(cls.text)

    def test_the_three_selection_copies_are_identical(self):
        self.assertEqual(sorted(set(self.options)), sorted(self.admitted))
        self.assertEqual(len(self.options), len(set(self.options)), "duplicate dispatch option")
        guarded = set().union(*self.guards.values())
        self.assertEqual(sorted(set(self.options)), sorted(guarded))

    def test_every_named_selection_has_a_job(self):
        job_ids = set(self.guards)
        orphaned = [
            name for name in set(self.options) - {"all"}
            if name not in job_ids or "all" not in self.guards.get(name, set())
        ]
        # Each named selection must guard exactly the job that carries its name,
        # plus that job must also run under "all"; a dispatch option with no job
        # would report a green run that executed nothing.
        self.assertEqual(orphaned, [], f"selections with no matching job: {orphaned}")

    def test_wrappers_pass_an_admitted_selection(self):
        for name in WRAPPERS:
            with self.subTest(wrapper=name):
                text = (WORKFLOWS / name).read_text(encoding="utf-8")
                passed = re.findall(r"^\s+selection:\s*([a-z0-9-]+)\s*$", text, re.MULTILINE)
                self.assertEqual(len(passed), 1, f"{name} passes {len(passed)} selections")
                self.assertIn(passed[0], self.admitted)
                self.assertNotEqual(passed[0], "all", f"{name} must select one gate, not the union")
                self.assertEqual(passed[0], name.rsplit(".", 1)[0],
                                 f"{name} must select the gate it is named after")


if __name__ == "__main__":
    unittest.main()
