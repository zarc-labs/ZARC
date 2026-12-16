# SPDX-License-Identifier: Apache-2.0
import copy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from engineering.local_exchange.serialization import canonical_bytes, sha256_bytes, sha256_object
from engineering.services.trust import openssl, sign_development
from engineering.services.update_qualification import ROLES, verify_update_qualification


class UpdateQualificationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.keys = {}
        self.public = {}
        for role in ROLES:
            key = Path(tmp.name) / (role + ".pem")
            openssl("genpkey", "-algorithm", "ED25519", "-out", key)
            self.keys[role] = key
            self.public[role] = openssl("pkey", "-in", key, "-pubout")
        self.policy = {
            "unit": "bench", "hardware": "fixture", "configuration_sha256": "c"*64,
            "storage": "fixture-storage", "previous_digest": "a"*64,
            "candidate_digest": "b"*64, "trust_anchor": "d"*64,
            "signing_authority": "release", "key_custodian": "custodian",
            "revocation_path": "revocation-register",
            "role_keys": {r: sha256_bytes(self.public[r]) for r in ROLES},
            "required_checks": ["startup", "interface"],
            "durable_boundaries": {"staged": ["PREVIOUS"], "boot-pending": ["CANDIDATE"]},
            "max_age_seconds": 60,
        }
        self.pin = sha256_object(self.policy)
        self.challenge = "e"*64
        self.captures = {}
        def cap(name):
            raw = ("synthetic test capture " + name).encode()
            digest = sha256_bytes(raw)
            self.captures[digest] = raw
            return digest
        bodies = {
            "custody": {k: self.policy[k] for k in ("trust_anchor", "signing_authority",
                                                    "key_custodian", "revocation_path")},
            "storage": {"storage": "fixture-storage", "qualification": "PASS",
                        "capture": cap("storage")},
            "target": {"hardware_identity_capture": cap("hardware"),
                       "flash_capture": cap("flash"), "boot_capture": cap("boot"),
                       "installed_digest": "b"*64},
            "health": {"installed_digest": "b"*64,
                       "checks": {k: {"result": "PASS", "capture": cap(k)}
                                  for k in self.policy["required_checks"]},
                       "compatibility": "PASS", "compatibility_capture": cap("compatibility")},
            "recovery": {"storage": "fixture-storage", "recovered_digest": "a"*64,
                         "interruptions": {
                             "staged": {"disposition": "PREVIOUS", "observed_digest": "a"*64,
                                        "capture": cap("stage")},
                             "boot-pending": {"disposition": "CANDIDATE", "observed_digest": "b"*64,
                                              "capture": cap("boot pending")}},
                         "refused_rollback_capture": cap("refused"),
                         "authorized_recovery_capture": cap("recovery"),
                         "authorization_sha256": cap("authorization")},
            "review": {"decision": "APPROVE", "record_sha256": {}},
        }
        bodies["custody"].update(custody_capture=cap("custody"), revocation_capture=cap("revocation"))
        self.rows = {r: {"schema": "zarc.update-qualification/1", "role": r,
                         "challenge": self.challenge, "policy_sha256": self.pin,
                         "unit": "bench", "hardware": "fixture",
                         "configuration_sha256": "c"*64,
                         "observed_at": 101 if r == "review" else 100,
                         "body": bodies[r]} for r in ROLES}

    def signed(self, rows, *, bind_review=True):
        rows = copy.deepcopy(rows)
        if bind_review:
            rows["review"]["body"]["record_sha256"] = {
                r: sha256_bytes(canonical_bytes(rows[r])) for r in ROLES[:-1]}
        result = {}
        for role in ROLES:
            raw = canonical_bytes(rows[role])
            result[role] = (raw, sign_development(raw, self.keys[role]), self.public[role])
        return result

    def verify(self, records=None, captures=None, **options):
        args = {"expected_policy_sha256": self.pin, "challenge": self.challenge, "now": 105}
        args.update(options)
        return verify_update_qualification(self.policy,
            self.signed(self.rows) if records is None else records,
            self.captures if captures is None else captures, **args)

    def test_scoped_signed_bundle_is_not_activation_authority(self):
        result = self.verify()
        self.assertEqual(result["health_state"], "HEALTH_ACCEPTED")
        self.assertFalse(result["physical_activation_authority"])
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_failed_or_unavailable_health_is_not_accepted(self):
        for state, expected in (("FAIL", "HEALTH_FAILED"), ("UNAVAILABLE", "HEALTH_UNAVAILABLE")):
            with self.subTest(state=state):
                self.rows["health"]["body"]["checks"]["startup"]["result"] = state
                self.assertEqual(self.verify()["health_state"], expected)
        self.rows["health"]["body"]["checks"]["startup"]["result"] = "PASS"
        self.rows["review"]["body"]["decision"] = "REJECT"
        self.assertEqual(self.verify()["health_state"], "HEALTH_PENDING")

    def test_refuses_stale_replayed_or_wrong_scope(self):
        with self.assertRaises(ValueError):
            self.verify(now=200)
        with self.assertRaises(ValueError):
            self.verify(challenge="f"*64)
        self.rows["target"]["hardware"] = "other"
        with self.assertRaises(ValueError):
            self.verify()

    def test_refuses_missing_boundary_wrong_identity_and_storage(self):
        for role, field, value in (
                ("recovery", "interruptions", {}),
                ("recovery", "recovered_digest", "f"*64),
                ("target", "installed_digest", "a"*64),
                ("storage", "qualification", "FAIL")):
            with self.subTest(role=role, field=field):
                rows = copy.deepcopy(self.rows)
                rows[role]["body"][field] = value
                with self.assertRaises(ValueError):
                    self.verify(self.signed(rows))

    def test_refuses_unallocated_unavailable_outcome(self):
        self.rows["recovery"]["body"]["interruptions"]["staged"].update(
            disposition="UNAVAILABLE", observed_digest=None)
        with self.assertRaises(ValueError):
            self.verify()

    def test_refuses_capture_tampering_and_unbound_review(self):
        captures = dict(self.captures)
        captures[next(iter(captures))] = b"changed"
        with self.assertRaises(ValueError):
            self.verify(captures=captures)
        with self.assertRaises(ValueError):
            self.verify(self.signed(self.rows, bind_review=False))
        records = self.signed(self.rows)
        records["review"] = records["health"]
        with self.assertRaises(ValueError):
            self.verify(records)

if __name__ == "__main__":
    unittest.main()
