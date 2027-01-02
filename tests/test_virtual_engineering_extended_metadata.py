# SPDX-License-Identifier: Apache-2.0
import json
import unittest
from copy import deepcopy
from engineering.local_exchange.virtual_engineering_project import ProjectError
from engineering.local_exchange.virtual_engineering_static_geometry import import_static_geometry, export_static_geometry
from engineering.local_exchange.virtual_engineering_ros_references import import_msg_reference_schema, export_msg_reference_schema
from engineering.local_exchange.virtual_engineering_arxml_inventory import inventory_arxml_names
from engineering.local_exchange.virtual_engineering_fmi_metadata import import_fmi_scalar_metadata, export_fmi_scalar_metadata
from engineering.local_exchange.virtual_engineering_openlabel_generic import import_openlabel_static_object_data, export_openlabel_static_object_data


class ExtendedMetadataTests(unittest.TestCase):
    def test_static_geometry(self):
        raw = b'<planView><geometry s="0" x="0" y="0" hdg="0" length="2"><line/></geometry><geometry s="2" x="2" y="0" hdg="0" length="3"><spiral curvStart="0" curvEnd="-0.125"/></geometry><geometry s="5" x="4" y="-1" hdg="0.5" length="1"><arc curvature="-0.125"/></geometry></planView>'
        doc = import_static_geometry(raw, "1.8.1")
        self.assertEqual(doc["segments"][1]["parameters"], {"curvStart": "0", "curvEnd": "-0.125"})
        self.assertEqual(doc["curvatureUnit"], "1/metre")
        self.assertEqual(import_static_geometry(export_static_geometry(doc), "1.8.1"), doc)
        for bad in (raw.replace(b'curvEnd="-0.125"', b'curvEnd="0"'),
                    raw.replace(b'curvature="-0.125"', b'curvature="0"'),
                    raw.replace(b's="5"', b's="6"')):
            with self.assertRaises(ProjectError):
                import_static_geometry(bad, "1.8.1")
        with self.assertRaises(ProjectError):
            import_static_geometry(raw, "1.7.0")

    def test_message_references(self):
        raw = b"example_pkg/Specimen[<=8] samples\nLocalLabel label\nuint32 count\n"
        doc = import_msg_reference_schema(raw)
        self.assertEqual([row["kind"] for row in doc["fields"]], ["named", "named", "primitive"])
        self.assertEqual(export_msg_reference_schema(doc), raw)
        for bad in (b"example_pkg/Specimen[0] samples", b"uint32 count 1", b"foo/bar invalid",
                    b"LocalLabel label\nLocalLabel label", b"LocalLabel<=3 label"):
            with self.assertRaises(ProjectError):
                import_msg_reference_schema(bad)
        doc["referenceResolution"] = "PASS"
        with self.assertRaises(ProjectError):
            export_msg_reference_schema(doc)

    def test_arxml_inventory_and_explicit_loss(self):
        raw = b'<AUTOSAR xmlns="http://autosar.org/schema/r4.0"><AR-PACKAGES><AR-PACKAGE><SHORT-NAME>Demo</SHORT-NAME><ELEMENTS><COMPOSITION-SW-COMPONENT-TYPE><SHORT-NAME>View</SHORT-NAME><PORTS/></COMPOSITION-SW-COMPONENT-TYPE></ELEMENTS><AR-PACKAGES><AR-PACKAGE><SHORT-NAME>Nested</SHORT-NAME></AR-PACKAGE></AR-PACKAGES></AR-PACKAGE></AR-PACKAGES></AUTOSAR>'
        doc = inventory_arxml_names(raw, "R23-11")
        self.assertEqual(doc["packages"], ["/Demo", "/Demo/Nested"])
        self.assertEqual(doc["elements"], [{"path": "/Demo/View", "kind": "COMPOSITION-SW-COMPONENT-TYPE",
                                            "omittedChildElements": 1, "omittedAttributes": 0}])
        self.assertIn("omitted", doc["loss"])
        with self.assertRaises(ProjectError):
            inventory_arxml_names(raw, "R24-11")
        with self.assertRaises(ProjectError):
            inventory_arxml_names(raw.replace(b"Nested", b"bad/name"), "R23-11")

    def test_fmi_metadata(self):
        raw = b'<ModelVariables><ScalarVariable name="specimen" valueReference="4294967295" causality="parameter"><Real unit="s" start="1.250"/></ScalarVariable><ScalarVariable name="label" valueReference="2"><String start=""/></ScalarVariable></ModelVariables>'
        doc = import_fmi_scalar_metadata(raw, "2.0")
        self.assertEqual(doc["variables"][0]["typeAttributes"], {"unit": "s", "start": "1.250"})
        self.assertEqual(doc["variables"][1]["typeAttributes"], {"start": ""})
        self.assertEqual(import_fmi_scalar_metadata(export_fmi_scalar_metadata(doc), "2.0"), doc)
        with self.assertRaises(ProjectError):
            import_fmi_scalar_metadata(raw.replace(b"4294967295", b"4294967296"), "2.0")
        with self.assertRaises(ProjectError):
            import_fmi_scalar_metadata(raw, "3.0")
        modified = deepcopy(doc)
        modified["execution"] = "PASS"
        with self.assertRaises(ProjectError):
            export_fmi_scalar_metadata(modified)

    def test_openlabel_exact_points(self):
        raw = {"openlabel": {"metadata": {"schema_version": "1.0.0"}, "objects": {
            "1": {"name": "fictional shape", "type": "figure", "object_data": {
                "point2d": [{"name": "a", "val": [-1, 2]}],
                "point3d": [{"name": "b", "val": [3, 0, 5]}]}}}}}
        encode = lambda x: json.dumps(x).encode()
        doc = import_openlabel_static_object_data(encode(raw))
        self.assertEqual(json.loads(export_openlabel_static_object_data(doc)), raw)
        for value in ([1, 2], [1, 0, 2.5], [1, True, 2], [1, 2, 2**53]):
            bad = deepcopy(raw)
            bad["openlabel"]["objects"]["1"]["object_data"]["point3d"][0]["val"] = value
            with self.assertRaises(ProjectError):
                import_openlabel_static_object_data(encode(bad))


if __name__ == "__main__":
    unittest.main()
