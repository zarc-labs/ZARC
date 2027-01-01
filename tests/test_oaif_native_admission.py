# SPDX-License-Identifier: Apache-2.0
"""The native command boundary refuses substituted schema bytes."""
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from tempfile import TemporaryDirectory
import unittest
from engineering.integration.oaif_admission import load_pinned_schemas, SCHEMA_DIGESTS
from engineering.integration.oaif_native import ContractValueError
from engineering.integration.oaif_schema_bundle import SCHEMA_BYTES
from engineering.integration.oaif_corpus_bundle import CORPUS_BYTES, CORPUS_DIGESTS
from engineering.tooling.verification import oaif_native_admit, check_oaif_contract


class AdmissionBoundaryTests(unittest.TestCase):
    def test_substituted_schema_refused(self):
        with TemporaryDirectory() as root:
            name = next(iter(SCHEMA_DIGESTS))
            (Path(root) / f"{name}.schema.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(ContractValueError) as error:
                load_pinned_schemas(root)
            self.assertEqual(error.exception.code, "SCHEMA_AUTHORITY")

    def test_native_authority_and_complete_contract_report(self):
        from engineering.integration.oaif_corpus import native_contract_report
        self.assertEqual(len(load_pinned_schemas()), 10)
        report = native_contract_report()
        self.assertEqual((report["status"], report["passed"], report["total"]), ("PASS", 459, 459))

    def test_exact_frozen_bundle_bytes(self):
        self.assertEqual(set(SCHEMA_BYTES), set(SCHEMA_DIGESTS))
        self.assertEqual(set(CORPUS_BYTES), set(CORPUS_DIGESTS))
        for blobs, digests in ((SCHEMA_BYTES, SCHEMA_DIGESTS),
                               (CORPUS_BYTES, CORPUS_DIGESTS)):
            for name, blob in blobs.items():
                with self.subTest(name=name):
                    self.assertEqual(sha256(blob).hexdigest(), digests[name])
                    json.loads(blob)

    def test_command_admits_released_document_and_refuses_duplicate_member(self):
        with TemporaryDirectory() as root:
            file = Path(root) / "document.json"
            file.write_bytes(CORPUS_BYTES["semantic-library.example.json"])
            output = StringIO()
            with patch("sys.argv", ["native_admit", str(file)]), redirect_stdout(output):
                self.assertEqual(oaif_native_admit.main(), 0)
            report = json.loads(output.getvalue())
            self.assertEqual(report["outcome"], "ADMIT")
            self.assertEqual(report["sourceSha256"], sha256(file.read_bytes()).hexdigest())
            self.assertIn("no product acceptance", report["scope"])
            file.write_bytes(b'{"format":"first","format":"second"}')
            output = StringIO()
            with patch("sys.argv", ["native_admit", str(file)]), redirect_stdout(output):
                self.assertEqual(oaif_native_admit.main(), 1)
            self.assertEqual(json.loads(output.getvalue())["outcome"], "PARSE_REFUSE")

    def test_cross_product_check_requires_both_repositories(self):
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
            check_oaif_contract.main(["--oaif", "."])
        self.assertEqual(error.exception.code, 2)
