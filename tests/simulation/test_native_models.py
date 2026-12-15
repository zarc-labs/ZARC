"""Native fixture checks; absence of a tool is an explicit skip."""
# SPDX-License-Identifier: Apache-2.0
import shutil
import unittest
from engineering.simulation.native_models import run_cpp_peer, run_openmodelica, run_verilator


class NativeModelsTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("g++"), "C++ compiler unavailable")
    def test_cpp_reference(self):
        result = run_cpp_peer(42, 1000, [3000, 3000, 3000, 0], [1])["record"]
        self.assertEqual([frame["speed"] for frame in result["result"]["frames"]], [1200, 1200, 1400, 1200])
        self.assertEqual([frame["position"] for frame in result["result"]["frames"]], [110, 230, 360, 490])
        self.assertIsNone(result["result"]["frames"][1]["sensor"])
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_input_refusal(self):
        with self.assertRaises(ValueError):
            run_cpp_peer(True, 0, [0], [])
        with self.assertRaises(ValueError):
            run_cpp_peer(1, 0, [0], [1])

    @unittest.skipUnless(shutil.which("omc"), "OpenModelica unavailable")
    def test_openmodelica(self):
        self.assertAlmostEqual(run_openmodelica()["record"]["result"]["final_x"], 2)

    @unittest.skipUnless(shutil.which("verilator"), "Verilator unavailable")
    def test_verilator(self):
        self.assertEqual(run_verilator()["record"]["result"]["value"], 15)


if __name__ == "__main__":
    unittest.main()
