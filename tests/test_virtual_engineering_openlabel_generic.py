# SPDX-License-Identifier: Apache-2.0
import json
import unittest
from copy import deepcopy

from engineering.local_exchange.virtual_engineering_openlabel_generic import (
    import_openlabel_static_object_data, export_openlabel_static_object_data,
)
from engineering.local_exchange.virtual_engineering_project import ProjectError


def specimen():
    return {"openlabel": {"metadata": {"schema_version": "1.0.0"}, "objects": {
        "10": {"name": "Label ten", "type": "figure", "object_data": {
            "bbox": [{"name": "outline", "val": [11, 12, 3, 4], "attributes": {
                "text": [{"name": "description", "val": "caf�"}],
                "boolean": [{"name": "visible", "val": False}],
            }}],
            "num": [{"name": "maximum", "val": 2**53 - 1}, {"name": "minimum", "val": -(2**53 - 1)}],
            "text": [{"name": "empty", "val": ""}],
            "boolean": [{"name": "annotated", "val": True}],
            "vec": [{"name": "integer-order", "val": [8, -2, 8]}, {"name": "labels", "val": ["�", "a"]}],
        }},
        "2": {"name": "Label two", "type": "note", "object_data": {
            "text": [{"name": "note", "val": "sample"}],
        }},
    }}}


def encode(value):
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


class OpenLabelStaticGenericTests(unittest.TestCase):
    def test_lossless_semantics_and_numeric_object_order(self):
        original = specimen()
        normalized = import_openlabel_static_object_data(encode(original))
        self.assertEqual(normalized["format"], "zarc.static-object-labels/1")
        self.assertEqual([o["id"] for o in normalized["objects"]], ["2", "10"])
        self.assertEqual(normalized["objects"][1]["objectData"], original["openlabel"]["objects"]["10"]["object_data"])
        self.assertEqual(json.loads(export_openlabel_static_object_data(normalized)), original)
        self.assertEqual(import_openlabel_static_object_data(export_openlabel_static_object_data(normalized)), normalized)

    def test_empty_collection_and_simple_rectangles(self):
        raw = {"openlabel": {"metadata": {"schema_version": "1.0.0"}, "objects": {}}}
        self.assertEqual(json.loads(export_openlabel_static_object_data(import_openlabel_static_object_data(encode(raw)))), raw)
        raw["openlabel"]["objects"]["0"] = {"name": "shape", "type": "figure", "object_data": {
            "bbox": [{"name": "region", "val": [0, 0, 1, 1]}],
        }}
        self.assertEqual(json.loads(export_openlabel_static_object_data(import_openlabel_static_object_data(encode(raw)))), raw)

    def test_unsupported_values(self):
        changes = [
            ("num", 1.5), ("num", True), ("num", 2**53), ("num", -(2**53)),
            ("num", float("nan")), ("text", None), ("text", "a" * 4097), ("boolean", 1),
            ("vec", []), ("vec", [1, "two"]), ("vec", [False]), ("vec", [1.0]),
            ("vec", [0] * 257), ("bbox", [0, 0, 0, 1]),
        ]
        for kind, value in changes:
            with self.subTest(kind=kind, value=str(value)[:50]):
                raw = specimen()
                raw["openlabel"]["objects"]["10"]["object_data"][kind][0]["val"] = value
                with self.assertRaises(ProjectError):
                    import_openlabel_static_object_data(encode(raw))

    def test_reject_unsupported_context_and_duplicate_names(self):
        raw = specimen()
        raw["openlabel"]["metadata"]["schema_version"] = "1.1.0"
        with self.assertRaises(ProjectError):
            import_openlabel_static_object_data(encode(raw))
        raw = specimen()
        raw["openlabel"]["frames"] = {}
        with self.assertRaises(ProjectError):
            import_openlabel_static_object_data(encode(raw))
        for action in ("group", "name", "attributes", "nested"):
            with self.subTest(action=action):
                raw = specimen()
                item = raw["openlabel"]["objects"]["10"]["object_data"]
                if action == "group":
                    item["poly2d"] = []
                elif action == "name":
                    item["num"][0]["name"] = "outline"
                elif action == "attributes":
                    item["bbox"][0]["attributes"]["bbox"] = []
                else:
                    item["bbox"][0]["attributes"]["text"][0]["attributes"] = {}
                with self.assertRaises(ProjectError):
                    import_openlabel_static_object_data(encode(raw))

    def test_reject_duplicate_json_and_noncanonical_record_order(self):
        with self.assertRaises(ProjectError):
            import_openlabel_static_object_data(b'{"openlabel":{},"openlabel":{}}')
        doc = import_openlabel_static_object_data(encode(specimen()))
        swapped = deepcopy(doc)
        swapped["objects"].reverse()
        with self.assertRaises(ProjectError):
            export_openlabel_static_object_data(swapped)
        doc["objects"][1]["objectData"]["vec"][0]["val"] = [1, None]
        with self.assertRaises(ProjectError):
            export_openlabel_static_object_data(doc)
