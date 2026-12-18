# SPDX-License-Identifier: Apache-2.0
"""Regression gate for third-party action pin consistency.

Every third-party action in this repository is pinned by full commit SHA, which is
the supply-chain posture the review records claim. That claim was only true of the
revision, not of the version: `actions/upload-artifact` had 47 uses at v7.0.2 and one
straggler at v4.6.2, so two different releases of the same action ran in the same
consolidated verdict. One revision per action is now an invariant, and an unpinned
`uses:` cannot be reintroduced either.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
USES = re.compile(r"^\s*(?:-\s+)?uses:\s*([^\s#'\"]+)")
SHA_PIN = re.compile(r"^[^@]+@[0-9a-f]{40}$")


def action_refs():
    """Yield (workflow name, raw uses value) for every non-local action reference."""
    for workflow in sorted(WORKFLOWS.glob("*.yml")):
        for line in workflow.read_text(encoding="utf-8").splitlines():
            match = USES.match(line)
            if match:
                ref = match.group(1)
                if not ref.startswith("./"):
                    yield workflow.name, ref


class ActionPinConsistencyTests(unittest.TestCase):
    def setUp(self):
        self.refs = list(action_refs())
        self.assertTrue(self.refs, "no third-party action references found; discovery broke")

    def test_every_reference_is_pinned_to_a_full_commit_sha(self):
        unpinned = sorted({ref for _, ref in self.refs if not SHA_PIN.match(ref)})
        self.assertEqual(unpinned, [], f"unpinned action references: {unpinned}")

    def test_each_action_uses_exactly_one_revision(self):
        revisions = {}
        for name, ref in self.refs:
            revisions.setdefault(ref.split("@")[0], set()).add((ref, name))
        shared = {
            action: sorted({ref for ref, _ in sites})
            for action, sites in revisions.items()
            if len({ref for ref, _ in sites}) > 1
        }
        self.assertEqual(shared, {}, f"action used at more than one revision: {shared}")

    def test_only_actions_org_is_referenced(self):
        # Adding a new third-party owner is a supply-chain decision, not a routine edit;
        # it needs a deliberate record, so the allowlist is asserted rather than assumed.
        # The owner is the FIRST path segment, not the whole prefix: actions/cache is one
        # repository published as two nested action paths (restore and save), and treating
        # the nesting as a separate owner would let a real new org hide behind the same
        # name shape. A non-actions org still fails here.
        owners = sorted({ref.split("@")[0].split("/")[0] for _, ref in self.refs})
        self.assertEqual(owners, ["actions"])


if __name__ == "__main__":
    unittest.main()
