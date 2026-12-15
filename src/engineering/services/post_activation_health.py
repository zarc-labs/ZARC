"""Durable scoped health decisions for a selected host deployment fixture."""
# SPDX-License-Identifier: Apache-2.0
import sqlite3
from pathlib import Path
from engineering.local_exchange.serialization import canonical_bytes, sha256_bytes, sha256_object
from engineering.platform.oci_layout import json_object
from .composition import validate_exact_fields, is_valid_identifier
from .deployment import valid_digest
from .trust import verify_detached


class HealthDecisionStore:
    """Trusted local SQLite directory; records decisions, never activates artifacts."""
    def __init__(self, path, policy, *, expected_policy_sha256):
        validate_exact_fields(policy, ("unit", "configuration_sha256", "health_key_sha256",
                                      "recovery_key_sha256", "required_checks"))
        checks = policy["required_checks"]
        if (not valid_digest(expected_policy_sha256) or sha256_object(policy) != expected_policy_sha256
                or not is_valid_identifier(policy["unit"])
                or not all(valid_digest(policy[k]) for k in ("configuration_sha256", "health_key_sha256",
                                                             "recovery_key_sha256"))
                or policy["health_key_sha256"] == policy["recovery_key_sha256"]
                or not isinstance(checks, list) or not 1 <= len(checks) <= 128
                or not all(is_valid_identifier(x) for x in checks) or len(checks) != len(set(checks))):
            raise ValueError("invalid health/recovery policy")
        self.path = Path(path)
        if self.path.is_symlink() or not self.path.parent.is_dir():
            raise ValueError("invalid decision-store path")
        self.policy = json_object(canonical_bytes(policy))
        self.pin = expected_policy_sha256

    def _connect(self):
        db = sqlite3.connect(self.path, isolation_level=None, timeout=5)
        db.execute("PRAGMA journal_mode=DELETE")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("CREATE TABLE IF NOT EXISTS decisions (activation TEXT PRIMARY KEY, policy TEXT NOT NULL, "
                   "record BLOB NOT NULL, digest TEXT NOT NULL)")
        return db

    def _read(self, db, activation):
        row = db.execute("SELECT policy,record,digest FROM decisions WHERE activation=?", (activation,)).fetchone()
        if row is None:
            raise ValueError("unknown activation")
        pin, raw, digest = row
        if pin != self.pin or sha256_bytes(raw) != digest:
            raise ValueError("decision identity mismatch")
        result = json_object(raw)
        if result.get("activation") != activation or result.get("unit") != self.policy["unit"]:
            raise ValueError("decision allocation mismatch")
        return result

    def _write(self, db, activation, result, *, insert=False):
        raw = canonical_bytes(result)
        if insert:
            db.execute("INSERT INTO decisions VALUES (?,?,?,?)", (activation, self.pin, raw, sha256_bytes(raw)))
        else:
            db.execute("UPDATE decisions SET record=?,digest=? WHERE activation=?",
                       (raw, sha256_bytes(raw), activation))

    def installed(self, activation, installed_digest, previous_digest):
        if (not is_valid_identifier(activation) or not valid_digest(installed_digest)
                or not valid_digest(previous_digest) or installed_digest == previous_digest):
            raise ValueError("invalid installed identity")
        result = {"activation": activation, "unit": self.policy["unit"],
                  "configuration_sha256": self.policy["configuration_sha256"],
                  "installed_digest": installed_digest, "previous_digest": previous_digest,
                  "observed_digest": installed_digest, "state": "HEALTH_PENDING",
                  "health_record_sha256": None, "recovery_record_sha256": None,
                  "acceptance": "NOT RUN"}
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM decisions WHERE activation=?", (activation,)).fetchone():
                raise ValueError("activation already recorded")
            self._write(db, activation, result, insert=True)
            db.commit()
            return result
        finally:
            db.close()

    def read(self, activation):
        db = self._connect()
        try:
            return self._read(db, activation)
        finally:
            db.close()

    def decide(self, activation, data, signature, key):
        proof = verify_detached(data, signature, key, self.policy["health_key_sha256"])
        health = json_object(data)
        validate_exact_fields(health, ("schema", "activation", "unit", "configuration_sha256",
                                       "installed_digest", "policy_sha256", "checks", "compatibility"))
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            result = self._read(db, activation)
            if (result["state"] != "HEALTH_PENDING" or health["schema"] != "zarc.post-activation-health/1"
                    or health["policy_sha256"] != self.pin or any(health[k] != result[k] for k in
                        ("activation", "unit", "configuration_sha256", "installed_digest"))):
                raise ValueError("health decision is not applicable")
            checks = health["checks"]
            if (not isinstance(checks, dict) or set(checks) != set(self.policy["required_checks"])
                    or any(v not in ("PASS", "FAIL", "UNAVAILABLE") for v in checks.values())
                    or health["compatibility"] not in ("PASS", "FAIL", "UNAVAILABLE")):
                raise ValueError("incomplete or invalid health evidence")
            values = [*checks.values(), health["compatibility"]]
            result["state"] = ("HEALTH_ACCEPTED" if all(v == "PASS" for v in values) else
                               "HEALTH_FAILED" if "FAIL" in values else "HEALTH_UNAVAILABLE")
            result["health_record_sha256"] = proof["signed_record_sha256"]
            result["checks"] = checks
            result["compatibility"] = health["compatibility"]
            self._write(db, activation, result)
            db.commit()
            return result
        finally:
            db.close()

    def recover(self, activation, data, signature, key, *, observed_digest):
        proof = verify_detached(data, signature, key, self.policy["recovery_key_sha256"])
        authorization = json_object(data)
        validate_exact_fields(authorization, ("schema", "activation", "unit", "configuration_sha256",
                                              "installed_digest", "previous_digest", "health_record_sha256",
                                              "policy_sha256", "decision"))
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            result = self._read(db, activation)
            if (result["state"] not in ("HEALTH_FAILED", "HEALTH_UNAVAILABLE", "RECOVERY_BLOCKED")
                    or authorization["schema"] != "zarc.health-recovery/1"
                    or authorization["decision"] != "ALLOW_PREVIOUS_IDENTITY"
                    or authorization["policy_sha256"] != self.pin
                    or any(authorization[k] != result[k] for k in
                           ("activation", "unit", "configuration_sha256", "installed_digest",
                            "previous_digest", "health_record_sha256"))):
                raise ValueError("recovery authorization mismatch")
            result["observed_digest"] = observed_digest if valid_digest(observed_digest) else None
            result["state"] = ("RECOVERY_IDENTITY_OBSERVED" if observed_digest == result["previous_digest"]
                               else "RECOVERY_BLOCKED")
            result["recovery_record_sha256"] = proof["signed_record_sha256"]
            self._write(db, activation, result)
            db.commit()
            return result
        finally:
            db.close()
