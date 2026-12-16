"""Exercise restoration of the real H0 synthetic fixture and archive framing."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engineering.local_exchange.archive_retrieval import (
    _decode, _encode, archive_package, verify_archive,
)
from engineering.local_exchange.registry import SchemaError
from engineering.local_exchange.serialization import sha256_file
from engineering.local_exchange.verify_package import verify_package
from tests.local_exchange.test_package import make_package


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class ArchiveCodecTests(unittest.TestCase):
    def test_roundtrip_is_deterministic(self):
        files = {"manifest.json": b"{}", "artifacts/fixture.json": b"fixture"}
        raw = _encode(files)
        self.assertEqual(raw, _encode(dict(reversed(list(files.items())))))
        self.assertEqual(_decode(raw, digest(raw)), files)
        with self.assertRaises(ValueError):
            _decode(raw, "0" * 64)

    def test_unavailable_manifest_or_ambiguous_names_rejected(self):
        for files in ({"artifact.json": b""},
                      {"manifest.json": b"", "A.json": b"", "a.json": b""},
                      {"manifest.json": b"", "artifact": b"", "artifact/x": b""},
                      {"manifest.json": b"", "A/x": b"", "a/y": b""}):
            with self.subTest(files=list(files)):
                with self.assertRaises(ValueError):
                    _encode(files)


class ArchiveRetrievalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.package = Path(self.temp.name) / "source"
        make_package(self.package)
        self.pin = sha256_file(self.package / "manifest.json")
        self.raw = archive_package(self.package, expected_manifest_sha256=self.pin)

    def verify(self, raw=None, **kwargs):
        raw = self.raw if raw is None else raw
        return verify_archive(raw, **{"expected_archive_sha256": digest(raw),
                                      "expected_manifest_sha256": self.pin, **kwargs})

    def test_fresh_restore_agrees_with_existing_verifier(self):
        expected = verify_package(self.package)
        before = {p.relative_to(self.package): p.read_bytes()
                  for p in self.package.rglob("*") if p.is_file()}
        self.assertEqual(self.raw, archive_package(self.package, expected_manifest_sha256=self.pin))
        result = self.verify()
        self.assertEqual(result["interpretation"], "PASS")
        self.assertEqual(result["verification"], expected)
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result["independent_review"], "NOT RUN")
        self.assertEqual(result["restored_file_count"], len(before))
        self.assertEqual(result["restored_bytes"], sum(map(len, before.values())))
        self.assertEqual(before, {p.relative_to(self.package): p.read_bytes()
                                  for p in self.package.rglob("*") if p.is_file()})

    def test_wrong_trusted_pins_and_changed_artifact_refused(self):
        with self.assertRaises(ValueError):
            self.verify(expected_archive_sha256="0" * 64)
        with self.assertRaises(ValueError):
            self.verify(expected_manifest_sha256="0" * 64)
        files = _decode(self.raw, digest(self.raw))
        files["artifacts/inventory.json"] = b"{}"
        self.assertEqual(self.verify(_encode(files))["interpretation"], "FAIL")

    def test_missing_artifact_refused_and_missing_dependency_reported(self):
        files = _decode(self.raw, digest(self.raw))
        del files["artifacts/inventory.json"]
        with self.assertRaises(ValueError):
            self.verify(_encode(files))
        with patch("engineering.local_exchange.registry.SchemaRegistry",
                   side_effect=SchemaError("SCHEMA_REGISTRY_MISSING", "fixture")):
            result = self.verify()
        self.assertEqual(result["interpretation"], "BLOCKED")
        self.assertTrue(result["unavailable_dependencies"])
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_source_with_undeclared_file_cannot_be_archived(self):
        (self.package / "extra.json").write_text("{}", encoding="utf-8")
        with self.assertRaises(ValueError):
            archive_package(self.package, expected_manifest_sha256=self.pin)


if __name__ == "__main__":
    unittest.main()
