"""Mocked orchestration tests; no toolchain qualification."""
import json
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock

from engineering.simulation import p01_project_build as build
from engineering.simulation import p01_project as contract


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
            with patch.object(build, "parse_bytes", return_value={"nodes": []}), \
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

    def test_build_uses_exact_pinned_project_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, buildroot = root / "zarc", root / "buildroot"
            source.mkdir()
            buildroot.mkdir()
            selected = contract.create(source, "a" * 40, "Exact project")
            raw = json.dumps(selected).encode()
            project = root / "project.json"
            project.write_bytes(raw)
            with patch.object(build, "check_source"), \
                 patch.object(build.shutil, "which", return_value="/tool"), \
                 patch.object(build.subprocess, "Popen") as popen, \
                 patch.object(build, "stop_process"), \
                 patch.object(build, "inspect_build", return_value={"acceptance": "NOT RUN"}) as inspect, \
                 patch.object(Path, "read_bytes", side_effect=AssertionError("unexpected second read")):
                popen.return_value.wait.return_value = 0
                result = build.execute(source, "a" * 40, project, sha256(raw).hexdigest(), buildroot)
                self.assertEqual(result["project_input_sha256"], sha256(raw).hexdigest())
                inspect.assert_called_once_with(selected, source, "a" * 40)
                self.assertEqual(popen.call_count, 2)

    def test_project_bytes_preserve_admission_bounds_and_validation(self):
        selected = contract.create(Path("."), "a" * 40, "Exact project")
        raw = json.dumps(selected).encode()
        self.assertEqual(contract.parse_bytes(raw, Path("."), "a" * 40), selected)
        for invalid in (b"", b" " * 294913, raw + b" " * 32768,
                        raw[:-1] + b', "name": "duplicate"}'):
            with self.subTest(length=len(invalid)), self.assertRaises(ValueError):
                contract.parse_bytes(invalid, Path("."), "a" * 40)
        with self.assertRaisesRegex(ValueError, "revision mismatch"):
            contract.parse_bytes(raw, Path("."), "b" * 40)


if __name__ == "__main__":
    unittest.main()
