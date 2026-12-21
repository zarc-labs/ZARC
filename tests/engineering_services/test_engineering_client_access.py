# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.services.engineering_client_access import (
    AccessError, EngineeringClientAccess,
)


def policy(**changes):
    record = {"schema": "zarc.engineering-access-policy/1", "client": "eng-client",
              "operations": ["read", "measure", "calibrate"],
              "data_fields": {"gain": {"type": "INT32", "unit": "mV/V",
                                       "minimum": -1000, "maximum": 1000},
                              "enable": {"type": "BOOL", "unit": "boolean",
                                         "minimum": None, "maximum": None}},
              "authority": {"approval_reference": "approval-fixture",
                            "approval_sha256": "a" * 64, "approved": True}}
    return {**record, **changes}


def request(operation="read", field="gain", value=None, client="eng-client"):
    return {"schema": "zarc.engineering-access-request/1", "client": client,
            "operation": operation, "field": field, "value": value}


class EngineeringClientAccessTests(unittest.TestCase):
    def test_scoped_read_and_calibration_admitted(self):
        access = EngineeringClientAccess(policy())
        result = access.authorize(request("read"))
        self.assertEqual(result["decision"], "ADMITTED")
        self.assertEqual(result["authority"], "CALLER_DECLARED_NOT_AUTHENTICATED")
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(access.authorize(request("measure"))["decision"], "ADMITTED")
        self.assertEqual(access.authorize(request("calibrate", "gain", 500))["decision"], "ADMITTED")
        self.assertEqual(access.authorize(request("calibrate", "enable", True))["decision"], "ADMITTED")

    def test_out_of_scope_requests_refused(self):
        access = EngineeringClientAccess(policy(operations=["read"]))
        self.assertEqual(access.authorize(request("calibrate", "gain", 1))["reason"],
                         "OPERATION_NOT_APPROVED")
        self.assertEqual(access.authorize(request("read", "unknown"))["reason"],
                         "FIELD_NOT_APPROVED")
        self.assertEqual(access.authorize(request(client="other"))["reason"],
                         "CLIENT_MISMATCH")

    def test_value_type_and_range_refused(self):
        access = EngineeringClientAccess(policy())
        self.assertEqual(access.authorize(request("calibrate", "gain", 5000))["reason"],
                         "VALUE_RANGE")
        self.assertEqual(access.authorize(request("calibrate", "gain", "500"))["reason"],
                         "VALUE_TYPE")
        self.assertEqual(access.authorize(request("calibrate", "enable", 1))["reason"],
                         "VALUE_TYPE")
        self.assertEqual(access.authorize(request("read", "gain", 5))["reason"],
                         "VALUE_TYPE")

    def test_unapproved_authority_refuses_every_operation(self):
        access = EngineeringClientAccess(policy(authority={"approval_reference": "approval-fixture",
                                                           "approval_sha256": "a" * 64,
                                                           "approved": False}))
        for operation in ("read", "measure", "calibrate"):
            value = 1 if operation == "calibrate" else None
            self.assertEqual(access.authorize(request(operation, "gain", value))["reason"],
                             "AUTHORITY_NOT_APPROVED")

    def test_invalid_policy_and_request_refused(self):
        for bad in ({**policy(), "schema": "zarc.engineering-access-policy/2"},
                    policy(operations=[]), policy(data_fields={}),
                    policy(authority={"approval_reference": "", "approval_sha256": "a" * 64,
                                      "approved": True}),
                    policy(data_fields={"gain": {"type": "INT32", "unit": "mV/V",
                                                 "minimum": 10, "maximum": 1}})):
            with self.subTest(bad=bad), self.assertRaises(AccessError):
                EngineeringClientAccess(bad)
        access = EngineeringClientAccess(policy())
        for bad in ({**request(), "schema": "zarc.engineering-access-request/2"},
                    {**request(), "client": "other"},
                    {"schema": "zarc.engineering-access-request/1"}):
            with self.subTest(bad=bad):
                self.assertEqual(access.authorize(bad)["decision"], "REFUSED")


if __name__ == "__main__":
    unittest.main()
