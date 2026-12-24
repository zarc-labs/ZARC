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


from pathlib import Path
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from engineering.tooling.studio import install_studio as installer
from engineering.tooling.studio.install_studio import REQUIRED, install


def cli(module, root, *argv):
    """Run the installer command line against a patched ROOT; return (code, stderr)."""
    error = io.StringIO()
    with patch.object(module, "ROOT", root), \
            patch.object(sys, "argv", ["install_studio.py", *argv]), \
            patch.object(sys, "stderr", error):
        try:
            code = module.main()
        except SystemExit as exit:
            code = exit.code
    return code, error.getvalue()


class StudioInstallUpgradeTests(unittest.TestCase):
    def setUp(self):
        self.holder = tempfile.TemporaryDirectory()
        self.base = Path(self.holder.name)
        self.root = StudioInstallTests.fixture(self, self.base)
        self.target = self.base / "installed"

    def tearDown(self):
        self.holder.cleanup()

    def test_second_install_names_the_path_and_the_next_action(self):
        install(self.root, self.target)
        with self.assertRaises(FileExistsError) as caught:
            install(self.root, self.target)
        message = str(caught.exception)
        self.assertIn(str(self.target.resolve()), message)
        self.assertIn("--upgrade", message)
        # Platform-neutral wording: no raw OSError text may reach the operator.
        self.assertNotIn("WinError", message)
        self.assertNotIn("Errno", message)

    def test_cli_refusal_is_actionable_and_exit_two(self):
        install(self.root, self.target)
        code, text = cli(installer, self.root, str(self.target))
        self.assertEqual(code, 2)
        self.assertIn("Installation refused:", text)
        self.assertIn(str(self.target.resolve()), text)
        self.assertIn("Re-run with --upgrade", text)
        self.assertNotIn("WinError", text)

    def test_upgrade_replaces_launcher_and_writes_a_versioned_manifest(self):
        first = install(self.root, self.target)
        second = install(self.root, self.target, upgrade=True)
        self.assertEqual(second["source_commit"], first["source_commit"])
        self.assertTrue(second["replaced_install"])
        self.assertEqual(second["previous_source_commit"], first["source_commit"])
        manifest = json.loads((self.target / "installation.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["manifest_version"], 2)
        self.assertEqual(sorted(manifest["files"]), ["launch.cmd", "launch.py", "launch.sh"])
        for name, digest in manifest["files"].items():
            self.assertEqual(digest,
                             hashlib.sha256((self.target / name).read_bytes()).hexdigest(),
                             f"manifest digest for {name} does not describe the installed file")
        self.assertEqual(manifest["source_commit"], second["source_commit"])
        self.assertEqual(manifest["acceptance"], "NOT RUN")
        run = subprocess.run([sys.executable, str(self.target / "launch.py")],
                             capture_output=True, text=True, timeout=15)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("fixture launcher invoked", run.stdout)

    def test_upgrade_of_a_foreign_directory_needs_force_and_preserves_entries(self):
        self.target.mkdir()
        (self.target / "notes.md").write_text("operator notes", encoding="utf-8")
        with self.assertRaises(FileExistsError) as caught:
            install(self.root, self.target, upgrade=True)
        self.assertIn("--force", str(caught.exception))
        record = install(self.root, self.target, force=True)
        self.assertEqual(record["preserved_entries"], ["notes.md"])
        self.assertEqual((self.target / "notes.md").read_text(encoding="utf-8"), "operator notes")

    def test_corrupt_manifest_is_reported_not_treated_as_absent(self):
        install(self.root, self.target)
        (self.target / "installation.json").write_text("{not json", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "not readable JSON"):
            install(self.root, self.target, upgrade=True)
        self.assertTrue((self.target / "launch.py").is_file())

    def test_uninstall_removes_the_owned_launcher_files(self):
        install(self.root, self.target)
        record = installer.uninstall(self.target)
        self.assertEqual(record["removed"],
                         ["installation.json", "launch.cmd", "launch.py", "launch.sh"])
        self.assertTrue(record["directory_removed"])
        self.assertFalse(self.target.exists())

    def test_uninstall_refuses_to_delete_foreign_content(self):
        install(self.root, self.target)
        (self.target / "keep-me.txt").write_text("mine", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "does not own") as caught:
            installer.uninstall(self.target)
        self.assertIn("keep-me.txt", str(caught.exception))
        self.assertTrue((self.target / "launch.py").is_file())
        record = installer.uninstall(self.target, force=True)
        self.assertEqual(record["preserved_entries"], ["keep-me.txt"])
        self.assertFalse(record["directory_removed"])
        self.assertFalse((self.target / "launch.py").exists())
        self.assertTrue((self.target / "keep-me.txt").is_file())

    def test_uninstall_of_an_unmanaged_directory_is_refused(self):
        other = self.base / "documents"
        other.mkdir()
        (other / "report.md").write_text("keep", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "no readable installation.json"):
            installer.uninstall(other)
        self.assertTrue((other / "report.md").is_file())

    def test_uninstall_cli_reports_a_refusal_and_exits_two(self):
        other = self.base / "documents"
        other.mkdir()
        code, text = cli(installer, self.root, str(other), "--uninstall")
        self.assertEqual(code, 2)
        self.assertIn("Uninstall refused:", text)
        self.assertIn("--force", text)


if __name__ == "__main__":
    unittest.main()
