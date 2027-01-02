# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import json
import unittest

from engineering.local_exchange.serialization import canonical_bytes
from engineering.local_exchange.virtual_engineering_project import ProjectError
from engineering.local_exchange.virtual_engineering_openlabel import (
    import_openlabel_static_boxes, export_openlabel_static_boxes,
)


class OpenLabelStaticTests(unittest.TestCase):
    def setUp(self):
        self.source = {"openlabel": {"metadata": {"schema_version": "1.0.0"}, "objects": {
            "12": {"name": "second specimen", "type": "Sample", "object_data": {"bbox": [{"name": "outline", "val": [20, 40, 10, 8]}]}},
            "2": {"name": "first specimen", "type": "Sample", "object_data": {"bbox": [
                {"name": "outline", "val": [1, 2, 3, 4]}, {"name": "label", "val": [5, 6, 1, 1]}]}}
        }}}

    def test_round_trip_exact_static_shapes(self):
        converted = import_openlabel_static_boxes(canonical_bytes(self.source))
        self.assertEqual([x["id"] for x in converted["objects"]], ["2", "12"])
        self.assertEqual(converted["objects"][0]["boxes"][0]["val"], [1, 2, 3, 4])
        output = export_openlabel_static_boxes(converted)
        self.assertEqual(json.loads(output), self.source)
        self.assertEqual(import_openlabel_static_boxes(output), converted)

    def test_refuse_version_and_unsupported_constructs(self):
        for edit in (lambda x: x["openlabel"]["metadata"].update(schema_version="2.0.0"),
                     lambda x: x["openlabel"].update(frames={}),
                     lambda x: x["openlabel"]["objects"]["2"]["object_data"]["bbox"][0].update(attributes={}),
                     lambda x: x["openlabel"]["objects"]["2"]["object_data"]["bbox"][0].update(val=[1, 2, 0, 4]),
                     lambda x: x["openlabel"]["objects"]["2"]["object_data"]["bbox"][0].update(val=[1, 2, 3.5, 4])):
            altered = deepcopy(self.source)
            edit(altered)
            with self.assertRaises(ProjectError):
                import_openlabel_static_boxes(canonical_bytes(altered))

    def test_refuse_noncanonical_normalized_order(self):
        converted = import_openlabel_static_boxes(canonical_bytes(self.source))
        converted["objects"].reverse()
        with self.assertRaises(ProjectError):
            export_openlabel_static_boxes(converted)


if __name__ == "__main__":
    unittest.main()
