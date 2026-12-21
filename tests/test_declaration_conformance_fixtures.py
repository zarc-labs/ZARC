"""Exercise the selected public declaration structure fixture kit."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jsonschema import Draft202012Validator
from engineering.tooling.verification.declaration_conformance_fixtures import run_suite

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "interfaces/schemas/local-engineering/conformance.schema.json"
SUITE = ROOT / "tests/fixtures/conformance/declaration-structure-v1.json"
EXCHANGE_SCHEMA = ROOT / "interfaces/schemas/local-engineering/exchange-package.schema.json"
EXCHANGE_SUITE = ROOT / "tests/fixtures/conformance/exchange-package-v1.json"
EXCHANGE_REPORT_SCHEMA = (ROOT / "tests/fixtures/conformance/exchange-package-fixture-report.schema.json")
EXCHANGE_PROFILE = "zarc.exchange-package/1.0.0"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class DeclarationConformanceFixtureTests(unittest.TestCase):
    def run_kit(self, schema=SCHEMA, suite=SUITE, **pins):
        return run_suite(schema, suite, **{
            "schema_sha256": digest(schema), "suite_sha256": digest(suite), **pins})

    def test_published_vectors_reproduce_expected_verdicts(self):
        result = self.run_kit()
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(len(result["rows"]), 9)
        self.assertEqual({row["category"] for row in result["rows"]},
                         {"positive", "negative", "boundary"})
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result, self.run_kit())
        report_schema = json.loads((SUITE.parent / "declaration-structure-report.schema.json").read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(report_schema)
        Draft202012Validator(report_schema).validate(result)

    def test_changed_input_pin_refused(self):
        for field in ("schema_sha256", "suite_sha256"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.run_kit(**{field: "0" * 64})

    def test_boundary_oracle_mismatch_fails(self):
        with TemporaryDirectory() as tmp:
            candidate = json.loads(SUITE.read_text(encoding="utf-8"))
            next(case for case in candidate["cases"] if case["id"] ==
                 "zero-profiles")["expected_valid"] = True
            path = Path(tmp) / "suite.json"
            path.write_text(json.dumps(candidate), encoding="utf-8")
            report = self.run_kit(suite=path)
            self.assertEqual(report["result"], "FAIL")
            self.assertEqual([row["id"] for row in report["rows"] if row["result"] ==
                              "FAIL"], ["zero-profiles"])

    def test_duplicate_and_missing_categories_refused(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "suite.json"
            baseline = json.loads(SUITE.read_text(encoding="utf-8"))
            for cases in (baseline["cases"] + baseline["cases"][:1],
                          [row for row in baseline["cases"] if row["category"] != "boundary"]):
                path.write_text(json.dumps({**baseline, "cases": cases}), encoding="utf-8")
                with self.assertRaises(ValueError):
                    self.run_kit(suite=path)

    def test_duplicate_json_and_schema_reference_refused(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "schema.json"
            path.write_text('{"x":1,"x":2}', encoding="utf-8")
            with self.assertRaises(ValueError):
                self.run_kit(schema=path)
            schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
            schema["$ref"] = "urn:unsupported"
            path.write_text(json.dumps(schema), encoding="utf-8")
            with self.assertRaises(ValueError):
                self.run_kit(schema=path)


class ExchangePackageFixtureTests(unittest.TestCase):
    def run_kit(self, schema=EXCHANGE_SCHEMA, suite=EXCHANGE_SUITE, **pins):
        return run_suite(schema, suite, profile=EXCHANGE_PROFILE, **{
            "schema_sha256": digest(schema), "suite_sha256": digest(suite), **pins})

    def test_published_vectors_reproduce_expected_verdicts(self):
        result = self.run_kit()
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(len(result["rows"]), 9)
        self.assertEqual({row["category"] for row in result["rows"]},
                         {"positive", "negative", "boundary"})
        self.assertEqual(result["profile"], "zarc.exchange-package/1.0.0")
        self.assertEqual(result["fixture_version"], "zarc.exchange-package-fixtures/1")
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result, self.run_kit())
        report_schema = json.loads(EXCHANGE_REPORT_SCHEMA.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(report_schema)
        Draft202012Validator(report_schema).validate(result)

    def test_changed_input_pin_refused(self):
        for field in ("schema_sha256", "suite_sha256"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.run_kit(**{field: "0" * 64})

    def test_unsupported_profile_refused(self):
        with self.assertRaises(ValueError):
            run_suite(EXCHANGE_SCHEMA, EXCHANGE_SUITE, profile="zarc.unknown/1.0.0",
                      schema_sha256=digest(EXCHANGE_SCHEMA),
                      suite_sha256=digest(EXCHANGE_SUITE))

    def test_boundary_oracle_mismatch_fails(self):
        with TemporaryDirectory() as tmp:
            candidate = json.loads(EXCHANGE_SUITE.read_text(encoding="utf-8"))
            next(case for case in candidate["cases"] if case["id"] ==
                 "empty-schema-registry")["expected_valid"] = True
            path = Path(tmp) / "suite.json"
            path.write_text(json.dumps(candidate), encoding="utf-8")
            report = self.run_kit(suite=path)
            self.assertEqual(report["result"], "FAIL")
            self.assertEqual([row["id"] for row in report["rows"] if row["result"] ==
                              "FAIL"], ["empty-schema-registry"])

    def test_wrong_profile_schema_identity_refused(self):
        with self.assertRaises(ValueError):
            run_suite(SCHEMA, EXCHANGE_SUITE, profile=EXCHANGE_PROFILE,
                      schema_sha256=digest(SCHEMA),
                      suite_sha256=digest(EXCHANGE_SUITE))


if __name__ == "__main__":
    unittest.main()
