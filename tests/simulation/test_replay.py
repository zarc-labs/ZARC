# SPDX-License-Identifier: Apache-2.0
import unittest
from simulation.renode.replay import replay, render


class ReplayTest(unittest.TestCase):
    def test_exact_and_reproducible(self):
        raw = b"0\t0\t0\n1\t1\t1\n2\t0\t0\n"
        first = replay(raw)
        # The decoded fixture transcribed from the bytes above, so the "exact" half of the name is
        # an assertion rather than a tautology: replay(raw) == replay(raw) holds for any
        # implementation, including one that returns the wrong events every time.
        self.assertEqual(first["events"], [
            {"sequence": 0, "button": False, "green_led": False},
            {"sequence": 1, "button": True, "green_led": True},
            {"sequence": 2, "button": False, "green_led": False}])
        self.assertEqual(first["input_sha256"],
                         "1b10a8741b04e4fe633fa972c76c80bd18b78dfc2a7482cfadc34134f33288bf")
        self.assertEqual(first["acceptance"], "NOT RUN")
        self.assertIn("SIL fixture only", render(first))
        # "Reproducible" is still checked, but against the captured result of an earlier call.
        self.assertEqual(replay(raw), first)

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
