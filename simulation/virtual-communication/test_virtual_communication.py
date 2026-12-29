"""Integration test: requires a clean ZARC checkout and a local C compiler."""
# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import tempfile
import unittest

import virtual_communication as demo


class VirtualCommunicationTest(unittest.TestCase):
    def test_native_socket_journey(self):
        source = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "run"
            report = demo.run(source, output)
            self.assertEqual(report, json.loads((output / "report.json").read_text(encoding="utf-8")))
            self.assertEqual([r["status"] for r in report["records"]], [0, 0, 0, 1, 2, 0])
            self.assertEqual(report["records"][1]["request_hex"], report["records"][2]["request_hex"])
            self.assertEqual(report["records"][4]["request_hex"], report["records"][5]["request_hex"])
            self.assertEqual(report["acceptance"], "NOT RUN")
            with self.assertRaises(ValueError):
                demo.run(source, output)


if __name__ == "__main__":
    unittest.main()
