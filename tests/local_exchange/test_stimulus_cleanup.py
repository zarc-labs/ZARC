# SPDX-License-Identifier: Apache-2.0
"""Regression coverage for negative-stimulus temporary workspace ownership."""
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from engineering.local_exchange.cases import (
    CaseError,
    _rmtree_force,
    make_read_only_copy,
    run_negative_stimuli,
)
from tests.local_exchange.helpers import WORKSPACE


class ReadOnlyCopyTests(unittest.TestCase):
    def test_copied_workspace_refuses_writes_and_is_removable(self):
        with tempfile.TemporaryDirectory() as folder:
            target = make_read_only_copy(WORKSPACE, Path(folder) / "copy")
            files = [item for item in target.rglob("*") if item.is_file()]
            self.assertTrue(files)
            for item in files:
                with self.assertRaises(OSError, msg=str(item)):
                    item.open("ab").close()
            _rmtree_force(target)
            self.assertFalse(target.exists())

    def test_refused_permission_change_is_reported_not_skipped(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "copy"
            real_chmod = Path.chmod

            def refuse(self, mode, *, follow_symlinks=True):
                if not mode & (stat.S_IWRITE | stat.S_IWUSR):
                    raise OSError(13, "permission denied")
                return real_chmod(self, mode, follow_symlinks=follow_symlinks)

            with patch.object(Path, "chmod", refuse):
                with self.assertRaises(CaseError):
                    make_read_only_copy(WORKSPACE, target)
            if target.exists():
                _rmtree_force(target)
            self.assertFalse(target.exists())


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
