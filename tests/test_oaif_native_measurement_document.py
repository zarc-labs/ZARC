# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.integration.oaif_measurement_document import admit_measurement_document


class MeasurementDocumentTests(unittest.TestCase):
    def test_exact_offset_does_not_apply_to_uncertainty(self):
        def shape(name,required):
            return {"$schema":"https://json-schema.org/draft/2020-12/schema",
                    "$id":"urn:test:"+name,"type":"object","required":required}
        schemas = {
            "measurement-document":shape("measurement",["semanticLibrary","timing","measurements"]),
            "semantic-library":shape("library",["units","quantities","frames","types"]),
            "timing":shape("timing",["clocks","observations","budgets"]),
        }
        def ratio(n,d=1):
            return {"numerator":str(n),"denominator":str(d)}
        dim = [1,0,0,0,0,0,0]
        doc = {"semanticLibrary":{
            "units":[{"id":"base","dimension":dim,"scale":ratio(1),"offset":ratio(0)},
                     {"id":"alt","dimension":dim,"scale":ratio(2),"offset":ratio(3)}],
            "quantities":[{"id":"q","dimension":dim,"unit":"base"}],"frames":[],"types":[]},
            "timing":{"clocks":[{"id":"clock","tickNs":ratio(1)}],
                      "observations":[{"id":"o","clock":"clock","ticks":"0","uncertaintyNs":"0"}],
                      "budgets":[]},
            "measurements":[{"id":"m","quantity":"q","unit":"alt","referenceFrame":None,
                "observation":"o","quality":"estimated","value":ratio(4),
                "absoluteUncertainty":ratio(1,2),"canonicalValue":ratio(11),"canonicalUncertainty":ratio(1)}]}
        self.assertEqual(admit_measurement_document(doc,schemas),"ADMIT")
        doc["measurements"][0]["canonicalUncertainty"] = ratio(4)
        self.assertEqual(admit_measurement_document(doc,schemas),"MEAS_CANONICAL_UNCERTAINTY")
