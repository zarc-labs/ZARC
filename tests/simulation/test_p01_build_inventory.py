"""Synthetic build-inventory consistency tests; no compiler or emulator claim."""
# SPDX-License-Identifier: Apache-2.0
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from engineering.simulation import p01_build_inventory as inventory

REVISION = "a" * 40


class BuildInventoryTests(unittest.TestCase):
    def fixture(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        source = Path(temporary.name)
        expected = {}
        manifests = []
        for folder, paths in inventory.build_inventory().items():
            directory = source / "build" / folder
            directory.mkdir(parents=True)
            (directory / "source-commit.txt").write_text(REVISION)
            rows = []
            for relative in sorted(paths):
                path = source / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                raw = relative.encode("ascii")
                path.write_bytes(raw)
                expected[relative] = sha256(raw).hexdigest()
                rows.append(expected[relative] + "  " + relative)
            manifest = directory / "images.sha256"
            raw = ("\n".join(rows) + "\n").encode("ascii")
            manifest.write_bytes(raw)
            expected[str(manifest.relative_to(source))] = sha256(raw).hexdigest()
            manifests.append(manifest)
        return source, expected, manifests

    def test_exact_inventory_binds_all_images_and_both_manifests(self):
        source, expected, _ = self.fixture()
        self.assertEqual(len(expected), 26)
        self.assertEqual(inventory.verify_build_inventory(source, REVISION), expected)
        with self.assertRaisesRegex(ValueError, "build source identity mismatch"):
            inventory.verify_build_inventory(source, "b" * 40)

    def test_manifest_inventory_refuses_duplicate_missing_and_extra_rows(self):
        source, _, manifests = self.fixture()
        manifest = manifests[0]
        original = manifest.read_bytes()
        rows = original.splitlines(keepends=True)
        for raw, reason in ((original + rows[0], "unexpected image identity"),
                            (b"".join(rows[:-1]), "incomplete native image inventory"),
                            (original + b"0  unlisted.bin\n", "unexpected image identity")):
            with self.subTest(reason=reason):
                manifest.write_bytes(raw)
                with self.assertRaisesRegex(ValueError, reason):
                    inventory.verify_build_inventory(source, REVISION)

    def test_manifest_change_during_image_inspection_refuses_inconsistent_report(self):
        source, expected, manifests = self.fixture()
        manifest = manifests[0]
        original = manifest.read_bytes()
        reordered = b"".join(reversed(original.splitlines(keepends=True)))
        self.assertNotEqual(original, reordered)
        hash_file = inventory.hash_file
        changed = False

        def observe(path):
            nonlocal changed
            value = hash_file(path)
            if not changed and path.suffix in (".elf", ".bin", ".hex"):
                manifest.write_bytes(reordered)
                changed = True
            return value

        with patch.object(inventory, "hash_file", side_effect=observe):
            with self.assertRaisesRegex(ValueError, "build manifest changed during inspection"):
                inventory.verify_build_inventory(source, REVISION)
        self.assertTrue(changed)
        manifest.write_bytes(original)
        self.assertEqual(inventory.verify_build_inventory(source, REVISION), expected)


if __name__ == "__main__":
    unittest.main()
