# SPDX-License-Identifier: Apache-2.0
import unittest
import json
from copy import deepcopy
from decimal import Decimal

from engineering.integration.oaif_measurement_document import (
    admit_measurement_document, convert_measurement_document_unit,
    create_measurement_document, import_measurement_document, export_measurement_document,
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

    def test_create_document_derives_only_missing_canonical_fields(self):
        original = deepcopy(self.document)
        records = deepcopy(original["measurements"])
        for row in records:
            row.pop("canonicalValue", None)
            row.pop("canonicalUncertainty", None)
        before = deepcopy(records)
        result = create_measurement_document(original["semanticLibrary"], original["timing"],
                                             records, self.schemas)
        self.assertEqual(result, original)
        self.assertEqual(records, before)
        self.assertEqual(self.document, original)
        invalid = deepcopy(records)
        invalid[0]["canonicalValue"] = {"numerator": "0", "denominator": "1"}
        with self.assertRaises(ContractValueError) as error:
            create_measurement_document(original["semanticLibrary"], original["timing"],
                                        invalid, self.schemas)
        self.assertEqual(error.exception.code, "MEAS_CANONICAL_VALUE")
        invalid = deepcopy(records)
        invalid[2]["value"] = {"numerator": "0", "denominator": "1"}
        with self.assertRaises(ContractValueError) as error:
            create_measurement_document(original["semanticLibrary"], original["timing"],
                                        invalid, self.schemas)
        self.assertEqual(error.exception.code, "SCHEMA")

    def test_raw_artifact_round_trip_and_exact_integer_tokens(self):
        original = deepcopy(self.document)
        original["measurements"][0]["source"] = "Fictional µ measurement"
        payload = export_measurement_document(original, self.schemas)
        self.assertIsInstance(payload, bytes)
        self.assertEqual(import_measurement_document(payload, self.schemas), original)
        self.assertEqual(import_measurement_document(payload.decode("utf-8"), self.schemas), original)
        compact = json.dumps(original, separators=(",", ":"))
        self.assertIn('"dimension":[1,', compact)
        for token in ("1.0", "1e0", "100e-2"):
            variant = compact.replace('"dimension":[1,', f'"dimension":[{token},', 1)
            self.assertEqual(import_measurement_document(variant, self.schemas), original)
        for token in ("1.0000000000000000001", "1e-1", "1e100", "9007199254740993"):
            variant = compact.replace('"dimension":[1,', f'"dimension":[{token},', 1)
            with self.assertRaises(ContractValueError) as error:
                import_measurement_document(variant, self.schemas)
            self.assertEqual(error.exception.code, "SCHEMA")
        invalid = deepcopy(original)
        invalid["format"] = "oaif.measurement-document/99"
        for operation, argument in ((import_measurement_document, json.dumps(invalid)),
                                    (export_measurement_document, invalid)):
            with self.assertRaises(ContractValueError) as error:
                operation(argument, self.schemas)
            self.assertEqual(error.exception.code, "SCHEMA")
        invalid = deepcopy(original)
        invalid["semanticLibrary"]["units"][0]["dimension"][0] = Decimal("NaN")
        with self.assertRaises(ContractValueError) as error:
            export_measurement_document(invalid, self.schemas)
        self.assertEqual(error.exception.code, "SCHEMA")
        with self.assertRaises(ContractValueError) as error:
            import_measurement_document("[]", self.schemas)
        self.assertEqual(error.exception.code, "PARSE_REFUSE")
