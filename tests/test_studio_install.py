"""Exercise the local source-checkout launcher against a temporary Git repository."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from engineering.tooling.studio.install_studio import REQUIRED, install


class StudioInstallTests(unittest.TestCase):
    def fixture(self, base):
        root = base / "repo"
        root.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        for path in REQUIRED:
            file = root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            if path == "simulation/renode/lab.py":
                file.write_text('CASES = ("smoke",)\ndef case_plan(c): return ([], "", [], [], "")\ndef digest(): return "test"\ndef robot_case_names(): return []\ndef robot_result(): return None\n', encoding="utf-8")
            elif path.endswith(".py"):
                file.write_text('print("fixture launcher invoked")\n', encoding="utf-8")
            else:
                file.write_text('{}\n', encoding="utf-8")
        for pkg in ["src", "src/engineering", "src/engineering/local_exchange",
                    "src/engineering/simulation", "simulation", "simulation/renode",
                    "simulation/vehicle"]:
            init = root / pkg / "__init__.py"
            if not init.exists():
                init.parent.mkdir(parents=True, exist_ok=True)
                init.write_text('', encoding="utf-8")
        stubs = {
            "src/engineering/simulation/vehicle_presentation.py": "presentation = None\ndef render(*a, **k): pass\n",
            "src/engineering/simulation/verification_package.py": "def verify(*a, **k): return {}\n",
            "simulation/vehicle/verify_stream.py": "def verify_stream(*a, **k): return iter([])\n",
        }
        for path, content in stubs.items():
            file = root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content, encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=root, check=True)
        subprocess.run(["git", "-c", "user.name=Studio Test", "-c", "user.email=test@example.invalid",
                        "commit", "-qm", "fixture"], cwd=root, check=True)
        return root

    def test_installs_and_launches_exact_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = self.fixture(base)
            target = base / "installed"
            record = install(root, target)
            self.assertEqual(record["acceptance"], "NOT RUN")
            self.assertIn(b'%~dp0launch.py', (target / "launch.cmd").read_bytes())
            self.assertIn('$(dirname "$0")/launch.py', (target / "launch.sh").read_text(encoding="utf-8"))
            if sys.platform != "win32":
                self.assertTrue((target / "launch.sh").stat().st_mode & 0o100)
            if sys.platform.startswith("linux") or sys.platform == "darwin":
                import shutil
                if shutil.which("python3"):
                    wrapper = subprocess.run(["sh", str(target / "launch.sh")], cwd=base,
                                             capture_output=True, text=True, timeout=15)
                    self.assertEqual(wrapper.returncode, 0, wrapper.stderr)
                    self.assertIn("fixture launcher invoked", wrapper.stdout)
            run = subprocess.run([sys.executable, str(target / "launch.py")],
                                 capture_output=True, text=True, timeout=15)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("fixture launcher invoked", run.stdout)
            checked = subprocess.run([sys.executable, str(target / "launch.py"), "--check"],
                                     capture_output=True, text=True, timeout=20)
            import json
            report = json.loads(checked.stdout)
            self.assertEqual(report["native_execution"], "NOT RUN")
            self.assertEqual(report["toolchain_compatibility"], "NOT VERIFIED")
            self.assertEqual(report["gui"], "NOT RUN")
            expected = subprocess.run([sys.executable, "-c", "import tkinter"],
                                      capture_output=True, timeout=15)
            self.assertEqual(checked.returncode, 0 if expected.returncode == 0 else 2)
            with self.assertRaises(FileExistsError):
                install(root, target)
            (root / REQUIRED[0]).write_text("changed", encoding="utf-8")
            run = subprocess.run([sys.executable, str(target / "launch.py")],
                                 capture_output=True, text=True, timeout=15)
            self.assertEqual(run.returncode, 2)
            self.assertIn("Checkout changed", run.stderr)

    def test_incomplete_studio_inventory_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = self.fixture(base)
            path = root / "src/engineering/local_exchange/studio_capture_view.py"
            path.unlink()
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                install(root, base / "installed")

    def test_refuses_required_file_not_in_committed_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = self.fixture(base)
            name = "src/engineering/local_exchange/studio_review.py"
            subprocess.run(["git", "rm", "--cached", name], cwd=root, check=True,
                           capture_output=True)
            subprocess.run(["git", "-c", "user.name=Studio Test", "-c",
                            "user.email=test@example.invalid", "commit", "-qm", "remove review"],
                           cwd=root, check=True)
            self.assertTrue((root / name).is_file())
            with self.assertRaisesRegex(ValueError, "Incomplete committed"):
                install(root, base / "installed")
            self.assertFalse((base / "installed").exists())

    def test_refuses_inside_checkout_and_dirty_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = self.fixture(base)
            with self.assertRaises(ValueError):
                install(root, root / "install")
            (root / REQUIRED[0]).write_text("changed", encoding="utf-8")
            with self.assertRaises(ValueError):
                install(root, base / "install")


if __name__ == "__main__":
    unittest.main()
