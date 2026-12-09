"""Regression tests for workflow action pins."""
import unittest

from engineering.tooling.verification.verify_workflow_actions import mutable_references


class WorkflowActionTests(unittest.TestCase):
    def test_pins_and_local_dependencies_are_allowed(self):
        commit = "1" * 40
        digest = "2" * 64
        source = f'''      - uses: actions/checkout@{commit} # release
        uses: "docker://registry.example/tool@sha256:{digest}"
        uses: ./.github/actions/local
'''
        self.assertEqual(list(mutable_references(source)), [])

    def test_tags_and_missing_references_are_reported(self):
        self.assertEqual(list(mutable_references("- uses: actions/checkout@v4\n  uses: docker://vendor/image")),
                         [(1, "actions/checkout@v4"), (2, "docker://vendor/image")])
