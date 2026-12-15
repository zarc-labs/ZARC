# SPDX-License-Identifier: Apache-2.0
"""Regression checks for the offline OAIF consumer checkout boundary."""
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import unittest

from engineering.tooling.verification import check_oaif_consumer_review as consumer
from engineering.tooling.verification import check_oaif_governed_history as governed

ROOT = Path(__file__).resolve().parents[1]
VERIFICATION = ROOT / "src/engineering/tooling/verification"


class OAIFCheckoutTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory(prefix="oaif-checkout-test-")
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        self.git("init", "-q")
        self.git("config", "user.name", "Review fixture")
        self.git("config", "user.email", "review@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.allowed = sorted(consumer.ALLOWED_RUNNER_UPDATES)[0]
        self.write(self.allowed, "original documentation\n")
        self.write("source.txt", "original source\n")
        self.reference = self.commit()

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True,
                                       stderr=subprocess.PIPE).strip()

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def test_exact_checkout(self):
        self.assertEqual(consumer.clean_checkout(self.root, self.reference), self.reference)
        self.assertEqual(consumer.clean_checkout(self.root, self.reference, allow_runner=True), self.reference)

    def test_named_modified_path_only(self):
        self.write(self.allowed, "updated documentation\n")
        head = self.commit()
        self.assertEqual(consumer.clean_checkout(self.root, self.reference, allow_runner=True), head)
        with self.assertRaises(ValueError):
            consumer.clean_checkout(self.root, self.reference)

    def test_unrelated_source_change_refused(self):
        self.write("source.txt", "changed source\n")
        self.commit()
        with self.assertRaises(ValueError):
            consumer.clean_checkout(self.root, self.reference, allow_runner=True)

    def test_new_allowlisted_path_refused(self):
        other = sorted(consumer.ALLOWED_RUNNER_UPDATES)[1]
        self.write(other, "new file\n")
        self.commit()
        with self.assertRaises(ValueError):
            consumer.clean_checkout(self.root, self.reference, allow_runner=True)

    def test_deleted_allowlisted_path_refused(self):
        (self.root / self.allowed).unlink()
        self.commit()
        with self.assertRaises(ValueError):
            consumer.clean_checkout(self.root, self.reference, allow_runner=True)

    def test_dirty_and_untracked_refused(self):
        self.write("source.txt", "uncommitted source\n")
        with self.assertRaises(ValueError):
            consumer.clean_checkout(self.root, self.reference, allow_runner=True)
        self.git("checkout", "--", "source.txt")
        self.write("untracked.txt", "untracked\n")
        with self.assertRaises(ValueError):
            consumer.clean_checkout(self.root, self.reference, allow_runner=True)

    def test_nonancestor_and_wrong_root_refused(self):
        self.git("checkout", "--orphan", "unrelated")
        self.write("source.txt", "unrelated source\n")
        self.commit()
        with self.assertRaises(RuntimeError):
            consumer.clean_checkout(self.root, self.reference, allow_runner=True)
        with self.assertRaises(ValueError):
            consumer.clean_checkout((self.root / self.allowed).parent, self.reference, allow_runner=True)


class OAIFPeerPinTests(unittest.TestCase):
    def test_child_campaigns_agree_with_parent_pin(self):
        self.assertEqual(governed.OAIF_COMMIT, consumer.OAIF_SOURCE)
        for name in ("check_oaif_provider_mapping.mjs", "check_oaif_provider_graph.mjs"):
            with self.subTest(name=name):
                source = (VERIFICATION / name).read_text(encoding="utf-8")
                pins = re.findall(r'\bOAIF_COMMIT\s*=\s*"([0-9a-f]{40})"', source)
                self.assertEqual(pins, [consumer.OAIF_SOURCE])


if __name__ == "__main__":
    unittest.main()
