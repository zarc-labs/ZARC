# SPDX-License-Identifier: Apache-2.0
from importlib import metadata
from pathlib import Path
import re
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


class CryptographyGuardVersionTests(unittest.TestCase):
    """A dependency bump that leaves a runtime guard behind degrades coverage silently.

    Each guard site skips its suite or refuses the runtime when the installed
    cryptography version is not the one it names, so a lock bump that moves only
    the pin turns those suites into skips while the install itself stays green.
    """

    GUARDS = (
        Path("src/engineering/platform/signed_update_review.py"),
        Path("tests/platform/test_campaign_journal.py"),
        Path("tests/platform/test_signed_campaign.py"),
        Path("tests/platform/test_signed_update_review.py"),
        Path("tests/test_b08_update_lifecycle_campaign.py"),
    )

    def test_runtime_guards_match_the_declared_cryptography_pin(self):
        root = Path(__file__).resolve().parents[1]
        lock = root / ".github" / "dependencies" / "platform-verification-requirements.txt"
        declared = None
        for line in lock.read_text(encoding="utf-8").splitlines():
            if line.startswith("cryptography=="):
                declared = line.split()[0].partition("==")[2]
        self.assertIsNotNone(declared, "no cryptography pin declared in the platform lock")
        guard = re.compile(r'cryptography\.__version__ != "([^"]+)"')
        for relative in self.GUARDS:
            with self.subTest(guard=str(relative)):
                found = guard.findall((root / relative).read_text(encoding="utf-8"))
                self.assertEqual(found, [declared],
                                 "runtime guard drifted from the declared cryptography pin")


class GeneratedVersionClaimTests(unittest.TestCase):
    """Generated prose that repeats a dependency version drifts on the next bump.

    The map's limits section names the coverage pin, so the generator reads the lock and this
    test compares the published artifact against the same lock. Without it a dependency PR can
    leave a version claim behind that no install check contradicts.
    """

    def test_published_map_names_only_the_declared_coverage_pin(self):
        root = Path(__file__).resolve().parents[1]
        lock = root / ".github" / "dependencies" / "verification-requirements.txt"
        declared = None
        for line in lock.read_text(encoding="utf-8").splitlines():
            if line.startswith("coverage=="):
                declared = line.split()[0].partition("==")[2]
        self.assertIsNotNone(declared, "no coverage pin declared in the verification lock")
        published = (root / "docs" / "verification" / "test-command-map.md").read_text(
            encoding="utf-8")
        named = set(re.findall(r"coverage==(\d+\.\d+\.\d+)", published))
        self.assertEqual({declared}, named,
                         "the published map names a coverage version the lock does not pin")


if __name__ == "__main__":
    unittest.main()
