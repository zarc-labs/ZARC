# SPDX-License-Identifier: Apache-2.0
from importlib import metadata
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from engineering.tooling.dependencies import check_campaign_pins as pins


class CampaignPinsTests(unittest.TestCase):
    def test_exact_pins_and_missing_or_wrong_versions(self):
        with tempfile.TemporaryDirectory() as root:
            native = Path(root) / "native.txt"
            platform = Path(root) / "platform.txt"
            native.write_text("# comment\nprotobuf==6.33.6 --hash=sha256:" + "a" * 64 + "\n")
            platform.write_text("\njsonschema==4.26.0\nlxml==6.1.1\n")
            versions = {"protobuf": "6.33.6", "jsonschema": "4.26.0", "lxml": "6.1.1"}

            def installed(name):
                if name not in versions:
                    raise metadata.PackageNotFoundError(name)
                return versions[name]

            with patch.object(pins.metadata, "version", side_effect=installed):
                self.assertEqual(pins.check_pins([native, platform]), [])
                del versions["jsonschema"]
                versions["lxml"] = "6.0.0"
                self.assertEqual(pins.check_pins([native, platform]), [
                    "jsonschema==4.26.0: not installed", "lxml==6.1.1: installed 6.0.0"])

    def test_multiple_hash_entries_accepted(self):
        # Packages publishing several x86_64 glibc wheels (e.g. cryptography's
        # manylinux 2_17/2_28/2_34 variants) pin every runner-compatible hash;
        # pip accepts a match against any enumerated entry.
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "pins.txt"
            path.write_text("lxml==6.1.1 --hash=sha256:" + "a" * 64
                            + " --hash=sha256:" + "b" * 64 + "\n")
            with patch.object(pins.metadata, "version", return_value="6.1.1"):
                self.assertEqual(pins.check_pins([path]), [])
            path.write_text("lxml==6.1.1 --hash=sha256:" + "a" * 64
                            + " --hash=sha256:zz\n")
            with self.assertRaises(ValueError):
                pins.check_pins([path])

    def test_invalid_empty_and_conflicting_manifests(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "pins.txt"
            for contents in ("", "jsonschema>=4", "jsonschema==4\njsonschema==5\n"):
                with self.subTest(contents=contents):
                    path.write_text(contents)
                    with self.assertRaises(ValueError):
                        pins.check_pins([path])


if __name__ == "__main__":
    unittest.main()
