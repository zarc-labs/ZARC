# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest

from engineering.local_exchange.virtual_engineering_project import ProjectError
from engineering.local_exchange.virtual_engineering_ros_schema import (
    import_msg_schema, export_msg_schema, compare_msg_schemas,
)


class OfflineRosSchemaTests(unittest.TestCase):
    def test_round_trip_scalar_string_and_arrays(self):
        source = b"# Fictional specimen labels\nuint64 specimen_id\nstring<=64 label\nint32[3] samples\nfloat64[<=8] estimates\nstring[] aliases\n"
        schema = import_msg_schema(source)
        self.assertEqual(schema["fields"][1], {"name": "label", "primitive": "string", "stringLimit": 64, "array": "scalar", "arrayLimit": None})
        self.assertEqual(schema["fields"][2]["array"], "fixed")
        self.assertEqual(schema["fields"][3]["arrayLimit"], 8)
        self.assertEqual(schema["fields"][4]["array"], "unbounded")
        self.assertEqual(import_msg_schema(export_msg_schema(schema)), schema)

    def test_refuse_unsupported_constructs(self):
        for value in (b"OtherType specimen", b"uint8 FLAG=1", b"uint32 quantity 2", b"---", b"int32[0] samples",
                      b"int32<=3 specimen", b"string BAD", b"uint8 a\nuint8 a", b"uint8 sample__id"):
            with self.subTest(value=value), self.assertRaises(ProjectError):
                import_msg_schema(value)

    def test_compare_does_not_infer_compatibility(self):
        before = import_msg_schema(b"uint32 specimen_id\nstring label\nuint8 number\n")
        after = import_msg_schema(b"string<=64 label\nuint32 specimen_id\nfloat32 estimate\n")
        report = compare_msg_schemas(before, after)
        self.assertEqual(report["added"], ["estimate"])
        self.assertEqual(report["removed"], ["number"])
        self.assertEqual(report["changed"], ["label"])
        self.assertTrue(report["orderChanged"])
        self.assertEqual(report["runtimeCompatibility"], "NOT ASSESSED")
        invalid = deepcopy(before)
        invalid["runtimeCompatibility"] = "verified"
        with self.assertRaises(ProjectError):
            export_msg_schema(invalid)


if __name__ == "__main__":
    unittest.main()
