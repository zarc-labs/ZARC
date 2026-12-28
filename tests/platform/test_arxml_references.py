# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.platform.arxml_references import inspect_references


def document(elements):
    return ('<AUTOSAR xmlns="http://autosar.org/schema/r4.0"><AR-PACKAGES>'
            '<AR-PACKAGE><SHORT-NAME>P</SHORT-NAME><ELEMENTS>' + elements +
            '</ELEMENTS></AR-PACKAGE></AR-PACKAGES></AUTOSAR>').encode()


def component(path, dest="SENDER-RECEIVER-INTERFACE"):
    return document('<APPLICATION-SW-COMPONENT-TYPE><SHORT-NAME>C</SHORT-NAME>'
                    f'<REQUIRED-INTERFACE-TREF DEST="{dest}">{path}</REQUIRED-INTERFACE-TREF>'
                    '</APPLICATION-SW-COMPONENT-TYPE>')


def interface(kind="SENDER-RECEIVER-INTERFACE"):
    return document(f'<{kind}><SHORT-NAME>I</SHORT-NAME></{kind}>')


class ArxmlReferenceTests(unittest.TestCase):
    def test_cross_document_and_determinism(self):
        a, b = component("/P/I"), interface()
        report = inspect_references({"a": a, "b": b})
        self.assertEqual(report, inspect_references({"b": b, "a": a}))
        self.assertEqual(report["targets"]["/P"]["documents"], ["a", "b"])
        self.assertEqual(report["references"][0]["status"], "MATCH")
        self.assertEqual(report["literal_reference_check"], "PASS")
        self.assertEqual(report["schema_conformance"], "NOT RUN")

    def test_unresolved_dest_and_unsupported(self):
        for path, dest, kind, expected in (
            ("/P/Absent", "SENDER-RECEIVER-INTERFACE", "SENDER-RECEIVER-INTERFACE", "UNRESOLVED"),
            ("/P/I", "SERVICE-INTERFACE", "SENDER-RECEIVER-INTERFACE", "DEST_MISMATCH_OR_UNSUPPORTED"),
            ("/P/I", "OTHER", "OTHER", "UNSUPPORTED_TARGET"),
            ("P/I", "SENDER-RECEIVER-INTERFACE", "SENDER-RECEIVER-INTERFACE", "UNSUPPORTED_REFERENCE"),
            ("/P/I", "", "SENDER-RECEIVER-INTERFACE", "UNSUPPORTED_REFERENCE"),
        ):
            with self.subTest(path=path, dest=dest, kind=kind):
                result = inspect_references({"a": component(path, dest), "b": interface(kind)})
                self.assertEqual(result["literal_reference_check"], "HOLD")
                self.assertEqual(result["references"][0]["status"], expected)

    def test_duplicate_non_package_refused(self):
        with self.assertRaisesRegex(ValueError, "duplicate target: /P/I"):
            inspect_references({"a": interface(), "b": interface()})

    def test_bounds_and_parser_refusal(self):
        for docs in ({}, {"bad/id": interface()}, {"a": b'<!DOCTYPE AUTOSAR><AUTOSAR/>'},
                     {str(i): interface() for i in range(17)}):
            with self.subTest(docs=len(docs)), self.assertRaises(ValueError):
                inspect_references(docs)
        refs = '<TYPE-TREF DEST="AR-PACKAGE">/P</TYPE-TREF>' * 4097
        with self.assertRaisesRegex(ValueError, "reference budget"):
            inspect_references({"a": document('<SERVICE-INTERFACE><SHORT-NAME>I</SHORT-NAME>' + refs + '</SERVICE-INTERFACE>')})

    def test_no_references_not_run(self):
        self.assertEqual(inspect_references({"a": interface()})["literal_reference_check"], "NOT RUN")

    def test_selected_nested_data_element_reference(self):
        target = document('<SENDER-RECEIVER-INTERFACE><SHORT-NAME>I</SHORT-NAME>'
                          '<DATA-ELEMENTS><VARIABLE-DATA-PROTOTYPE><SHORT-NAME>Speed</SHORT-NAME>'
                          '</VARIABLE-DATA-PROTOTYPE></DATA-ELEMENTS></SENDER-RECEIVER-INTERFACE>')
        source = component("/P/I/Speed", "VARIABLE-DATA-PROTOTYPE")
        result = inspect_references({"source": source, "target": target})
        self.assertEqual(result["references"][0]["status"], "MATCH")
        self.assertEqual(result["targets"]["/P/I/Speed"]["kind"], "VARIABLE-DATA-PROTOTYPE")


if __name__ == "__main__":
    unittest.main()
