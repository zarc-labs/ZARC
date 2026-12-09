"""Tests for the repository-wide path naming conventions."""
import struct
import tempfile
import unittest
from pathlib import Path

from engineering.tooling.publication.check_terminology import (
    glb_text, webp_text, python_identifier_issues, schema_property_issues, valid_directory, valid_filename,
)


class RepositoryNamingTests(unittest.TestCase):
    def test_document_names(self):
        self.assertTrue(valid_filename("docs/software-requirements.pdf"))
        self.assertTrue(valid_filename("docs/adr/ADR-0001-interface-contract.md"))
        self.assertFalse(valid_filename("docs/Software Requirements.md"))

    def test_source_names(self):
        self.assertTrue(valid_filename("src/vehicle_controller.cpp"))
        self.assertTrue(valid_filename("src/services/__init__.py"))
        self.assertFalse(valid_filename("src/VehicleController.cpp"))
        self.assertFalse(valid_filename("src/vehicle-controller.py"))

    def test_directory_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertTrue(valid_directory(root, "docs/5.0.0"))
            self.assertTrue(valid_directory(root, "docs/system-architecture"))
            self.assertFalse(valid_directory(root, "docs/SoftwareDesign"))
            self.assertFalse(valid_directory(root, "docs/not_a_package"))
            (root / "local_exchange").mkdir()
            (root / "local_exchange/__init__.py").touch()
            self.assertTrue(valid_directory(root, "local_exchange"))

    def test_toolchain_names(self):
        self.assertTrue(valid_filename("src/CMakeLists.txt"))
        self.assertTrue(valid_filename("LICENSES/MIT.txt"))
        self.assertTrue(valid_filename(".github/PULL_REQUEST_TEMPLATE.md"))
        self.assertTrue(valid_filename(".github/ISSUE_TEMPLATE.md"))
        self.assertFalse(valid_filename("docs/PULL_REQUEST_TEMPLATE.md"))
        self.assertTrue(valid_filename("simulation/renode/nucleo_h743zi.repl"))
        self.assertFalse(valid_filename("docs/nucleo_h743zi.repl"))

    def test_exact_native_toolchain_paths(self):
        for path in (
            "simulation/os-profiles/freertos-mps2/FreeRTOSConfig.h",
            "simulation/os-profiles/freertos-mps2/startup.S",
            "simulation/vehicle/ros-service/zarc_service_fixture_interfaces/srv/Exchange.srv",
            "website/studio-workspace.js",
        ):
            self.assertTrue(valid_filename(path), path)
        for path in ("docs/FreeRTOSConfig.h", "src/startup.S", "docs/Exchange.srv",
                     "website/studio_workspace.js"):
            self.assertFalse(valid_filename(path), path)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("zarc_micro_service_peer", "zarc_service_fixture_interfaces"):
                rel = "simulation/vehicle/ros-service/" + name
                package = root / rel / "package.xml"
                package.parent.mkdir(parents=True)
                self.assertFalse(valid_directory(root, rel))
                package.write_text("<package><name>other</name></package>")
                self.assertFalse(valid_directory(root, rel))
                package.write_text("<package><name>" + name + "</name></package>")
                self.assertTrue(valid_directory(root, rel))
                self.assertFalse(valid_directory(root, "docs/" + name))

    def test_python_declarations_and_framework_overrides(self):
        source = """class VehicleController:
    def read_speed(self): pass
    def readSpeed(self): pass
class _PrivateHelper: pass
class bad_class: pass
class Handler(BaseHTTPRequestHandler):
    def do_GET(self): pass
class Cases(unittest.TestCase):
    def setUp(self): pass
    def tearDown(self): pass
class Other:
    def setUp(self): pass
"""
        self.assertEqual(
            [name for _, name, _ in python_identifier_issues(source)],
            ["bad_class", "readSpeed", "setUp"],
        )

    def test_unittest_result_framework_callbacks(self):
        source = """class RecordingResult(unittest.TextTestResult):
    def startTest(self, test): pass
    def addError(self, test, err): pass
    def addSubTest(self, test, subtest, err): pass
    def recordOutcome(self): pass
class Unrelated:
    def addError(self, test, err): pass
"""
        self.assertEqual(
            [name for _, name, _ in python_identifier_issues(source)],
            ["recordOutcome", "addError"],
        )

    def test_schema_property_names(self):
        document = {"properties": {"vehicle_speed": {"type": "number"},
                                  "vehicleState": {"properties": {"is_ready": {},
                                                                 "bad-key": {}}}}}
        self.assertEqual([name for _, name in schema_property_issues(document)],
                         ["vehicleState", "bad-key"])

    def test_glb_metadata_is_scanned(self):
        payload = b'{"asset":{"version":"2.0","generator":"Test model"}} '
        header = struct.pack("<4sIII4s", b"glTF", 2, 20 + len(payload), len(payload), b"JSON")
        self.assertIn('    "generator": "Test model"', glb_text(header + payload))
        with self.assertRaises(ValueError):
            glb_text(header + payload[:-1])

    def test_webp_xmp_is_scanned(self):
        image = b"VP8 " + struct.pack("<I", 2) + b"\x00\x00"
        xmp = b"XMP " + struct.pack("<I", 4) + b"test"
        body = b"WEBP" + image + xmp
        data = b"RIFF" + struct.pack("<I", len(body)) + body
        self.assertEqual(webp_text(data), ["test"])
        with self.assertRaises(ValueError):
            webp_text(data[:-1])
