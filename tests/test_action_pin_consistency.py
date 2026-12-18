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
        # name shape. Any owner outside the set below still fails here.
        #
        # 2026-12-18 deliberate record for the one admitted non-actions owner, `zarc-labs`,
        # entered with the adoption of the organisation-owned advisory review (PR #1493,
        # owner-authorised the same day). Measured basis at the act: the pinned revision
        # c274b6b43efcc26043f8bc4026ad30e547c53c19 is an ancestor of zarc-labs/.github `main`
        # (01c4d647926e58850015604d4ac96a7f6fc44f86, reached by merged PR #12), and that
        # branch's copy of shared-free-quality-review.yml is byte-identical to the pinned one
        # (both 5190 bytes, sha256 3a31db82a7bc…), so the pin names published default-branch
        # content rather than a stranded branch tip. The workflow it reaches declares
        # `permissions: contents: read`, references only actions/checkout at a full SHA, and
        # executes no code from the reviewed repository. Residual risk, recorded not accepted
        # away: the organisation profile repository is maintained by the same agent identity
        # as this one, so the call is first-party trust and not independent assessment. It is
        # inert to the consolidated verdict, which
        # tests/test_workflow_actions.py now asserts structurally rather than by prose.
        owners = sorted({ref.split("@")[0].split("/")[0] for _, ref in self.refs})
        self.assertEqual(owners, ["actions", "zarc-labs"])

    def test_the_admitted_owner_is_scoped_to_one_repository_and_file(self):
        # The admission above must not be reusable as a general opening for org-owned calls:
        # every non-actions reference has to be the profile repository itself, from the file
        # that was granted the exemption.
        org = [(name, "/".join(ref.split("@")[0].split("/")[:2]))
               for name, ref in self.refs if not ref.split("@")[0].startswith("actions/")]
        self.assertEqual(org, [("shared-free-quality-review.yml", "zarc-labs/.github")])

    def test_the_admitted_call_carries_no_input_or_secret_surface(self):
        # A reusable workflow call inherits secrets only if the caller passes them. Nothing is
        # passed, so the org-side review cannot be handed a credential by a later edit here
        # without failing this assertion alongside test_workflow_actions.
        text = (WORKFLOWS / "shared-free-quality-review.yml").read_text(encoding="utf-8")
        self.assertNotIn("with:", text)
        self.assertNotIn("secrets", text)


if __name__ == "__main__":
    unittest.main()
