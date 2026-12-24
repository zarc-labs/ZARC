# SPDX-License-Identifier: Apache-2.0
from contextlib import redirect_stderr, redirect_stdout
from importlib import metadata
from pathlib import Path
import io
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


class CampaignPinsArgvSurfaceTests(unittest.TestCase):
    """`--help` is a documented discovery route, so it must never reach the pin check.

    docs/guides/python-tooling.md tells a reviewer to run
    `python -m engineering dependencies check-campaign-pins --help`. The module read every argv
    entry as a manifest path, so that route aborted with FileNotFoundError on the literal
    `--help` before a single pin was compared. These assertions fail if the parser is dropped:
    with no parser, `main(["--help"])` raises FileNotFoundError instead of SystemExit, and the
    no-argument refusal becomes the "No verification pins declared" ValueError.
    """

    def test_help_prints_usage_and_exits_zero(self):
        stream = io.StringIO()
        with redirect_stdout(stream), self.assertRaises(SystemExit) as raised:
            pins.main(["--help"])
        self.assertEqual(0, raised.exception.code, "--help must not carry a gate verdict")
        usage = stream.getvalue()
        self.assertIn("usage:", usage)
        self.assertIn("REQUIREMENTS-MANIFEST", usage)

    def test_missing_manifest_refuses_before_the_check_runs(self):
        stream = io.StringIO()
        with redirect_stderr(stream), self.assertRaises(SystemExit) as raised:
            pins.main([])
        self.assertEqual(2, raised.exception.code)
        self.assertIn("required", stream.getvalue())

    def test_declared_manifests_still_drive_the_check(self):
        # Positive control for the same parser: real argv reaches check_pins untouched.
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "pins.txt"
            path.write_text("jsonschema==4.26.0\n", encoding="utf-8")
            with patch.object(pins.metadata, "version", return_value="4.26.0"):
                self.assertEqual(0, pins.main([str(path)]))
            with patch.object(pins.metadata, "version", return_value="4.25.0"):
                with redirect_stderr(io.StringIO()):
                    self.assertEqual(1, pins.main([str(path)]))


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


class ProtobufPinCoherenceTests(unittest.TestCase):
    """The native lock, the guards that restate it and the parser that validates it must agree.

    protobuf is pinned once in the native lock and named again as a literal in three runtime
    guards, in three vehicle documents, and in the format the campaign provisioning step accepts.
    A bump that moves only the lock stalls the run twice over: provisioning aborts before it
    installs anything, and the native peer comparison refuses the installed version instead of
    proving the wire binding on it. That is what #1519 did between its merge and the
    consolidated run at `a61031c2313bfc63e99f3bc577e2e2f18b2b5600`.
    """

    GUARDS = (
        (Path("src/engineering/simulation/communication_ipc.py"),
         re.compile(r"PROTOBUF_VERSION = '([^']+)'")),
        (Path("src/engineering/simulation/service_ipc.py"),
         re.compile(r"version\('protobuf'\) != '([^']+)'")),
        (Path("src/runtime/core/tests/test_native_observation_peer.py"),
         re.compile(r'upstream_version != "([^"]+)"')),
    )
    DOCUMENTS = (
        Path("simulation/vehicle/communication-ipc.md"),
        Path("simulation/vehicle/communication-portfolio.md"),
        Path("simulation/vehicle/typed-observation.md"),
    )

    @staticmethod
    def declared_protobuf(root):
        lock = root / ".github" / "dependencies" / "native-verification-requirements.txt"
        declared = None
        for line in lock.read_text(encoding="utf-8").splitlines():
            if line.startswith("protobuf=="):
                declared = line.split()[0].partition("==")[2]
        return declared

    def test_runtime_guards_match_the_declared_protobuf_pin(self):
        root = Path(__file__).resolve().parents[1]
        declared = self.declared_protobuf(root)
        self.assertIsNotNone(declared, "no protobuf pin declared in the native lock")
        for relative, pattern in self.GUARDS:
            with self.subTest(guard=str(relative)):
                found = pattern.findall((root / relative).read_text(encoding="utf-8"))
                self.assertEqual(found, [declared],
                                 "runtime guard drifted from the declared protobuf pin")

    def test_vehicle_documents_name_the_declared_protobuf_pin(self):
        root = Path(__file__).resolve().parents[1]
        declared = self.declared_protobuf(root)
        pattern = re.compile(r"protobuf[= ]+['\"]?(\d+\.\d+\.\d+)")
        for relative in self.DOCUMENTS:
            with self.subTest(document=str(relative)):
                found = pattern.findall((root / relative).read_text(encoding="utf-8"))
                self.assertEqual(found, [declared],
                                 "document text drifted from the declared protobuf pin")

    def test_native_lock_lines_satisfy_the_provisioning_pin_format(self):
        # The provisioning step validates the lock with its own regex before pip runs, so the
        # accepted format is a second contract over the same lines as check_campaign_pins.
        root = Path(__file__).resolve().parents[1]
        script = (root / ".github" / "scripts"
                        / "provision-full-python-campaign.sh").read_text(encoding="utf-8")
        patterns = re.findall(r're\.fullmatch\(\s*r"([^"]+)"', script)
        self.assertEqual(len(patterns), 1,
                         "expected exactly one pin-format regex in the provisioning script")
        formatter = re.compile(patterns[0])
        lock = root / ".github" / "dependencies" / "native-verification-requirements.txt"
        pins = [line.strip() for line in lock.read_text(encoding="utf-8").splitlines()
                if line.strip() and not line.lstrip().startswith("#")]
        self.assertTrue(pins, "the native lock declares no pins")
        for pin in pins:
            with self.subTest(pin=pin.split()[0]):
                self.assertTrue(formatter.fullmatch(pin),
                                "native lock pin rejected by the provisioning pin format")


if __name__ == "__main__":
    unittest.main()
