# SPDX-License-Identifier: Apache-2.0
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering.platform.independent_timing_capture import reconcile_edges


class IndependentTimingCaptureTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/"capture.csv"
        self.lines = ["0,0,BEGIN,0", "1,0,RELEASE,0", "2,2,COMPLETE,0",
                      "3,10,RELEASE,0", "4,12,COMPLETE,0", "5,20,END,0"]
        self.pairs = [(0, 0, 2), (1, 10, 12)]

    def check(self, expected=None):
        data = ("\n".join(self.lines)+"\n").encode("ascii")
        self.path.write_bytes(data)
        return list(reconcile_edges(self.path, self.pairs, start=0, stop=20,
                                    expected_sha256=expected or hashlib.sha256(data).hexdigest()))

    def test_exact_capture(self):
        self.assertEqual(self.check(), self.pairs)

    def test_loss(self):
        self.lines[-1] = "5,20,END,1"
        with self.assertRaises(ValueError):
            self.check()

    def test_overlap(self):
        self.lines[2] = "2,2,RELEASE,0"
        with self.assertRaises(ValueError):
            self.check()

    def test_missing_end(self):
        self.lines.pop()
        with self.assertRaises(ValueError):
            self.check()

    def test_clock_reversal(self):
        self.lines[4] = "4,9,COMPLETE,0"
        with self.assertRaises(ValueError):
            self.check()

    def test_pair_mismatch(self):
        self.pairs[1] = (1, 10, 11)
        with self.assertRaises(ValueError):
            self.check()

    def test_digest_mismatch(self):
        with self.assertRaises(ValueError):
            self.check("0"*64)

    def test_completion_after_window(self):
        self.lines[-2:] = ["4,21,COMPLETE,0", "5,22,END,0"]
        self.pairs[1] = (1, 10, 21)
        self.assertEqual(self.check(), self.pairs)

if __name__ == "__main__":
    unittest.main()
