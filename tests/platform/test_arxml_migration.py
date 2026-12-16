# SPDX-License-Identifier: Apache-2.0
import hashlib
import importlib.util
import unittest
from engineering.local_exchange.serialization import sha256_object
from engineering.platform.arxml_migration import migrate_arxml

# Synthetic subset grammar only; not an AUTOSAR-issued schema.
XSD = b"""<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"
 targetNamespace="http://autosar.org/schema/r4.0" elementFormDefault="qualified">
 <xs:element name="AUTOSAR"><xs:complexType><xs:sequence>
 <xs:element name="AR-PACKAGES"><xs:complexType><xs:sequence>
 <xs:any processContents="skip" minOccurs="1" maxOccurs="unbounded"/>
 </xs:sequence></xs:complexType></xs:element>
 </xs:sequence></xs:complexType></xs:element></xs:schema>"""
RAW = b"""<AUTOSAR xmlns="http://autosar.org/schema/r4.0"><AR-PACKAGES><AR-PACKAGE>
<SHORT-NAME>Demo</SHORT-NAME><ELEMENTS>
<SW-BASE-TYPE><SHORT-NAME>U8</SHORT-NAME><BASE-TYPE-SIZE>8</BASE-TYPE-SIZE><BASE-TYPE-ENCODING>NONE</BASE-TYPE-ENCODING></SW-BASE-TYPE>
<UNIT><SHORT-NAME>Percent</SHORT-NAME><DISPLAY-NAME>percent</DISPLAY-NAME></UNIT>
<COMPU-METHOD><SHORT-NAME>Scale</SHORT-NAME><CATEGORY>LINEAR</CATEGORY><COMPU-INTERNAL-TO-PHYS><COMPU-SCALES>
<COMPU-SCALE><COMPU-RATIONAL-COEFFS><COMPU-NUMERATOR><V>1</V><V>2</V></COMPU-NUMERATOR><COMPU-DENOMINATOR><V>4</V></COMPU-DENOMINATOR></COMPU-RATIONAL-COEFFS></COMPU-SCALE>
</COMPU-SCALES></COMPU-INTERNAL-TO-PHYS></COMPU-METHOD>
<IMPLEMENTATION-DATA-TYPE><SHORT-NAME>Level</SHORT-NAME><CATEGORY>VALUE</CATEGORY><SW-DATA-DEF-PROPS>
<SW-DATA-DEF-PROPS-VARIANTS><SW-DATA-DEF-PROPS-CONDITIONAL>
<BASE-TYPE-REF DEST="SW-BASE-TYPE">/Demo/U8</BASE-TYPE-REF>
<COMPU-METHOD-REF DEST="COMPU-METHOD">/Demo/Scale</COMPU-METHOD-REF>
<UNIT-REF DEST="UNIT">/Demo/Percent</UNIT-REF>
</SW-DATA-DEF-PROPS-CONDITIONAL></SW-DATA-DEF-PROPS-VARIANTS></SW-DATA-DEF-PROPS></IMPLEMENTATION-DATA-TYPE>
<SENDER-RECEIVER-INTERFACE><SHORT-NAME>Interface</SHORT-NAME><DATA-ELEMENTS><VARIABLE-DATA-PROTOTYPE>
<SHORT-NAME>Level</SHORT-NAME><TYPE-TREF DEST="IMPLEMENTATION-DATA-TYPE">/Demo/Level</TYPE-TREF>
<INIT-VALUE><NUMERICAL-VALUE-SPECIFICATION><VALUE>0</VALUE></NUMERICAL-VALUE-SPECIFICATION></INIT-VALUE>
</VARIABLE-DATA-PROTOTYPE></DATA-ELEMENTS></SENDER-RECEIVER-INTERFACE>
<APPLICATION-SW-COMPONENT-TYPE><SHORT-NAME>Body</SHORT-NAME><PORTS><R-PORT-PROTOTYPE><SHORT-NAME>Input</SHORT-NAME>
<REQUIRED-INTERFACE-TREF DEST="SENDER-RECEIVER-INTERFACE">/Demo/Interface</REQUIRED-INTERFACE-TREF>
</R-PORT-PROTOTYPE></PORTS></APPLICATION-SW-COMPONENT-TYPE>
</ELEMENTS></AR-PACKAGE></AR-PACKAGES></AUTOSAR>"""


@unittest.skipUnless(importlib.util.find_spec("lxml"), "optional lxml unavailable")
class ArxmlMigrationTests(unittest.TestCase):
    def setUp(self):
        self.allocation = {"schema": "zarc.arxml-interface-allocation/1", "edition": "synthetic-r4",
                           "rights": {"basis": "SYNTHETIC", "review_sha256": "a"*64},
                           "component": "/Demo/Body",
                           "signals": {"/Demo/Body/Input/Level": {"native_id": "level", "invalid_raw": 255}}}

    def migrate(self, raw=RAW):
        return migrate_arxml(raw, XSD, self.allocation,
                             expected_source_sha256=hashlib.sha256(raw).hexdigest(),
                             expected_xsd_sha256=hashlib.sha256(XSD).hexdigest(),
                             expected_allocation_sha256=sha256_object(self.allocation))

    def test_golden_semantics(self):
        report = self.migrate()
        self.assertEqual(report["translation_result"], "CANDIDATE")
        row, = report["candidate_configuration"]["signals"]
        self.assertEqual(row, {"source_id": "/Demo/Body/Input/Level", "native_id": "level",
                               "type": "uint8", "unit": "percent", "direction": "receive",
                               "scale_numerator": 1, "scale_denominator": 2,
                               "offset_numerator": 1, "offset_denominator": 4,
                               "initial_raw": 0, "invalid_raw": 255})
        self.assertEqual(report, self.migrate())

    def test_identical_computation_and_signed_output(self):
        start = RAW.index(b"<CATEGORY>LINEAR</CATEGORY>")
        end = RAW.index(b"</COMPU-METHOD>", start)
        raw = RAW[:start] + b"<CATEGORY>IDENTICAL</CATEGORY>" + RAW[end:]
        report = self.migrate(raw)
        self.assertEqual(report["translation_result"], "CANDIDATE")
        row, = report["candidate_configuration"]["signals"]
        self.assertEqual((row["scale_numerator"], row["scale_denominator"],
                          row["offset_numerator"], row["offset_denominator"]), (1, 1, 0, 1))
        self.assertEqual(row["unit"], "percent")
        signed = raw.replace(b"<BASE-TYPE-ENCODING>NONE", b"<BASE-TYPE-ENCODING>2C")
        signed = signed.replace(b"<R-PORT-PROTOTYPE>", b"<P-PORT-PROTOTYPE>").replace(
            b"</R-PORT-PROTOTYPE>", b"</P-PORT-PROTOTYPE>").replace(
            b"REQUIRED-INTERFACE-TREF", b"PROVIDED-INTERFACE-TREF").replace(
            b"<VALUE>0</VALUE>", b"<VALUE>-5</VALUE>")
        self.allocation["signals"]["/Demo/Body/Input/Level"]["invalid_raw"] = -128
        report = self.migrate(signed)
        self.assertEqual(report["translation_result"], "CANDIDATE")
        row, = report["candidate_configuration"]["signals"]
        self.assertEqual((row["type"], row["direction"], row["initial_raw"], row["invalid_raw"]),
                         ("int8", "send", -5, -128))

    def test_identity_rejects_untranslated_transform(self):
        report = self.migrate(RAW.replace(b"<CATEGORY>LINEAR", b"<CATEGORY>IDENTICAL"))
        self.assertEqual(report["translation_result"], "HOLD")
        self.assertIsNone(report["candidate_configuration"])

    def test_losses_block_unattended_output(self):
        for raw in (RAW.replace(b"/Demo/U8", b"/Demo/Missing"),
                    RAW.replace(b"<VALUE>0</VALUE>", b"<VALUE>256</VALUE>"),
                    RAW.replace(b"<CATEGORY>LINEAR", b"<CATEGORY>TEXTTABLE"),
                    RAW.replace(b"</VARIABLE-DATA-PROTOTYPE>", b"<UNKNOWN>1</UNKNOWN></VARIABLE-DATA-PROTOTYPE>")):
            with self.subTest(raw=raw[-100:]):
                report = self.migrate(raw)
                self.assertEqual(report["translation_result"], "HOLD")
                self.assertIsNone(report["candidate_configuration"])
                self.assertTrue(report["losses"])

    def test_rights_and_source_pins(self):
        with self.assertRaises(ValueError):
            migrate_arxml(RAW, XSD, self.allocation, expected_source_sha256="0"*64,
                          expected_xsd_sha256=hashlib.sha256(XSD).hexdigest(),
                          expected_allocation_sha256=sha256_object(self.allocation))
        self.allocation["rights"]["basis"] = "UNKNOWN"
        with self.assertRaises(ValueError):
            self.migrate()

if __name__ == "__main__":
    unittest.main()
