# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.integration.oaif_semantics import admit_semantic_library


class SemanticLibraryAdmissionTests(unittest.TestCase):
    def test_exact_canonical_units_and_dependency_cycles(self):
        # Minimal structural fixture isolates semantic behavior.
        schema = {"type":"object","required":["units","quantities","frames","types"]}
        dimension = [1,0,0,0,0,0,0]
        doc = {
            "units":[{"id":"metre","dimension":dimension,
                      "scale":{"numerator":"1","denominator":"1"},
                      "offset":{"numerator":"0","denominator":"1"}}],
            "quantities":[{"id":"length","unit":"metre","dimension":dimension}],
            "frames":[],
            "types":[{"id":"vector","kind":"tensor","element":"int16","shape":[2,3]}],
        }
        self.assertEqual(admit_semantic_library(doc,schema),"ADMIT")
        self.assertEqual(admit_semantic_library({},schema),"SCHEMA")
        doc["units"][0]["scale"]["numerator"] = "2"
        self.assertEqual(admit_semantic_library(doc,schema),"SEM_CANONICAL_UNIT")
        doc["units"][0]["scale"]["numerator"] = "1"
        doc["types"][0]["shape"] = [1024,1025]
        self.assertEqual(admit_semantic_library(doc,schema),"SEM_TENSOR_SIZE")
        doc["types"] = [{"id":"loop","kind":"optional","element":"@loop"}]
        self.assertEqual(admit_semantic_library(doc,schema),"SEM_TYPE_CYCLE")
