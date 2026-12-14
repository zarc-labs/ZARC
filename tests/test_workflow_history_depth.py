"""Jobs that resolve recorded revisions must be given the revisions to resolve."""
# SPDX-License-Identifier: MIT
import re
from pathlib import Path
import unittest

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"

# `simulation/evidence-claims.json` binds claims to git revisions and the register gate proves
# each one resolves. A default depth-1 checkout has not fetched those commits, so the gate reports
# a claim as unresolvable when the real defect is the checkout. This has now happened in both
# repositories, so the pairing is gated instead of left to whoever notices.
NEEDS_HISTORY = re.compile(r"discover\s+-s\s+tests/simulation|test_simulation_evidence_claims")
JOB = re.compile(r"^  ([A-Za-z0-9_-]+):[ \t]*$", re.M)
STEP = re.compile(r"^\s*- ")
CHECKOUT = "actions/checkout@"
FULL_HISTORY = re.compile(r"^\s*fetch-depth:\s*0\s*(?:#.*)?$", re.M)


def job_blocks(text):
    """Each top-level entry of the `jobs:` mapping, by name and body."""
    marker = re.search(r"^jobs:[ \t]*$", text, re.M)
    if not marker:
        return []
    body = text[marker.end():]
    bounds = [(match.group(1), match.start()) for match in JOB.finditer(body)]
    tail = [(0, len(body))]
    return [(name, body[start:bounds[index + 1][1] if index + 1 < len(bounds) else tail[0][1]])
            for index, (name, start) in enumerate(bounds)]


def checkout_options(block):
    """The `with:` payload of every checkout step in a job body."""
    lines = block.splitlines()
    payloads = []
    for index, line in enumerate(lines):
        if CHECKOUT not in line:
            continue
        payload = []
        for follow in lines[index + 1:]:
            if STEP.match(follow):
                break
            payload.append(follow)
        payloads.append("\n".join(payload))
    return payloads


def findings(text, label):
    """(offenders, examined) for one workflow document."""
    offenders, examined = [], 0
    for name, block in job_blocks(text):
        if not NEEDS_HISTORY.search(block):
            continue
        examined += 1
        if not any(FULL_HISTORY.search(payload) for payload in checkout_options(block)):
            offenders.append(f"{label}:{name}")
    return offenders, examined


class WorkflowHistoryDepthTests(unittest.TestCase):
    def read(self, path):
        return path.read_text(encoding="utf-8-sig")

    def test_the_rules_are_actually_applied(self):
        total = sum(findings(self.read(path), path.name)[1]
                    for path in sorted(WORKFLOWS.glob("*.yml")))
        self.assertGreater(total, 6, "the gate found almost nothing to check; the pattern is stale")

    def test_no_workflow_resolves_revisions_from_a_truncated_checkout(self):
        offenders = []
        for path in sorted(WORKFLOWS.glob("*.yml")):
            offenders.extend(findings(self.read(path), path.name)[0])
        self.assertEqual(offenders, [])

    def test_a_shallow_checkout_for_the_register_suite_is_reported(self):
        text = """jobs:
  host:
    steps:
      - uses: actions/checkout@0000000000000000000000000000000000000000
        with:
          persist-credentials: false
          fetch-depth: 1
      - run: python3 -m unittest discover -s tests/simulation -t . -v
"""
        self.assertEqual(findings(text, "fixture.yml"), (["fixture.yml:host"], 1))

    def test_a_sibling_job_with_full_history_does_not_excuse_a_shallow_one(self):
        text = """jobs:
  qualified:
    steps:
      - uses: actions/checkout@0000000000000000000000000000000000000000
        with:
          fetch-depth: 0
      - run: python3 -m unittest discover -s tests/simulation -t . -v
  host:
    steps:
      - uses: actions/checkout@0000000000000000000000000000000000000000
        with:
          persist-credentials: false
      - run: python3 -m unittest tests.simulation.test_simulation_evidence_claims
"""
        offenders, examined = findings(text, "fixture.yml")
        self.assertEqual(offenders, ["fixture.yml:host"])
        self.assertEqual(examined, 2)

    def test_an_unrelated_suite_is_not_required_to_fetch_history(self):
        # Without this, the rule would be a blanket "always fetch everything" and would say
        # nothing about the pairing it exists to enforce.
        text = """jobs:
  docs:
    steps:
      - uses: actions/checkout@0000000000000000000000000000000000000000
        with:
          persist-credentials: false
      - run: python3 -m unittest tests.test_publication_consistency
"""
        self.assertEqual(findings(text, "fixture.yml"), ([], 0))


class ShallowCheckoutMessageTests(unittest.TestCase):
    def test_an_unresolved_revision_names_the_checkout_as_a_possible_cause(self):
        from engineering.tooling.simulation import simulation_evidence_claims as register
        with unittest.mock.patch.object(register, "revision_resolves", return_value=False), \
                unittest.mock.patch.object(register, "shallow_checkout", return_value=True):
            errors = register.validate_binding(
                {"id": "b1", "retention": "external", "run_id": "123456",
                 "revision": "0123456789abcdef0123456789abcdef01234567",
                 "workflow": ".github/workflows/x.yml", "url": "https://x/actions/runs/123456"},
                Path("."), {}, {})
        self.assertTrue(any("does not resolve to a commit" in error and "shallow" in error
                            for error in errors), errors)

    def test_a_full_checkout_is_still_reported_without_a_shallow_caveat(self):
        from engineering.tooling.simulation import simulation_evidence_claims as register
        with unittest.mock.patch.object(register, "revision_resolves", return_value=False), \
                unittest.mock.patch.object(register, "shallow_checkout", return_value=False):
            errors = register.validate_binding(
                {"id": "b2", "retention": "external", "run_id": "123456",
                 "revision": "0123456789abcdef0123456789abcdef01234567",
                 "workflow": ".github/workflows/x.yml", "url": "https://x/actions/runs/123456"},
                Path("."), {}, {})
        self.assertTrue(any("does not resolve to a commit" in error for error in errors), errors)
        self.assertFalse(any("shallow" in error for error in errors), errors)


if __name__ == "__main__":
    unittest.main()
