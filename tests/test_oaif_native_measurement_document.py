# SPDX-License-Identifier: Apache-2.0
import unittest
import json
from copy import deepcopy

from engineering.integration.oaif_measurement_document import (
    admit_measurement_document, convert_measurement_document_unit,
)
from engineering.integration.oaif_native import ContractValueError
from engineering.integration.oaif_corpus_bundle import CORPUS_BYTES
from engineering.integration.oaif_schema_bundle import SCHEMA_BYTES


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

class MeasurementDocumentEditingTests(unittest.TestCase):
    def setUp(self):
        self.document = json.loads(CORPUS_BYTES["measurement-document.example.json"])
        self.schemas = {name: json.loads(SCHEMA_BYTES[name])
                        for name in ("measurement-document", "semantic-library", "timing")}
        self.assertEqual(admit_measurement_document(self.document, self.schemas), "ADMIT")

    def edit(self, identifier, unit, document=None):
        return convert_measurement_document_unit(
            self.document if document is None else document, identifier, unit, self.schemas)

    def test_exact_unit_edits_round_trip_without_mutating_source(self):
        original = deepcopy(self.document)
        converted = self.edit("Speed", "metresPerSecond")
        speed = converted["measurements"][0]
        self.assertEqual(speed["value"], {"numerator": "10", "denominator": "1"})
        self.assertEqual(speed["absoluteUncertainty"], {"numerator": "1", "denominator": "2"})
        expected = deepcopy(original)
        expected["measurements"][0].update(unit="metresPerSecond", value=speed["value"],
                                           absoluteUncertainty=speed["absoluteUncertainty"])
        self.assertEqual(converted, expected)
        self.assertEqual(self.document, original)
        self.assertEqual(admit_measurement_document(json.loads(json.dumps(converted)), self.schemas), "ADMIT")
        self.assertEqual(self.edit("Speed", "kilometresPerHour", converted), original)

        temperature = self.edit("Temperature", "kelvin")
        self.assertEqual(temperature["measurements"][1]["value"],
                         {"numerator": "5863", "denominator": "20"})
        self.assertEqual(temperature["measurements"][1]["absoluteUncertainty"],
                         {"numerator": "2", "denominator": "1"})
        self.assertEqual(self.edit("Temperature", "celsius", temperature), original)

    def test_missing_observation_remains_missing(self):
        original = deepcopy(self.document)
        result = self.edit("MissingSpeed", "kilometresPerHour")
        expected = deepcopy(original)
        expected["measurements"][2]["unit"] = "kilometresPerHour"
        self.assertEqual(result, expected)
        self.assertEqual(self.document, original)
        self.assertEqual(admit_measurement_document(result, self.schemas), "ADMIT")

    def test_invalid_edits_refuse_without_mutating_input(self):
        invalid = deepcopy(self.document)
        invalid["measurements"][0]["canonicalUncertainty"] = {"numerator": "0", "denominator": "1"}
        overflow = deepcopy(self.document)
        sample = overflow["measurements"][0]
        wide = {"numerator": str(2**63 - 1), "denominator": "1"}
        sample.update(unit="metresPerSecond", value=wide, canonicalValue=wide,
                      absoluteUncertainty=sample["canonicalUncertainty"])
        self.assertEqual(admit_measurement_document(overflow, self.schemas), "ADMIT")
        for document, identifier, unit, code in (
            (self.document, "missing-id", "metresPerSecond", "MEAS_EDIT_ID"),
            (self.document, "Speed", "unknown-unit", "MEAS_UNIT"),
            (self.document, "Speed", "kelvin", "MEAS_DIMENSION"),
            (self.document, "MissingSpeed", "kelvin", "MEAS_DIMENSION"),
            (invalid, "Speed", "metresPerSecond", "MEAS_CANONICAL_UNCERTAINTY"),
            (overflow, "Speed", "kilometresPerHour", "VALUE_OVERFLOW"),
        ):
            before = deepcopy(document)
            with self.subTest(identifier=identifier, unit=unit, code=code):
                with self.assertRaises(ContractValueError) as error:
                    self.edit(identifier, unit, document)
                self.assertEqual(error.exception.code, code)
                self.assertEqual(document, before)
