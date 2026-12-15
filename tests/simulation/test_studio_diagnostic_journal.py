# SPDX-License-Identifier: Apache-2.0
import tempfile
from pathlib import Path
import unittest
from engineering.simulation.studio_diagnostic_journal import DiagnosticJournal


class JournalTests(unittest.TestCase):
    def test_reopen_and_integrity(self):
        with tempfile.TemporaryDirectory() as root:
            journal=DiagnosticJournal(root)
            identity="a"*32
            record={"audit":[{"operation":"catalog"}],"acceptance":"NOT RUN"}
            pin=journal.retain(identity,record)
            self.assertEqual(DiagnosticJournal(root).read(identity),
                             {"record":record,"record_sha256":pin})
            with self.assertRaises(FileExistsError):
                journal.retain(identity,record)
            with self.assertRaises(ValueError):
                journal.read("../bad")
            path=Path(root)/(identity+".json")
            path.write_text(path.read_text().replace("catalog","changed"))
            with self.assertRaises(ValueError):
                journal.read(identity)

if __name__ == "__main__":
    unittest.main()
