# SPDX-License-Identifier: Apache-2.0
import hashlib
import importlib.util
import unittest
from engineering.platform.arxml_schema import validate_arxml

XSD = b'''<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"
 targetNamespace="http://autosar.org/schema/r4.0" elementFormDefault="qualified">
 <xs:element name="AUTOSAR"><xs:complexType><xs:sequence>
 <xs:element name="AR-PACKAGES" type="xs:string"/>
 </xs:sequence></xs:complexType></xs:element></xs:schema>'''
VALID = b'<AUTOSAR xmlns="http://autosar.org/schema/r4.0"><AR-PACKAGES/></AUTOSAR>'


@unittest.skipUnless(importlib.util.find_spec("lxml"), "optional lxml unavailable")
class ArxmlSchemaTests(unittest.TestCase):
    def check(self, raw=VALID, schema=XSD):
        return validate_arxml(raw, schema, expected_schema_sha256=hashlib.sha256(schema).hexdigest())

    def test_actual_schema_validation(self):
        report = self.check()
        self.assertEqual(report, self.check())
        self.assertEqual(report["xsd_check"], "PASS")
        self.assertEqual(report["semantic_conformance"], "NOT RUN")
        invalid = self.check(VALID.replace(b"AR-PACKAGES", b"OTHER"))
        self.assertEqual(invalid["xsd_check"], "FAIL")
        self.assertTrue(invalid["diagnostics"])

    def test_digest_and_composition_refused(self):
        with self.assertRaisesRegex(ValueError, "fingerprint mismatch"):
            validate_arxml(VALID, XSD, expected_schema_sha256="0" * 64)
        schema = XSD.replace(b"<xs:element name=", b'<xs:include schemaLocation="other.xsd"/><xs:element name=', 1)
        with self.assertRaisesRegex(ValueError, "external schema"):
            self.check(schema=schema)

    def test_invalid_inputs_refused(self):
        for raw in (b"", b"<AUTOSAR/>", b"<!DOCTYPE AUTOSAR>" + VALID, b"<", b"\xff", b"x" * (1024 * 1024 + 1)):
            with self.subTest(raw=raw[:30]), self.assertRaises(ValueError):
                self.check(raw)
        for schema in (b"<x/>", XSD.replace(b'xs:string', b'xs:NotAType'), b"<!DOCTYPE schema>" + XSD):
            with self.subTest(schema=schema[:30]), self.assertRaises(ValueError):
                self.check(schema=schema)

if __name__ == "__main__":
    unittest.main()
