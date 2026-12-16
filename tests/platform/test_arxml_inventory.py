# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.platform.arxml_inventory import inspect_arxml


class ArxmlInventoryTests(unittest.TestCase):
    def fixture(self, content):
        return ('<AUTOSAR xmlns="http://autosar.org/schema/r4.0"><AR-PACKAGES><AR-PACKAGE>'
                '<SHORT-NAME>Vehicle</SHORT-NAME>' + content + '</AR-PACKAGE></AR-PACKAGES></AUTOSAR>').encode()

    def test_selected_package_inventory(self):
        report = inspect_arxml(self.fixture('<ELEMENTS><APPLICATION-SW-COMPONENT-TYPE><SHORT-NAME>Body</SHORT-NAME>'
                                            '</APPLICATION-SW-COMPONENT-TYPE><UNIT><SHORT-NAME>Unit</SHORT-NAME></UNIT></ELEMENTS>'))
        self.assertEqual([x["path"] for x in report["records"]], ["/Vehicle", "/Vehicle/Body"])
        self.assertEqual(report["unsupported_elements"][0]["path"], "/Vehicle/Unit")
        self.assertEqual(report["schema_conformance"], "NOT RUN")

    def test_nested_packages(self):
        report = inspect_arxml(self.fixture('<AR-PACKAGES><AR-PACKAGE><SHORT-NAME>Nested</SHORT-NAME></AR-PACKAGE></AR-PACKAGES>'))
        self.assertEqual(report["records"][1]["path"], "/Vehicle/Nested")

    def test_duplicate_and_invalid_xml(self):
        for data in (self.fixture('<ELEMENTS><UNIT><SHORT-NAME>X</SHORT-NAME></UNIT><UNIT><SHORT-NAME>X</SHORT-NAME></UNIT></ELEMENTS>'),
                     b'<!DOCTYPE AUTOSAR><AUTOSAR/>', b'<AUTOSAR/>', b'<invalid'):
            with self.assertRaises(ValueError):
                inspect_arxml(data)

if __name__ == "__main__":
    unittest.main()
