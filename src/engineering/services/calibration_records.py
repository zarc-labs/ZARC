# SPDX-License-Identifier: Apache-2.0
"""Versioned, typed calibration records over the admitted host storage contract."""
from copy import deepcopy
import json
import re

from engineering.local_exchange.serialization import canonical_bytes, sha256_object
from .persistent_block import PersistentBlock, MAX_PAYLOAD, MAX_GENERATION
from .composition import validate_exact_fields, is_valid_identifier

MAX_FIELDS = 64
MAX_VALUE = (1 << 31) - 1
BOUNDARIES = {"INITIALIZATION", "STOPPED_MAINTENANCE"}
PIN = re.compile(r"[0-9a-f]{64}")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def pin(value):
    return isinstance(value, str) and PIN.fullmatch(value) is not None


def integer(value, minimum, maximum):
    return type(value) is int and minimum <= value <= maximum


class CalibrationRecords:
    """Single serialized owner, immutable logical activation, no device writes.

    A trusted integration supplies lifecycle observations and authorizes the
    operation. A record changes as a complete storage block, never as individual
    live parameters. The expected record hash is retained outside this object.
    """

    def __init__(self, storage, policy, *, expected_policy_sha256):
        require(type(storage) is PersistentBlock, "selected persistent block required")
        validate_exact_fields(policy, ("schema", "identity", "storage_policy_sha256",
                                      "schema_version", "fields", "activation_boundaries"))
        require(policy["schema"] == "zarc.calibration-policy/1"
                and is_valid_identifier(policy["identity"])
                and pin(expected_policy_sha256)
                and sha256_object(policy) == expected_policy_sha256
                and policy["storage_policy_sha256"] == storage.policy_sha256,
                "invalid or unpinned calibration allocation")
        require(isinstance(policy["schema_version"], str)
                and policy["schema_version"] == storage.policy["default_version"],
                "incompatible selected storage schema")
        boundaries = policy["activation_boundaries"]
        require(type(boundaries) is list and 1 <= len(boundaries) <= len(BOUNDARIES)
                and all(isinstance(value, str) and value in BOUNDARIES for value in boundaries)
                and len(set(boundaries)) == len(boundaries), "invalid activation boundaries")
        fields = policy["fields"]
        require(type(fields) is dict and 1 <= len(fields) <= MAX_FIELDS, "invalid field inventory")
        for identity, field in fields.items():
            validate_exact_fields(field, ("type", "unit", "minimum", "maximum"))
            require(is_valid_identifier(identity)
                    and isinstance(field["unit"], str) and 1 <= len(field["unit"]) <= 32
                    and field["unit"].isascii()
                    and all(32 <= ord(ch) < 127 for ch in field["unit"])
                    and field["type"] in ("INT32", "BOOL"), "invalid typed field")
            if field["type"] == "BOOL":
                require(field["minimum"] is None and field["maximum"] is None
                        and field["unit"] == "boolean", "invalid boolean allocation")
            else:
                require(integer(field["minimum"], -MAX_VALUE-1, MAX_VALUE)
                        and integer(field["maximum"], field["minimum"], MAX_VALUE),
                        "invalid integer range")
        self._storage = storage
        self._policy = deepcopy(policy)
        self._digest = expected_policy_sha256

    def _validate(self, record, expected_sha256):
        validate_exact_fields(record, ("schema", "identity", "policy_sha256", "schema_version",
                                        "revision", "provenance_sha256", "values"))
        require(record["schema"] == "zarc.calibration-record/1"
                and record["identity"] == self._policy["identity"]
                and record["policy_sha256"] == self._digest
                and record["schema_version"] == self._policy["schema_version"]
                and integer(record["revision"], 1, MAX_GENERATION)
                and pin(record["provenance_sha256"])
                and pin(expected_sha256) and sha256_object(record) == expected_sha256,
                "record identity, revision or fingerprint mismatch")
        validate_exact_fields(record["values"], self._policy["fields"])
        for identity, value in record["values"].items():
            field = self._policy["fields"][identity]
            require(type(value) is bool if field["type"] == "BOOL"
                    else integer(value, field["minimum"], field["maximum"]),
                    "calibration value outside allocation: " + identity)
        raw = canonical_bytes(record)
        require(len(raw) <= min(MAX_PAYLOAD, self._storage.policy["versions"][record["schema_version"]]),
                "record exceeds storage allocation")
        return raw

    def read(self, *, minimum_revision=0, expected_record_sha256=None):
        require(integer(minimum_revision, 0, MAX_GENERATION), "invalid revision floor")
        require(expected_record_sha256 is None or pin(expected_record_sha256), "invalid record fingerprint")
        state = self._storage.read(minimum_generation=minimum_revision)
        result = {"status": "UNAVAILABLE", "reason": state["reason"], "record": None,
                  "record_sha256": None, "revision": None, "storage_status": state["status"],
                  "policy_sha256": self._digest, "physical_authority": False, "acceptance": "NOT RUN"}
        if state["status"] == "DEFAULT_UNCOMMITTED":
            result["reason"] = "no accepted calibration"
            return result
        if state["status"] not in ("VALID", "RECOVERED_DEGRADED"):
            return result
        try:
            raw = state["payload"]
            require(state["version"] == self._policy["schema_version"], "stored schema mismatch")
            record = json.loads(raw)
            digest = sha256_object(record)
            require(self._validate(record, digest) == raw, "noncanonical stored calibration")
            require(record["revision"] == state["generation"], "record generation mismatch")
            require(expected_record_sha256 is None or digest == expected_record_sha256,
                    "external record fingerprint mismatch")
        except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
            result["reason"] = str(exc)
            return result
        result.update(status="ACTIVE" if state["status"] == "VALID" else "RECOVERED_REVIEW",
                      record=record, record_sha256=digest, revision=record["revision"], reason=None)
        return result

    def activate(self, record, *, expected_record_sha256, expected_revision,
                 lifecycle_boundary, authorized, trusted_boundary):
        require(authorized is True and trusted_boundary is True
                and isinstance(lifecycle_boundary, str)
                and lifecycle_boundary in self._policy["activation_boundaries"],
                "calibration activation not authorized at current boundary")
        require(integer(expected_revision, 0, MAX_GENERATION-1), "invalid expected revision")
        raw = self._validate(record, expected_record_sha256)
        require(record["revision"] == expected_revision + 1, "stale or discontinuous revision")
        current = self.read(minimum_revision=expected_revision)
        require((expected_revision == 0 and current["storage_status"] == "DEFAULT_UNCOMMITTED")
                or (current["status"] == "ACTIVE" and current["revision"] == expected_revision),
                "current calibration unavailable or revision conflict")
        written = self._storage.write(raw, expected_generation=expected_revision, authorized=True)
        if written["status"] == "COMPLETION_UNKNOWN":
            return {"status": "COMPLETION_UNKNOWN", "record": None, "revision": None,
                    "policy_sha256": self._digest, "acceptance": "NOT RUN"}
        result = self.read(minimum_revision=record["revision"], expected_record_sha256=expected_record_sha256)
        if result["status"] != "ACTIVE":
            return {"status": "COMPLETION_UNKNOWN", "record": None, "revision": None,
                    "policy_sha256": self._digest, "acceptance": "NOT RUN"}
        return result
