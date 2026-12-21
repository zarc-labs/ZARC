# SPDX-License-Identifier: Apache-2.0
"""ZARC-SVC-014 admission-boundary fixtures for the scoped engineering client.

The ZARC sources that mention XCP carry no XCP protocol code; the surface
ZARC-SVC-014 governs is this admission boundary: operations and fields outside
the approved typed-data inventory are refused, calibration writes are bounded
by each field's declared range and unit, and every admission is gated on the
allocated authority record. Admission results never claim a live measurement,
an authenticated client or executed acceptance. No XCP/A2L transport or wire
protocol is implemented or tested here.
"""
import unittest

from engineering.services import engineering_client_access as module
from engineering.services.engineering_client_access import (
    MAX_FIELDS, MAX_VALUE, OPERATIONS, AccessError, EngineeringClientAccess,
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


def integer_field(minimum, maximum):
    return {"type": "INT32", "unit": "count", "minimum": minimum, "maximum": maximum}


class TypedDataScopeTests(unittest.TestCase):
    """Operations and fields outside the approved typed-data inventory are refused."""

    def test_operation_outside_allocated_scope_is_refused(self):
        access = EngineeringClientAccess(policy(operations=["read", "measure"]))
        self.assertEqual(access.authorize(request("calibrate", "gain", 1))["reason"],
                         "OPERATION_NOT_APPROVED")
        access = EngineeringClientAccess(policy(operations=["calibrate"]))
        self.assertEqual(access.authorize(request("read"))["reason"],
                         "OPERATION_NOT_APPROVED")

    def test_operation_outside_the_vocabulary_is_refused(self):
        access = EngineeringClientAccess(policy())
        for operation in ("flash", "write", "upload", "tunnel"):
            with self.subTest(operation=operation):
                self.assertEqual(
                    access.authorize(request(operation, "gain", 1))["reason"],
                    "OPERATION_NOT_APPROVED")

    def test_field_outside_the_approved_inventory_is_refused(self):
        access = EngineeringClientAccess(policy())
        for field in ("unknown", "gain!", "", "gain gain", "G" * 65):
            with self.subTest(field=field):
                self.assertEqual(access.authorize(request("read", field))["reason"],
                                 "FIELD_NOT_APPROVED")

    def test_read_and_measure_never_carry_a_value(self):
        access = EngineeringClientAccess(policy())
        for operation in ("read", "measure"):
            self.assertEqual(access.authorize(request(operation))["decision"], "ADMITTED")
            self.assertEqual(access.authorize(request(operation, "gain", 5))["reason"],
                             "VALUE_TYPE")

    def test_foreign_client_identity_is_refused_before_scope(self):
        access = EngineeringClientAccess(policy())
        self.assertEqual(access.authorize(request(client="other"))["reason"],
                         "CLIENT_MISMATCH")
        self.assertEqual(
            access.authorize(request("flash", "gain", 1, client="other"))["reason"],
            "CLIENT_MISMATCH")

    def test_request_must_match_the_exact_request_shape(self):
        access = EngineeringClientAccess(policy())
        for bad in (None, [], {**request(), "extra": 1},
                    {key: value for key, value in request().items() if key != "value"},
                    {**request(), "schema": "zarc.engineering-access-request/2"}):
            with self.subTest(bad=bad):
                self.assertEqual(access.authorize(bad)["reason"], "INVALID_REQUEST")


class CalibrationBoundTests(unittest.TestCase):
    """Calibration writes are bounded by each field's declared range and unit."""

    def test_declared_range_bounds_are_inclusive(self):
        access = EngineeringClientAccess(policy())
        for value in (-1000, 0, 1000):
            self.assertEqual(access.authorize(request("calibrate", "gain", value))["decision"],
                             "ADMITTED")
        for value in (-1001, 1001):
            self.assertEqual(access.authorize(request("calibrate", "gain", value))["reason"],
                             "VALUE_RANGE")

    def test_integer_calibrate_value_is_type_enforced(self):
        access = EngineeringClientAccess(policy())
        for value in ("500", 5.5, None, True):
            with self.subTest(value=value):
                self.assertEqual(access.authorize(request("calibrate", "gain", value))["reason"],
                                 "VALUE_TYPE")

    def test_boolean_field_requires_a_boolean_value(self):
        access = EngineeringClientAccess(policy())
        for value in (True, False):
            self.assertEqual(access.authorize(request("calibrate", "enable", value))["decision"],
                             "ADMITTED")
        for value in (1, 0, "true", None):
            with self.subTest(value=value):
                self.assertEqual(
                    access.authorize(request("calibrate", "enable", value))["reason"],
                    "VALUE_TYPE")

    def test_boolean_allocation_must_declare_the_boolean_unit(self):
        for bad in ({"type": "BOOL", "unit": "mV/V", "minimum": None, "maximum": None},
                    {"type": "BOOL", "unit": "boolean", "minimum": 0, "maximum": 1},
                    {"type": "BOOL", "unit": "boolean", "minimum": None, "maximum": 1}):
            with self.subTest(bad=bad):
                with self.assertRaises(AccessError):
                    EngineeringClientAccess(policy(data_fields={"enable": bad}))

    def test_integer_allocation_is_bounded_by_the_declared_word(self):
        for bad in (integer_field(-MAX_VALUE - 2, 0), integer_field(0, MAX_VALUE + 1),
                    integer_field(10, 1), integer_field(0.5, 1), integer_field("0", 1)):
            with self.subTest(bad=bad):
                with self.assertRaises(AccessError):
                    EngineeringClientAccess(policy(data_fields={"gain": bad}))

    def test_full_declared_integer_word_is_admissible(self):
        access = EngineeringClientAccess(
            policy(data_fields={"gain": integer_field(-MAX_VALUE, MAX_VALUE)}))
        self.assertEqual(access.authorize(request("calibrate", "gain", MAX_VALUE))["decision"],
                         "ADMITTED")
        self.assertEqual(access.authorize(request("calibrate", "gain", -MAX_VALUE))["decision"],
                         "ADMITTED")
        self.assertEqual(
            access.authorize(request("calibrate", "gain", MAX_VALUE + 1))["reason"],
            "VALUE_RANGE")
        self.assertEqual(
            access.authorize(request("calibrate", "gain", -MAX_VALUE - 1))["reason"],
            "VALUE_RANGE")

    def test_field_inventory_capacity_is_bounded(self):
        fields = {f"field{i}": integer_field(0, 1) for i in range(MAX_FIELDS)}
        access = EngineeringClientAccess(policy(data_fields=fields))
        self.assertEqual(access.authorize(request("read", "field0"))["decision"], "ADMITTED")
        with self.assertRaises(AccessError):
            EngineeringClientAccess(policy(data_fields={**fields, "field64": integer_field(0, 1)}))
        with self.assertRaises(AccessError):
            EngineeringClientAccess(policy(data_fields={}))


class AuthorityGateTests(unittest.TestCase):
    """Every admission is gated on the allocated authority record."""

    def test_unapproved_authority_refuses_before_value_validation(self):
        access = EngineeringClientAccess(policy(authority={"approval_reference": "approval-fixture",
                                                           "approval_sha256": "a" * 64,
                                                           "approved": False}))
        for operation, value in (("read", None), ("measure", None), ("calibrate", 5000)):
            with self.subTest(operation=operation):
                result = access.authorize(request(operation, "gain", value))
                self.assertEqual(result["decision"], "REFUSED")
                self.assertEqual(result["reason"], "AUTHORITY_NOT_APPROVED")

    def test_authority_record_must_carry_exact_fields_and_types(self):
        for bad in ({"approval_reference": "approval-fixture", "approval_sha256": "a" * 64,
                     "approved": 1},
                    {"approval_reference": "approval-fixture", "approval_sha256": "a" * 63,
                     "approved": True},
                    {"approval_reference": "approval-fixture", "approval_sha256": "A" * 64,
                     "approved": True},
                    {"approval_reference": "", "approval_sha256": "a" * 64, "approved": True},
                    {"approval_reference": "r" * 129, "approval_sha256": "a" * 64, "approved": True},
                    {"approval_reference": "approval-fixture", "approved": True}):
            with self.subTest(bad=bad):
                with self.assertRaises(AccessError):
                    EngineeringClientAccess(policy(authority=bad))

    def test_policy_must_carry_the_exact_allocation_keys(self):
        for bad in ({**policy(), "extra": 1},
                    {key: value for key, value in policy().items() if key != "authority"}):
            with self.subTest(bad=bad):
                with self.assertRaises(AccessError):
                    EngineeringClientAccess(bad)

    def test_operation_allocation_must_be_a_unique_known_subset(self):
        for bad in ([], ["read", "read"], ["read", "flash"], list(OPERATIONS) + ["read"],
                    "read", {"read"}):
            with self.subTest(bad=bad):
                with self.assertRaises(AccessError):
                    EngineeringClientAccess(policy(operations=bad))


class DisclaimerBoundaryTests(unittest.TestCase):
    """Admission never claims a live measurement, transport or executed acceptance."""

    def test_every_outcome_carries_the_no_claim_tokens(self):
        access = EngineeringClientAccess(policy())
        outcomes = [access.authorize(request("read")),
                    access.authorize(request("calibrate", "gain", 500)),
                    access.authorize(request("calibrate", "gain", 5000)),
                    access.authorize(request("read", "unknown")),
                    access.authorize(request("read", "gain", 5)),
                    access.authorize(request(client="other"))]
        for result in outcomes:
            self.assertEqual(set(result), {"decision", "reason", "authority", "acceptance"})
            self.assertEqual(result["authority"], "CALLER_DECLARED_NOT_AUTHENTICATED")
            self.assertEqual(result["acceptance"], "NOT RUN")

    def test_module_disclaims_transport_and_live_measurement(self):
        self.assertIn("not an XCP/A2L transport", module.__doc__)
        self.assertIn("live measurement", module.__doc__)
        self.assertIn("authenticated client", module.__doc__)

    def test_public_surface_exposes_admission_only(self):
        public = [name for name in vars(EngineeringClientAccess) if not name.startswith("_")]
        self.assertEqual(public, ["authorize"])


if __name__ == "__main__":
    unittest.main()
