"""Real FMI tests require the independently provisioned model compiler/importer."""
# SPDX-License-Identifier: Apache-2.0
import importlib.util
import shutil
import unittest
from engineering.simulation.fmi_execution import run_fmi_fixture, run_ssp_fixture

AVAILABLE = bool(shutil.which("omc") and importlib.util.find_spec("fmpy"))


class FmiExecutionTests(unittest.TestCase):
    def test_version_refusal(self):
        with self.assertRaises(ValueError):
            run_fmi_fixture("1.0")

    @unittest.skipUnless(AVAILABLE, "OpenModelica/FMPy unavailable")
    def test_fmi2(self):
        self.assertAlmostEqual(run_fmi_fixture("2.0")["record"]["result"]["final_y"], 2, places=5)

    @unittest.skipUnless(AVAILABLE, "OpenModelica/FMPy unavailable")
    def test_fmi3(self):
        self.assertAlmostEqual(run_fmi_fixture("3.0")["record"]["result"]["final_y"], 2, places=5)

    @unittest.skipUnless(AVAILABLE, "OpenModelica/FMPy unavailable")
    def test_ssp(self):
        result = run_ssp_fixture()["record"]
        self.assertAlmostEqual(result["result"]["frames"][-1]["b"], .9, places=5)
        self.assertEqual(result["acceptance"], "NOT RUN")


if __name__ == "__main__":
    unittest.main()
