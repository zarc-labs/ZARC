# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.integration.oaif_value_document import admit_value_document


class ValueDocumentTests(unittest.TestCase):
    def test_numeric_tokens_and_recursive_values(self):
        def fixture_schema(name,required):
            return {"$schema":"https://json-schema.org/draft/2020-12/schema",
                    "$id":"urn:test:"+name,"type":"object","required":required}
        schemas = {
            "value-document":fixture_schema("values",["semanticLibrary","entries"]),
            "semantic-library":fixture_schema("library",["units","quantities","frames","types"]),
            "timing":fixture_schema("timing",["clocks","observations","budgets"]),
        }
        doc = {"semanticLibrary":{"units":[],"quantities":[],"frames":[],
               "types":[{"id":"Octets","kind":"boundedBytes","maxBytes":2}]},
               "entries":[{"id":"sample","type":"bytes","value":[0,255]}]}
        self.assertEqual(admit_value_document(doc,schemas),"ADMIT")
        doc["entries"][0]["value"] = [1.0]
        self.assertEqual(admit_value_document(doc,schemas),"VALUE_TYPE")
        doc["entries"][0]["value"] = [True]
        self.assertEqual(admit_value_document(doc,schemas),"VALUE_TYPE")
        doc["entries"][0].update(type="@Octets",value=[256])
        self.assertEqual(admit_value_document(doc,schemas),"VALUE_LENGTH")
        doc["entries"][0].update(type="float64",value="7ff0000000000000")
        self.assertEqual(admit_value_document(doc,schemas),"VALUE_FLOAT")
