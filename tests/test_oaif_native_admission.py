# SPDX-License-Identifier: Apache-2.0
"""The native command boundary refuses substituted schema bytes."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from engineering.integration.oaif_admission import load_pinned_schemas, SCHEMA_DIGESTS
from engineering.integration.oaif_native import ContractValueError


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
