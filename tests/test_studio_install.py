"""Exercise the local source-checkout launcher against a temporary Git repository."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools.install_studio import REQUIRED, install


class StudioInstallTests(unittest.TestCase):
    def fixture(self, base):
        root = base / "repo"
        root.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        for path in REQUIRED:
            file = root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text('print("fixture launcher invoked")\n', encoding="utf-8")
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
