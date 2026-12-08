"""Engineering Studio project and evidence admission regression tests."""
# SPDX-License-Identifier: MIT
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from engineering.local_exchange.serialization import canonical_bytes, sha256_object
from engineering.local_exchange.studio_project import SCHEMA, plan, project, seal, verify_native, write_view
from simulation.renode.lab import case_plan, digest


class StudioProjectTests(unittest.TestCase):
    def setUp(self):
        self.p = {"schema": SCHEMA, "name": "<local project>", "source_commit": "a" * 40,
                  "cases": ["smoke"], "timeout": 30}

    def test_project_and_plan_are_deterministic(self):
        result = plan(self.p)
        self.assertEqual(result, seal(result["record"]))
        self.assertEqual(result, plan(self.p))
        self.assertEqual(result["record"]["native_execution"], "NOT RUN")
        self.assertEqual(result["record"]["cases"][0]["suite"], case_plan("smoke")[1])
        result["record"]["project"]["cases"].append("gpio")
        self.assertEqual(self.p["cases"], ["smoke"])

    def test_unicode_record_uses_shared_canonical_digest(self):
        value = {"name": "Prüfung – véhicule – 車", "nested": {"β": "é", "a": 1}}
        envelope = seal(value)
        self.assertEqual(envelope["record_sha256"], sha256_object(value))
        self.assertEqual(canonical_bytes(value), canonical_bytes(dict(reversed(list(value.items())))))
        self.assertEqual(json.loads(canonical_bytes(value)), value)
        unicode_project = dict(self.p, name=value["name"])
        result = plan(unicode_project)
        self.assertEqual(result["record_sha256"], sha256_object(result["record"]))
        self.assertEqual(result, plan(unicode_project))

    def test_invalid_project_rejected(self):
        for change in ({"schema": "unknown"}, {"cases": ["../smoke"]},
                       {"cases": ["smoke", "smoke"]}, {"timeout": True},
                       {"source_commit": "main"}, {"command": "custom"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                project(dict(self.p, **change))

    def fixture(self, root):
        source, output = root / "source", root / "output"
        folder = output / "smoke"
        checkout = folder / "checkout"
        suite = case_plan("smoke")[1]
        images = case_plan("smoke")[3]
        for base in (source, checkout):
            path = base / suite
            path.parent.mkdir(parents=True)
            path.write_text("*** Test Cases ***\nExample\n    No Operation\n")
        for image in images:
            path = checkout / image
            path.parent.mkdir(parents=True)
            path.write_bytes(b"fixture image")
        xml = checkout / "robot_output.xml"
        xml.write_text('<robot><suite><test name="Example"><status status="PASS"/></test>'
                       '<status status="PASS"/></suite></robot>')
        item = {"case": "smoke", "source_commit": self.p["source_commit"], "status": "PASS",
                "acceptance": "NOT RUN", "suite_sha256": digest(source / suite),
                "declared_tests": ["Example"], "tests": 1, "robot_sha256": digest(xml),
                "elf_sha256": {name: digest(checkout / name) for name in images}}
        summary = {"source_commit": self.p["source_commit"], "scope": "SIL development only",
                   "acceptance": "NOT RUN", "selected_cases": ["smoke"], "results": [item],
                   "status": "PASS"}
        (folder / "result.json").write_text(json.dumps(item))
        (output / "summary.json").write_text(json.dumps(summary))
        return source, output, xml

    @patch("engineering.local_exchange.studio_project.git_head", return_value="a" * 40)
    def test_local_fixture_consistency_and_tampering(self, _head):
        with tempfile.TemporaryDirectory() as tmp:
            source, output, xml = self.fixture(Path(tmp))
            result = verify_native(self.p, output, source)
            self.assertEqual(result["record"]["native_execution"], "PASS")
            self.assertEqual(result["record"]["acceptance"], "NOT RUN")
            xml.write_text(xml.read_text() + "\n")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                verify_native(self.p, output, source)

    @patch("engineering.local_exchange.studio_project.git_head", return_value="a" * 40)
    def test_incomplete_or_wrong_revision_refused(self, _head):
        with tempfile.TemporaryDirectory() as tmp:
            source, output, _ = self.fixture(Path(tmp))
            with self.assertRaisesRegex(ValueError, "revision"):
                verify_native(dict(self.p, source_commit="b" * 40), output, source)
            summary = json.loads((output / "summary.json").read_text())
            summary["results"] = []
            (output / "summary.json").write_text(json.dumps(summary))
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                verify_native(self.p, output, source)

    @patch("engineering.local_exchange.studio_project.git_head", return_value="a" * 40)
    def test_failed_result_not_promoted(self, _head):
        with tempfile.TemporaryDirectory() as tmp:
            source, output, _ = self.fixture(Path(tmp))
            item = {"case": "smoke", "source_commit": self.p["source_commit"],
                    "status": "FAIL", "acceptance": "NOT RUN"}
            (output / "smoke/result.json").write_text(json.dumps(item))
            summary = json.loads((output / "summary.json").read_text())
            summary.update(results=[item], status="FAIL")
            (output / "summary.json").write_text(json.dumps(summary))
            self.assertEqual(verify_native(self.p, output, source)["record"]["native_execution"], "FAIL")

    def test_offline_view_escaped_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "view"
            write_view(folder, plan(self.p))
            page = (folder / "index.html").read_text()
            self.assertIn("&lt;local project&gt;", page)
            self.assertIn("Acceptance NOT RUN", page)
            with self.assertRaises(FileExistsError):
                write_view(folder, plan(self.p))


if __name__ == "__main__":
    unittest.main()
