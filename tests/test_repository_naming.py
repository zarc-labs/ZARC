# SPDX-License-Identifier: Apache-2.0
"""Tests for the repository-wide path naming conventions."""
import json
import struct
import tempfile
import unittest
from pathlib import Path

from engineering.tooling.publication.check_terminology import (
    glb_text, load_exceptions, load_policy, normalized, python_identifier_issues,
    schema_property_issues, valid_directory, valid_filename, webp_text,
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
            self.assertTrue(valid_directory(root, "docs/3.0.0"))
            self.assertTrue(valid_directory(root, "docs/system-architecture"))
            self.assertFalse(valid_directory(root, "docs/SoftwareDesign"))
            self.assertFalse(valid_directory(root, "docs/not_a_package"))
            (root / "local_exchange").mkdir()
            (root / "local_exchange/__init__.py").touch()
            self.assertTrue(valid_directory(root, "local_exchange"))

    def test_toolchain_names(self):
        self.assertTrue(valid_filename("src/CMakeLists.txt"))
        self.assertTrue(valid_filename("LICENSES/MIT.txt"))
        self.assertTrue(valid_filename("LICENSE-MIT"))
        self.assertTrue(valid_filename("LICENSES/Apache-2.0.txt"))
        self.assertTrue(valid_filename("LICENSING.md"))
        self.assertTrue(valid_filename("src/engineering/tooling/verification/check_oaif_provider_graph.mjs"))
        self.assertTrue(valid_filename("src/engineering/tooling/verification/check_oaif_provider_mapping.mjs"))
        self.assertTrue(valid_filename("src/engineering/tooling/verification/oaif_provider_graph.mjs"))
        self.assertTrue(valid_filename("src/engineering/tooling/verification/oaif_provider_mapping.mjs"))
        self.assertFalse(valid_filename("docs/LICENSE-MIT"))
        self.assertFalse(valid_filename("src/other_module.mjs"))
        self.assertTrue(valid_filename(".github/PULL_REQUEST_TEMPLATE.md"))
        self.assertTrue(valid_filename("CODEOWNERS"))
        self.assertFalse(valid_filename("docs/CODEOWNERS"))
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(valid_directory(Path(tmp), ".github/ISSUE_TEMPLATE"))
            self.assertFalse(valid_directory(Path(tmp), "docs/ISSUE_TEMPLATE"))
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

    def test_schema_naming_distinguishes_declarations_from_instance_data(self):
        document = {
            "properties": {"properties": {"type": "string"}, "badName": {}},
            "examples": [{"properties": {"notASchema": 1}}],
            "default": {"properties": {"alsoNotASchema": 2}},
            "const": {"properties": {"notADeclaration": 3}},
            "$defs": {"record": {"properties": {"nestedName": {}}}},
            "allOf": [{"properties": {"combinedName": {}}}],
            "items": [{"properties": {"tupleName": {}}}],
            "prefixItems": [{"properties": {"prefixName": {}}}],
            "dependentSchemas": {"trigger": {"properties": {"dependentName": {}}}},
            "dependencies": {"trigger": {"properties": {"legacyName": {}}}},
            "patternProperties": {"^[A-Z]": {"properties": {"patternName": {}}}},
            "additionalProperties": {"properties": {"additionalName": {}}},
        }
        self.assertEqual(
            {name for _, name in schema_property_issues(document)},
            {"badName", "nestedName", "combinedName", "tupleName", "prefixName",
             "dependentName", "legacyName", "patternName", "additionalName"},
        )


    def test_schema_naming_visits_each_supported_schema_keyword(self):
        leaf = {"properties": {"badName": {}, "valid_name": True}}
        cases = []
        for keyword in ("properties", "patternProperties", "$defs", "definitions",
                        "dependentSchemas", "dependencies"):
            cases.append(({keyword: {"entry": leaf}},
                          f"$.{keyword}.entry.properties.badName"))
        for keyword in ("additionalProperties", "unevaluatedProperties",
                        "propertyNames", "items", "additionalItems", "contains",
                        "unevaluatedItems", "not", "if", "then", "else", "contentSchema"):
            cases.append(({keyword: leaf}, f"$.{keyword}.properties.badName"))
        for keyword in ("allOf", "anyOf", "oneOf", "prefixItems", "items"):
            cases.append(({keyword: [True, leaf, False]},
                          f"$.{keyword}[1].properties.badName"))
        for document, location in cases:
            with self.subTest(location=location):
                self.assertEqual(list(schema_property_issues(document)),
                                 [(location, "badName")])

    def test_schema_naming_does_not_visit_instance_annotations(self):
        instance = {"properties": {"notASchema": {"properties": {"nestedBad": {}}}}}
        document = {
            "default": instance,
            "const": instance,
            "examples": [instance],
            "enum": [instance],
            "dependencies": {"trigger": ["notADeclaration"]},
            "dependentRequired": {"trigger": ["alsoNotADeclaration"]},
            "required": ["notADeclaration"],
            "properties": {"valid_name": True, "other_name": False},
            "allOf": [True, False],
        }
        self.assertEqual(list(schema_property_issues(document)), [])
        for schema in (True, False):
            with self.subTest(schema=schema):
                self.assertEqual(list(schema_property_issues(schema)), [])

    def test_glb_metadata_is_scanned(self):
        payload = b'{"asset":{"version":"2.0","generator":"Test model"}} '
        header = struct.pack("<4sIII4s", b"glTF", 2, 20 + len(payload), len(payload), b"JSON")
        self.assertIn('    "generator": "Test model"', glb_text(header + payload))
        with self.assertRaises(ValueError):
            glb_text(header + payload[:-1])

    def test_inherited_and_aliased_overrides_are_recognised(self):
        source = """import unittest as ut
from unittest import TestCase as Base
class Middle(ut.TestCase):
    def setUp(self): pass
class Deep(Middle):
    def setUp(self): pass
class Aliased(Base):
    def tearDown(self): pass
class Plain:
    def setUp(self): pass
"""
        self.assertEqual([name for _, name, _ in python_identifier_issues(source)], ["setUp"])

    def test_constants_and_local_variables_follow_the_conventions(self):
        source = """MAX_COUNT = 4
Legacy = {}

def build(value):
    total, Count = 0, 1
    for itemIndex in range(2):
        pass
    return total
"""
        issues = list(python_identifier_issues(source))
        self.assertEqual([(name, preferred) for _, name, preferred in issues],
                         [("Legacy", "UPPER_SNAKE_CASE constant"),
                          ("Count", "snake_case variable"),
                          ("itemIndex", "snake_case variable")])

    def test_boolean_result_names_are_reported_without_gating(self):
        source = """def remaining(first, second):
    return first > second

def is_ready(state):
    return state == "ready"
"""
        issues = list(python_identifier_issues(source))
        self.assertEqual([name for _, name, _ in issues], ["remaining"])
        self.assertEqual(issues[0][2], "predicate name for a boolean result")

    def test_normalization_separates_acronym_runs(self):
        self.assertEqual(normalized("SDVStack"), "sdv stack")
        self.assertEqual(normalized("vehicleSpeed"), "vehicle speed")

    def test_policy_rejects_duplicate_terms_and_unknown_actions(self):
        base = {"schema": 1, "review_words": [], "acronyms": []}
        duplicate = base | {"terms": [{"term": "Fabric", "preferred": "Runtime", "action": "avoid"},
                                      {"term": "fabric", "preferred": "Runtime", "action": "avoid"}]}
        with self.assertRaisesRegex(ValueError, "duplicate or empty term"):
            load_policy(json.dumps(duplicate).encode())
        unknown = base | {"terms": [{"term": "Fabric", "preferred": "Runtime", "action": "delete"}]}
        with self.assertRaisesRegex(ValueError, "invalid term action"):
            load_policy(json.dumps(unknown).encode())
        with self.assertRaisesRegex(ValueError, "terms must be a non-empty list"):
            load_policy(json.dumps(base | {"terms": []}).encode())
        acronym = base | {"terms": [{"term": "Fabric", "preferred": "Runtime", "action": "avoid"}],
                          "acronyms": [{"acronym": "ECU", "expansion": ""}]}
        with self.assertRaisesRegex(ValueError, "empty acronym field"):
            load_policy(json.dumps(acronym).encode())

    def test_naming_exception_register_requires_reason_and_owner(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "docs" / "standards"
            target.mkdir(parents=True)
            register = target / "naming-exceptions.json"
            entry = {"path": "LICENSE", "reason": "licence filename", "owner": "maintainers",
                     "requirement": "license-metadata"}
            register.write_text(json.dumps({"schema": 1, "files": [entry], "directories": []}),
                                encoding="utf-8")
            self.assertEqual(load_exceptions(tmp)["files"]["LICENSE"]["owner"], "maintainers")
            register.write_text(json.dumps({"schema": 1, "files": [entry | {"owner": " "}],
                                            "directories": []}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "reason and owner"):
                load_exceptions(tmp)

    def test_glb_requires_the_binary_chunk_for_an_embedded_buffer(self):
        payload = json.dumps({"asset": {"version": "2.0"},
                              "buffers": [{"byteLength": 4}]}).encode()
        body = struct.pack("<I4s", len(payload), b"JSON") + payload
        data = struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body
        with self.assertRaisesRegex(ValueError, "binary chunk"):
            glb_text(data)
        binary = struct.pack("<I4s", 4, b"BIN\0") + b"\0" * 4
        complete = struct.pack("<4sII", b"glTF", 2, 12 + len(body) + len(binary)) + body + binary
        self.assertIn('"byteLength": 4', "\n".join(glb_text(complete)))

    def test_webp_xmp_is_scanned(self):
        image = b"VP8 " + struct.pack("<I", 2) + b"\x00\x00"
        xmp = b"XMP " + struct.pack("<I", 4) + b"test"
        body = b"WEBP" + image + xmp
        data = b"RIFF" + struct.pack("<I", len(body)) + body
        self.assertEqual(webp_text(data), ["test"])
        with self.assertRaises(ValueError):
            webp_text(data[:-1])

if __name__ == "__main__":
    unittest.main()
