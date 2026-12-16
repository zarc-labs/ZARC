# SPDX-License-Identifier: Apache-2.0
import shutil
import unittest
from engineering.simulation.reference_host_campaign import run_host_campaign
from engineering.simulation.reference_topology import fingerprint


@unittest.skipUnless(shutil.which("cc"), "host C compiler unavailable")
class ReferenceHostTests(unittest.TestCase):
    def test_compiled_host_roles_match_reference(self):
        result = run_host_campaign()
        record = result["record"]
        self.assertEqual(record["comparison"], "MATCH")
        self.assertEqual(record["host_execution"], "COMPLETED")
        self.assertEqual(record["compared_frames"], 24)
        self.assertEqual(record["executed_role_steps"], 504)
        self.assertEqual(record["host_graph"]["record"]["configuration"]["ecu_count"], 21)
        for key in ("target_emulator_execution", "wire_execution", "physical_correlation", "acceptance"):
            self.assertEqual(record[key], "NOT RUN")
        self.assertEqual(result["record_sha256"], fingerprint(record))

if __name__ == "__main__":
    unittest.main()
