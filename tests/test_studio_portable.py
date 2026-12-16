"""Actual Git offline package round-trip and refusal tests."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import tempfile
import unittest
import zipfile

from engineering.tooling.studio.studio_portable import REQUIRED, build, digest, git, output, restore, install_package


class StudioPortableTests(unittest.TestCase):
    def fixture(self, base):
        root = base / "source"
        root.mkdir()
        git(root, "init", "-q")
        git(root, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
            "commit", "-q", "--allow-empty", "-m", "history not distributed")
        for name in REQUIRED:
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# fixture\n", encoding="utf-8")
        git(root, "add", ".")
        git(root, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "snapshot")
        (root / "untracked.txt").write_text("not in package", encoding="utf-8")
        return root

    def test_exact_revision_offline_roundtrip(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = self.fixture(base)
            archive, target = base / "studio.zip", base / "restored"
            record = build(root, archive)
            restored = restore(archive, record["archive_sha256"], target)
            self.assertEqual(restored["source_commit"], output(root, "rev-parse", "HEAD").decode().strip())
            self.assertEqual(output(target, "rev-list", "--count", "HEAD").strip(), b"1")
            self.assertFalse((target / "untracked.txt").exists())
            self.assertEqual(output(target, "remote"), b"")
            self.assertEqual(restored["acceptance"], "NOT RUN")
            with self.assertRaises(ValueError):
                restore(archive, record["archive_sha256"], target)

    def test_install_package(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            archive = base / "studio.zip"
            record = build(self.fixture(base), archive)
            result = install_package(archive, record["archive_sha256"], base / "installed")
            self.assertTrue(Path(result["launcher"]).is_file())
            self.assertEqual(result["source_commit"], record["source_commit"])
            with self.assertRaises(ValueError):
                install_package(archive, "0"*64, base / "bad")
            self.assertFalse((base / "bad").exists())

    def test_wrong_pin_and_extra_entry_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            archive = base / "studio.zip"
            build(self.fixture(base), archive)
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                restore(archive, "0" * 64, base / "bad")
            with zipfile.ZipFile(archive, "a") as z:
                z.writestr("extra.txt", "unexpected")
            with self.assertRaisesRegex(ValueError, "inventory"):
                restore(archive, digest(archive), base / "bad")
            self.assertFalse((base / "bad").exists())

    def test_dirty_and_inside_source_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = self.fixture(base)
            with self.assertRaisesRegex(ValueError, "outside"):
                build(root, root / "bad.zip")
            (root / REQUIRED[0]).write_text("changed", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "dirty"):
                build(root, base / "bad.zip")


if __name__ == "__main__":
    unittest.main()
