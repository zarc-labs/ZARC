# SPDX-License-Identifier: Apache-2.0
import unittest
from simulation.renode.replay import replay, render


class ReplayTest(unittest.TestCase):
    def test_exact_and_reproducible(self):
        raw = b"0\t0\t0\n1\t1\t1\n2\t0\t0\n"
        self.assertEqual(replay(raw), replay(raw))
        self.assertEqual(replay(raw)["acceptance"], "NOT RUN")
        self.assertIn("SIL fixture only", render(replay(raw)))

    def test_reject_bad_observations(self):
        for raw in (
            b"",
            b"0\t0\t0\n",
            b"0\t0\t0\n1\t1\t0\n2\t0\t0\n",
            b"0\t0\t0\n2\t0\t0\n1\t1\t1\n",
            b"0\t0\t0\n1\t1\t1\n2\t0\t0\n3\t0\t0\n",
            b"0\t0\t<script>\n",
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                replay(raw)


if __name__ == "__main__":
    unittest.main()
