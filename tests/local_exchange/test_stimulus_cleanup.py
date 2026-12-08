# SPDX-License-Identifier: MIT
"""Regression coverage for negative-stimulus temporary workspace ownership."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from engineering.local_exchange.cases import run_negative_stimuli


class StimulusCleanupTests(unittest.TestCase):
    def test_partial_copy_failure_cleans_owned_workspace_only(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source"
            source.mkdir()
            work = root / "work"
            work.mkdir()
            retained = work / "existing"
            retained.mkdir()
            marker = retained / "marker.txt"
            marker.write_text("keep", encoding="utf-8")
            case = {"case_id": "case", "stimuli": [
                {"stimulus_id": "existing", "description": "copy failure",
                 "mutation": {}, "expected": {"verdict": "PASS"}}
            ]}

            def partial_copy(_source, target):
                target.mkdir()
                (target / "partial.txt").write_text("partial", encoding="utf-8")
                raise OSError("copy failed")

            with patch("engineering.local_exchange.cases.shutil.copytree",
                       side_effect=partial_copy):
                result = run_negative_stimuli(source, case, work)

            self.assertEqual(result["verdict"], "FAIL")
            self.assertEqual(result["results"][0]["verdict"], "ERROR")
            self.assertEqual(marker.read_text(encoding="utf-8"), "keep")
            self.assertEqual(list(work.iterdir()), [retained])


if __name__ == "__main__":
    unittest.main()
