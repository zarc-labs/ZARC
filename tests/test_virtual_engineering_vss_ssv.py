# SPDX-License-Identifier: Apache-2.0
import json
import unittest
from copy import deepcopy
from fractions import Fraction

from engineering.integration.oaif_schema_bundle import SCHEMA_BYTES
from engineering.integration.oaif_semantics import admit_semantic_library
from engineering.integration.virtual_engineering_project import ProjectError
from engineering.integration.virtual_engineering_vss_descriptions import (
    import_vss_descriptions, export_vss_descriptions, derive_oaif_semantics,
)
from engineering.integration.virtual_engineering_ssv_parameters import (
    import_ssv_parameters, export_ssv_parameters,
)


def raw_vss():
    return {"Specimen": {"type": "branch", "description": "Fictional engineering catalog"},
            "Specimen.Width": {"type": "sensor", "description": "Fictional specimen width",
                               "datatype": "uint32", "unit": "mm"},
            "Specimen.Label": {"type": "attribute", "description": "Fictional specimen label", "datatype": "string"},
            "Specimen.Visible": {"type": "attribute", "description": "Fictional annotation", "datatype": "boolean"}}


def encode(raw):
    return json.dumps(raw).encode()


class VssDescriptionsTests(unittest.TestCase):
    def test_content_addressed_library_distinguishes_semantics(self):
        from engineering.integration.virtual_engineering_vss_descriptions import derive_versioned_oaif_semantics
        from engineering.local_exchange.serialization import sha256_object
        identities = []
        for unit in ("mm", "cm", "km"):
            raw = raw_vss()
            raw["Specimen.Width"]["unit"] = unit
            doc = import_vss_descriptions(encode(raw), "4.2")
            legacy = derive_oaif_semantics(doc)
            versioned = derive_versioned_oaif_semantics(doc)
            library = versioned["semanticLibrary"]
            self.assertEqual(legacy["semanticLibrary"]["library"], "org.example.vssDescriptions")
            self.assertEqual(library["library"], "org.example.vssDescriptions." + sha256_object(legacy["semanticLibrary"]))
            self.assertEqual(admit_semantic_library(library, json.loads(SCHEMA_BYTES["semantic-library"])), "ADMIT")
            self.assertEqual(derive_versioned_oaif_semantics(doc), versioned)
            self.assertEqual(versioned["source"], doc)
            identities.append(library["library"])
        self.assertEqual(len(set(identities)), 3)

    def test_exact_semantic_derivation_admitted_by_frozen_schema(self):
        raw = raw_vss()
        doc = import_vss_descriptions(encode(raw), "4.2")
        self.assertEqual(json.loads(export_vss_descriptions(doc)), raw)
        derived = derive_oaif_semantics(doc)
        lib = derived["semanticLibrary"]
        self.assertEqual(admit_semantic_library(lib, json.loads(SCHEMA_BYTES["semantic-library"])), "ADMIT")
        self.assertEqual(lib["quantities"], [{"id": "Specimen.Width", "meaning": "Fictional specimen width",
                                             "dimension": [1,0,0,0,0,0,0], "unit": "metre"}])
        fields = {f["name"]: f for f in lib["types"][0]["fields"]}
        self.assertEqual(fields["Specimen.Width"]["unit"], "millimetre")
        self.assertEqual(fields["Specimen.Width"]["type"], "uint32")
        self.assertEqual(fields["Specimen.Visible"]["type"], "bool")
        unit = lib["units"][1]
        scale = Fraction(int(unit["scale"]["numerator"]), int(unit["scale"]["denominator"]))
        self.assertEqual(1250 * scale, Fraction(5,4))
        self.assertTrue(derived["semanticLoss"])
        self.assertEqual(derived["independentQualification"], "NOT RUN")
        self.assertEqual(derived["source"], doc)

    def test_reject_unsupported_and_invalid(self):
        for key, value in (("unit", "incompatible"), ("datatype", "float[]"), ("type", "unknown"), ("default", 1)):
            data = raw_vss()
            data["Specimen.Width"][key] = value
            with self.subTest(key=key), self.assertRaises(ProjectError):
                import_vss_descriptions(encode(data), "4.2")
        data = raw_vss()
        del data["Specimen"]
        with self.assertRaises(ProjectError):
            import_vss_descriptions(encode(data), "4.2")
        with self.assertRaises(ProjectError):
            import_vss_descriptions(encode(raw_vss()), "5.0")

    def test_metric_length_units_preserve_exact_scale_and_canonical_order(self):
        raw = raw_vss()
        for path, unit, datatype in (("Length", "m", "float"),
                                     ("Height", "cm", "uint16"),
                                     ("Distance", "km", "double"),
                                     ("Gap", "cm", "uint32")):
            raw["Specimen." + path] = {"type": "sensor", "description": "Fictional " + path,
                                       "datatype": datatype, "unit": unit}
        doc = import_vss_descriptions(encode(raw), "4.2")
        self.assertEqual(json.loads(export_vss_descriptions(doc)), raw)
        derived = derive_oaif_semantics(doc)
        lib = derived["semanticLibrary"]
        self.assertEqual(admit_semantic_library(lib, json.loads(SCHEMA_BYTES["semantic-library"])), "ADMIT")
        expected = [("metre", "m", Fraction(1)), ("millimetre", "mm", Fraction(1, 1000)),
                    ("centimetre", "cm", Fraction(1, 100)), ("kilometre", "km", Fraction(1000))]
        self.assertEqual([(u["id"], u["symbol"], Fraction(int(u["scale"]["numerator"]),
                          int(u["scale"]["denominator"]))) for u in lib["units"]], expected)
        self.assertTrue(all(u["dimension"] == [1, 0, 0, 0, 0, 0, 0] and
                            u["offset"] == {"numerator": "0", "denominator": "1"} for u in lib["units"]))
        self.assertTrue(all(q["unit"] == "metre" for q in lib["quantities"]))
        fields = {f["name"]: f for f in lib["types"][0]["fields"]}
        self.assertEqual(fields["Specimen.Height"]["unit"], "centimetre")
        self.assertEqual(fields["Specimen.Distance"]["unit"], "kilometre")
        self.assertEqual(fields["Specimen.Gap"]["unit"], "centimetre")
        self.assertEqual(125 * expected[2][2], Fraction(5, 4))
        self.assertEqual(Fraction(3, 2) * expected[3][2], Fraction(1500))
        self.assertEqual(derive_oaif_semantics(import_vss_descriptions(encode(dict(reversed(list(raw.items())))), "4.2")), derived)

    def test_metric_unit_on_nonnumeric_field_is_not_admitted(self):
        raw = raw_vss()
        for unit in ("cm", "km", "CM", "s", "seconds", None, [], {}):
            raw["Specimen.Label"]["unit"] = unit
            with self.subTest(unit=unit), self.assertRaises(ProjectError):
                import_vss_descriptions(encode(raw), "4.2")

        raw = raw_vss()
        for unit in ("CM", "s", "seconds", None, [], {}):
            raw["Specimen.Width"]["unit"] = unit
            with self.subTest(unit=unit), self.assertRaises(ProjectError):
                import_vss_descriptions(encode(raw), "4.2")


class SsvParametersTests(unittest.TestCase):
    def setUp(self):
        self.raw = b'<ParameterSet xmlns="http://ssp-standard.org/SSP1/SystemStructureParameterValues" name="Fictional" version="2.0"><Parameters><Parameter name="count"><UInt64 value="18446744073709551615"/></Parameter><Parameter name="label"><String value=""/></Parameter><Parameter name="scale"><Real value="1.250"/></Parameter><Parameter name="visible"><Boolean value="0"/></Parameter></Parameters></ParameterSet>'

    def test_scalar_values_and_exact_round_trip(self):
        doc = import_ssv_parameters(self.raw)
        self.assertEqual(doc["parameters"], [
            {"name": "count", "type": "UInt64", "value": "18446744073709551615"},
            {"name": "label", "type": "String", "value": ""},
            {"name": "scale", "type": "Real", "value": "1.25"},
            {"name": "visible", "type": "Boolean", "value": "false"}])
        self.assertEqual(import_ssv_parameters(export_ssv_parameters(doc)), doc)
        self.assertEqual(doc["binding"], "NOT RUN")

    def test_refuse_version_units_bounds_and_duplicates(self):
        for invalid in (self.raw.replace(b'version="2.0"', b'version="1.0"'),
                        self.raw.replace(b'18446744073709551615', b'18446744073709551616'),
                        self.raw.replace(b'<Real value=', b'<Real unit="m" value='),
                        self.raw.replace(b'name="scale"', b'name="count"'),
                        self.raw.replace(b'1.250', b'NaN')):
            with self.assertRaises(ProjectError):
                import_ssv_parameters(invalid)
        doc = import_ssv_parameters(self.raw)
        doc["binding"] = "PASS"
        with self.assertRaises(ProjectError):
            export_ssv_parameters(doc)


if __name__ == "__main__":
    unittest.main()
