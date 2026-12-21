# SPDX-License-Identifier: Apache-2.0
"""Pinning tests for the bounded redundant-path reference (ZARC-NET-010).

Fail-then-pass evidence: authored before the module exists, so the first run
fails with ModuleNotFoundError. Every fixture is a benign in-repo synthetic
case. The manager is independent of application authority: it decides duplicate,
stale and unavailable-path handling only, and never grants a path or a message
any authority.
"""
import unittest

from engineering.services.redundant_path import RedundantPathManager, PathRejection


class RedundantPathTests(unittest.TestCase):
    def build(self, epoch=7):
        return RedundantPathManager(paths=("path-a", "path-b", "path-c"), epoch=epoch)

    def frame(self, **overrides):
        base = {"path": "path-a", "epoch": 7, "sequence": 1, "payload": "sample"}
        base.update(overrides)
        return base

    def test_accepts_first_frame_on_healthy_path(self):
        manager = self.build()
        result = manager.deliver(self.frame())
        self.assertEqual(result["decision"], "ACCEPTED")
        self.assertFalse(result["authority_granted"])

    def test_removes_one_path_independently_and_refuses(self):
        manager = self.build()
        manager.remove("path-a")
        result = manager.deliver(self.frame(path="path-a"))
        self.assertEqual(result["decision"], "REFUSED")
        self.assertEqual(result["reason"], "PATH_UNAVAILABLE")
        # other paths still healthy
        self.assertEqual(manager.deliver(self.frame(path="path-b"))["decision"], "ACCEPTED")

    def test_restores_removed_path(self):
        manager = self.build()
        manager.remove("path-a")
        manager.restore("path-a")
        self.assertEqual(manager.deliver(self.frame(path="path-a"))["decision"], "ACCEPTED")

    def test_duplicate_sequence_dropped(self):
        manager = self.build()
        manager.deliver(self.frame(sequence=1))
        result = manager.deliver(self.frame(sequence=1))
        self.assertEqual(result["decision"], "DUPLICATE")

    def test_stale_sequence_dropped(self):
        manager = self.build()
        manager.deliver(self.frame(sequence=5))
        result = manager.deliver(self.frame(sequence=3))
        self.assertEqual(result["decision"], "STALE")

    def test_stale_epoch_dropped(self):
        manager = self.build(epoch=7)
        result = manager.deliver(self.frame(epoch=6, sequence=1))
        self.assertEqual(result["decision"], "STALE")
        self.assertEqual(result["reason"], "STALE_EPOCH")

    def test_future_epoch_refused(self):
        manager = self.build(epoch=7)
        result = manager.deliver(self.frame(epoch=9, sequence=1))
        self.assertEqual(result["decision"], "REFUSED")
        self.assertEqual(result["reason"], "FUTURE_EPOCH")

    def test_unknown_path_refused(self):
        manager = self.build()
        with self.assertRaises(PathRejection):
            manager.deliver(self.frame(path="path-z"))

    def test_report_counts_and_no_authority(self):
        manager = self.build()
        manager.deliver(self.frame(sequence=1))
        manager.deliver(self.frame(sequence=1))
        manager.deliver(self.frame(sequence=0))
        report = manager.report()
        self.assertEqual(report["accepted"], 1)
        self.assertEqual(report["duplicates"], 1)
        self.assertEqual(report["stale"], 1)
        self.assertFalse(report["authority_granted"])
        self.assertEqual(report["acceptance"], "NOT RUN")


if __name__ == "__main__":
    unittest.main()
