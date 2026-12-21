# SPDX-License-Identifier: Apache-2.0
# SPDX-License-Identifier: Apache-2.0
import copy
import unittest

from engineering.local_exchange.json_schema import validate
from engineering.local_exchange.registry import (
    SchemaError, SchemaRegistry, OPERATION_CONTRACT_DEFINITION,
    OPERATION_CONTRACT_SCHEMA_ID, operation_contract, validate_operation_contract)


class RegistryTests(unittest.TestCase):
    def test_current_schema_resolves_and_has_digest(self):
        resolved = SchemaRegistry().resolve("zarc.inventory/1.0.0")
        self.assertEqual(resolved.schema["$id"], "zarc.inventory/1.0.0")
        self.assertEqual(len(resolved.sha256), 64)

    def test_incompatible_major_version_is_refused(self):
        with self.assertRaises(SchemaError) as context:
            SchemaRegistry().resolve("zarc.inventory/2.0.0")
        self.assertEqual(context.exception.code, "SCHEMA_INCOMPATIBLE")

    def test_unregistered_minor_and_patch_are_refused(self):
        for version in ("1.1.0", "1.0.1"):
            with self.assertRaises(SchemaError) as context:
                SchemaRegistry().resolve("zarc.inventory/" + version)
            self.assertEqual(context.exception.code, "SCHEMA_UNSUPPORTED")

    def test_unknown_schema_is_refused(self):
        with self.assertRaises(SchemaError) as context:
            SchemaRegistry().resolve("zarc.unknown/1.0.0")
        self.assertEqual(context.exception.code, "SCHEMA_UNKNOWN")


VALID_OPERATION = {
    "schema": "zarc.external-operation/1",
    "operation": "cooling.request",
    "type": "scalar",
    "unit": "percent",
    "authorized_role": "thermal-controller",
    "bounds": {"minimum": 0, "maximum": 100},
    "response": {"completion": "acknowledged_and_confirmed", "latency_class": "bounded"},
    "physical_effect": {"class": "actuation", "actuation_authority": False},
    "contract_version": "1.0.0",
}


class OperationContractTests(unittest.TestCase):
    def test_definition_is_a_valid_schema_and_copy_is_detached(self):
        self.assertEqual(validate(VALID_OPERATION, OPERATION_CONTRACT_DEFINITION), [])
        detached = operation_contract()
        detached["properties"]["unit"]["maxLength"] = 1
        self.assertEqual(OPERATION_CONTRACT_DEFINITION["properties"]["unit"]["maxLength"], 32)

    def test_valid_golden_fixture_conforms_and_confers_no_authority(self):
        result = validate_operation_contract(copy.deepcopy(VALID_OPERATION))
        self.assertEqual(result["schema_id"], OPERATION_CONTRACT_SCHEMA_ID)
        self.assertEqual(result["operation"], "cooling.request")
        self.assertEqual(result["physical_effect_class"], "actuation")
        self.assertEqual(result["actuation_authority"], "NOT CONFERRED BY CONTRACT")
        for effect in ("none", "indication"):
            record = dict(VALID_OPERATION, physical_effect={"class": effect,
                                                            "actuation_authority": False})
            self.assertEqual(validate_operation_contract(record)["physical_effect_class"], effect)

    def test_invalid_golden_fixtures_are_refused(self):
        mutations = [
            lambda r: r.pop("unit"),
            lambda r: r.pop("physical_effect"),
            lambda r: r.update(type="image"),
            lambda r: r.update(operation=""),
            lambda r: r.update(unit=""),
            lambda r: r["bounds"].pop("maximum"),
            lambda r: r["response"].update(latency_class="instant"),
            lambda r: r["physical_effect"].update(actuation_authority=True),
            lambda r: r.update(extra="not-in-contract"),
            lambda r: r.update(contract_version="v1"),
        ]
        for index, mutate in enumerate(mutations):
            record = copy.deepcopy(VALID_OPERATION)
            mutate(record)
            with self.subTest(mutation=index), self.assertRaises(SchemaError):
                validate_operation_contract(record)
        with self.assertRaises(SchemaError):
            validate_operation_contract(["not", "an", "object"])

    def test_incompatible_version_fixtures_are_refused(self):
        for version, code in (("2.0.0", "SCHEMA_INCOMPATIBLE"),
                              ("0.9.0", "SCHEMA_INCOMPATIBLE"),
                              ("1.1.0", "SCHEMA_UNSUPPORTED"),
                              ("1.0.1", "SCHEMA_UNSUPPORTED")):
            record = dict(VALID_OPERATION, contract_version=version)
            with self.subTest(version=version), self.assertRaises(SchemaError) as context:
                validate_operation_contract(record)
            self.assertEqual(context.exception.code, code)


if __name__ == "__main__":
    unittest.main()
