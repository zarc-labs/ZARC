# SPDX-License-Identifier: Apache-2.0
import copy
import unittest

from engineering.simulation.cross_provider import compare_logical, qemu_observations


def fixture():
    rows = [f"ZARC-QEMU {v} {i} {b} {d if b else 0}"
            for v, d in enumerate((50, 25)) for i, b in enumerate((0, 1, 0))]
    return ("\n".join(rows + ["ZARC-QEMU STACK UNUSED 128", "ZARC-QEMU DONE"]) + "\n").encode()


class CrossProviderTests(unittest.TestCase):
    def test_synthetic_logical_comparison(self):
        observations = qemu_observations(fixture())
        renode = {variant: {run: {"nodes": {"body": {"events": [
            dict(row, device_uptime_ms=100 + i * 10) for i, row in enumerate(rows)
        ]}}} for run in ("first", "second")} for variant, rows in observations.items()}
        result = compare_logical(renode, observations)
        self.assertEqual(result["baseline"]["logical_state"], "MATCH")
        self.assertEqual(result["revised"]["renode_runs_compared"], 2)
        mismatch = copy.deepcopy(renode)
        mismatch["revised"]["second"]["nodes"]["body"]["events"][1]["duty"] = 50
        with self.assertRaises(ValueError):
            compare_logical(mismatch, observations)

    def test_invalid_capture(self):
        for raw in (fixture().replace(b"1 1 1 25", b"1 1 1 50"),
                    fixture().replace(b"ZARC-QEMU DONE\n", b""),
                    fixture() + b"ZARC-QEMU DONE\n",
                    fixture().replace(b"ZARC-QEMU STACK UNUSED 128\n", b""),
                    fixture().replace(b"ZARC-QEMU 0 0 0 0", b"ZARC-QEMU FAIL"),
                    fixture().replace(b"ZARC-QEMU 0 1 1 50", b"ZARC-QEMU 0 0 0 0")):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                qemu_observations(raw)

if __name__ == "__main__":
    unittest.main()
