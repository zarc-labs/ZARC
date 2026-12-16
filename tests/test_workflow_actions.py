"""Regression tests for workflow action pins."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering.tooling.verification.verify_workflow_actions import inspect, mutable_references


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

    def test_flow_mapping_reference_is_inspected(self):
        self.assertEqual(list(mutable_references("- {uses: actions/checkout@v4}")),
                         [(1, "actions/checkout@v4")])

    def test_step_mapping_before_uses_is_still_inspected(self):
        source = ("      - name: Checkout\n"
                  "        uses: actions/checkout@v4\n"
                  "      - uses: actions/cache@" + "3" * 40 + "\n")
        self.assertEqual(list(mutable_references(source)), [(2, "actions/checkout@v4")])

    def test_empty_inventory_is_rejected(self):
        with TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "empty workflow inventory"):
                inspect(Path(directory))

    def test_inventory_reports_the_files_it_examined(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "pinned.yml").write_text("- uses: actions/checkout@" + "4" * 40 + "\n",
                                             encoding="utf-8")
            (root / "notes.txt").write_text("not a workflow", encoding="utf-8")
            workflows, findings = inspect(root)
            self.assertEqual([path.name for path in workflows], ["pinned.yml"])
            self.assertEqual(findings, [])


if __name__ == "__main__":
    unittest.main()
