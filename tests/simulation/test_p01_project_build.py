"""Mocked orchestration tests; no toolchain qualification."""
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock

from engineering.simulation import p01_project_build as build


class ProjectBuildTest(unittest.TestCase):
    def test_fixed_commands_and_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, buildroot = root / "zarc", root / "buildroot"
            source.mkdir()
            buildroot.mkdir()
            project = root / "project.json"
            project.write_bytes(b"{}")
            pin = sha256(b"{}").hexdigest()
            with patch.object(build, "read", return_value={"nodes": []}), \
                 patch.object(build, "check_source"), \
                 patch.object(build.shutil, "which", return_value="/tool"), \
                 patch.object(build.subprocess, "Popen") as popen, \
                 patch.object(build, "stop_process") as stop, \
                 patch.object(build, "inspect_build", return_value={"acceptance": "NOT RUN"}):
                popen.return_value.wait.return_value = 0
                result = build.execute(source, "a" * 40, project, pin, buildroot)
                self.assertEqual(result["build_execution"], "PASS_SCOPED")
                self.assertEqual(result["acceptance"], "NOT RUN")
                self.assertEqual(popen.call_count, 2)
                self.assertEqual(stop.call_count, 2)
                self.assertEqual(popen.call_args_list[0].args[0],
                                 ["bash", str(source / "simulation/renode/build-p01-network.sh")])
                self.assertEqual(popen.call_args_list[1].args[0],
                                 ["bash", str(source / "simulation/renode/build-p01-hpc.sh"), str(buildroot)])
                with self.assertRaises((ValueError, RuntimeError)):
                    build.execute(source, "a" * 40, project, "b" * 64, buildroot)
                self.assertEqual(popen.call_count, 2)


if __name__ == "__main__":
    unittest.main()
