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


def is_reusable_workflow(ref):
    """True for a `uses:` of another repository's *workflow file*, not of an action.

    A reusable-workflow call and an action call are different supply-chain objects: the
    first runs a pipeline someone else owns, the second runs a versioned step. Treating
    them alike would either let a new third-party org hide behind the word "workflow" or
    force an organisation-owned review to be recorded as an action, so the two are
    classified here and constrained separately below.
    """
    return ref.split("@", 1)[0].lower().endswith((".yml", ".yaml"))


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
        #
        # Scoped to actions, not to every `uses:`: a reusable-workflow call is a different
        # object and gets its own allowlist in test_reusable_workflow_calls..., so widening
        # this set to accommodate one would stop this assertion from describing actions.
        owners = sorted({ref.split("@")[0].split("/")[0]
                         for _, ref in self.refs if not is_reusable_workflow(ref)})
        self.assertEqual(owners, ["actions"])

    def test_reusable_workflow_calls_are_pinned_org_owned_and_narrow(self):
        # Deliberately allowlisted: `.github/workflows/shared-free-quality-review.yml`
        # delegates to the organisation-owned advisory review in zarc-labs/.github. The
        # allowance is narrow on purpose - the same full-SHA pin the actions get, one
        # revision per referenced repository, a repository inside the zarc-labs org, and a
        # path inside that repository's own `.github/workflows/` directory - so this cannot
        # be used to run arbitrary external YAML or to float to a moving branch.
        reusable = [(name, ref) for name, ref in self.refs if is_reusable_workflow(ref)]
        unpinned = sorted({ref for _, ref in reusable if not SHA_PIN.match(ref)})
        self.assertEqual(unpinned, [], f"unpinned reusable workflow calls: {unpinned}")
        orgs = sorted({ref.split("@")[0].split("/")[0] for _, ref in reusable})
        self.assertEqual(orgs, ["zarc-labs"], f"unexpected reusable workflow owners: {orgs}")
        repositories = {}
        for _, ref in reusable:
            path, _, revision = ref.partition("@")
            segments = path.split("/")
            repositories.setdefault("/".join(segments[:2]), set()).add(revision)
        floating = {repo: sorted(revs) for repo, revs in repositories.items() if len(revs) > 1}
        self.assertEqual(floating, {}, f"workflow reused at more than one revision: {floating}")
        misplaced = sorted(ref for _, ref in reusable
                           if "/.github/workflows/" not in ref.split("@", 1)[0])
        self.assertEqual(misplaced, [],
                         f"reusable workflow call outside .github/workflows/: {misplaced}")


if __name__ == "__main__":
    unittest.main()
