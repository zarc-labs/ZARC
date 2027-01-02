# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.integration.virtual_engineering_project import ProjectError
from engineering.integration.virtual_engineering_openscenario_metadata import (
    import_openscenario_catalog_metadata, export_openscenario_catalog_metadata,
)


class OpenScenarioMetadataTests(unittest.TestCase):
    def test_round_trip_empty_catalog(self):
        raw = b'<OpenSCENARIO><FileHeader revMajor="1" revMinor="2" date="2026-01-01T00:00:00Z" description="Fictional specimen inventory" author="Example"/><Catalog name="Specimens"/></OpenSCENARIO>'
        record = import_openscenario_catalog_metadata(raw)
        self.assertEqual(record["sourceVersion"], "1.2.0")
        self.assertEqual(record["catalogName"], "Specimens")
        self.assertEqual(record["header"]["description"], "Fictional specimen inventory")
        self.assertEqual(import_openscenario_catalog_metadata(export_openscenario_catalog_metadata(record)), record)

    def test_refuse_nonmetadata_and_version(self):
        raw = b'<OpenSCENARIO><FileHeader revMajor="1" revMinor="2" date="2026-01-01T00:00:00Z" description="Example" author="Example"/><Catalog/></OpenSCENARIO>'
        for changed in (raw.replace(b'revMinor="2"', b'revMinor="3"'),
                        raw.replace(b'<Catalog/>', b'<Catalog><Unsupported/></Catalog>'),
                        raw.replace(b'<Catalog/>', b'<Unsupported/>')):
            with self.assertRaises(ProjectError):
                import_openscenario_catalog_metadata(changed)

    def test_license_text_preserves_all_admitted_line_breaks(self):
        raw = b'<OpenSCENARIO><FileHeader revMajor="1" revMinor="2" date="2026-01-01T00:00:00Z" description="Example" author="Example"><License name="Fictional">First&#13;Second&#10;Third&#13;&#10;Fourth &amp; final</License></FileHeader><Catalog/></OpenSCENARIO>'
        record = import_openscenario_catalog_metadata(raw)
        self.assertEqual(record["header"]["license"]["text"], "First\rSecond\nThird\r\nFourth & final")
        encoded = export_openscenario_catalog_metadata(record)
        self.assertEqual(import_openscenario_catalog_metadata(encoded), record)


if __name__ == "__main__":
    unittest.main()
