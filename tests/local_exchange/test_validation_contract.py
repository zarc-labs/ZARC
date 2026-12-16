# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.local_exchange.validate import ValidationResult


class ValidationContractTests(unittest.TestCase):
    def test_report_shape_and_warning_only_verdict(self):
        result = ValidationResult()
        result.warn("OPTIONAL", "Unknown optional value", "inventory")
        result.check("inventory", "PASS", "one record")
        self.assertEqual(result.to_dict(), {
            "verdict": "PASS", "error_count": 0, "warning_count": 1,
            "errors": [],
            "warnings": [{"code": "OPTIONAL", "message": "Unknown optional value", "location": "inventory"}],
            "checks": [{"check": "inventory", "status": "PASS", "detail": "one record"}]})
        result.error("CONFLICT", "Conflicting values", "inventory")
        self.assertEqual(result.to_dict()["verdict"], "FAIL")
        self.assertEqual(result.to_dict()["error_count"], 1)
        self.assertEqual(result.to_dict()["errors"], [
            {"code": "CONFLICT", "message": "Conflicting values", "location": "inventory"}])

if __name__ == "__main__":
    unittest.main()
