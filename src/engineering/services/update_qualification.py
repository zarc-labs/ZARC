"""Verify externally collected update qualification records; never activate hardware."""
# SPDX-License-Identifier: Apache-2.0
from engineering.local_exchange.serialization import sha256_bytes, sha256_object
from engineering.platform.oci_layout import json_object
from .composition import validate_exact_fields, is_valid_identifier, is_bounded_integer
from .deployment import valid_digest
from .trust import verify_detached

ROLES = ("custody", "storage", "target", "health", "recovery", "review")
STATES = ("PASS", "FAIL", "UNAVAILABLE")
MAX_TIME = 2**63 - 1
MAX_CAPTURE = 32 * 1024 * 1024


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _identifiers(values):
    return (isinstance(values, list) and 1 <= len(values) <= 128
            and all(is_valid_identifier(v) for v in values)
            and len(set(values)) == len(values))


def _capture(digest, captures):
    _require(valid_digest(digest) and digest in captures, "missing capture")
    raw = captures[digest]
    _require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_CAPTURE
             and sha256_bytes(raw) == digest, "capture identity mismatch")


def verify_update_qualification(policy, records, captures, *,
                                expected_policy_sha256, challenge, now):
    """Check a bounded evidence package against an independently pinned policy.

    Each role supplies (record bytes, signature bytes, public key bytes).
    Captures contain raw externally acquired data keyed by its SHA-256.
    The caller must allocate a fresh challenge and obtain trusted time and
    policy outside this verifier. A successful result is a scoped evidence
    consistency result, not a physical test or an activation authorization.
    """
    validate_exact_fields(policy, ("unit", "hardware", "configuration_sha256",
        "storage", "previous_digest", "candidate_digest", "trust_anchor",
        "signing_authority", "key_custodian", "revocation_path",
        "role_keys", "required_checks", "durable_boundaries", "max_age_seconds"))
    _require(valid_digest(expected_policy_sha256)
             and sha256_object(policy) == expected_policy_sha256
             and valid_digest(challenge) and is_bounded_integer(now, MAX_TIME),
             "invalid external policy, challenge or time")
    _require(all(is_valid_identifier(policy[k]) for k in
                 ("unit", "hardware", "storage", "signing_authority",
                  "key_custodian", "revocation_path"))
             and all(valid_digest(policy[k]) for k in
                     ("configuration_sha256", "previous_digest",
                      "candidate_digest", "trust_anchor"))
             and policy["previous_digest"] != policy["candidate_digest"]
             and _identifiers(policy["required_checks"])
             and isinstance(policy["durable_boundaries"], dict)
             and _identifiers(list(policy["durable_boundaries"]))
             and all(isinstance(v, list) and 1 <= len(v) <= 3
                     and all(isinstance(x, str) and x in ("PREVIOUS", "CANDIDATE", "UNAVAILABLE") for x in v)
                     and len(v) == len(set(v)) for v in policy["durable_boundaries"].values())
             and is_bounded_integer(policy["max_age_seconds"], 86400)
             and policy["max_age_seconds"] > 0, "invalid qualification allocation")
    keys = policy["role_keys"]
    validate_exact_fields(keys, ROLES)
    _require(all(valid_digest(k) for k in keys.values())
             and len(set(keys.values())) == len(ROLES)
             and policy["trust_anchor"] not in keys.values(),
             "distinct evidence and review keys required")
    validate_exact_fields(records, ROLES)
    _require(isinstance(captures, dict) and 1 <= len(captures) <= 300,
             "invalid capture inventory")
    parsed, identities = {}, {}
    common = ("schema", "role", "challenge", "policy_sha256", "unit",
              "hardware", "configuration_sha256", "observed_at", "body")
    for role in ROLES:
        entry = records[role]
        _require(isinstance(entry, tuple) and len(entry) == 3
                 and all(isinstance(v, bytes) for v in entry),
                 "invalid signed evidence input")
        raw, sig, key = entry
        proof = verify_detached(raw, sig, key, keys[role])
        row = json_object(raw)
        validate_exact_fields(row, common)
        _require(row["schema"] == "zarc.update-qualification/1"
                 and row["role"] == role and row["challenge"] == challenge
                 and row["policy_sha256"] == expected_policy_sha256
                 and all(row[k] == policy[k] for k in
                         ("unit", "hardware", "configuration_sha256"))
                 and is_bounded_integer(row["observed_at"], MAX_TIME)
                 and 0 <= now - row["observed_at"] <= policy["max_age_seconds"],
                 "evidence allocation or freshness mismatch")
        parsed[role] = row
        identities[role] = proof["signed_record_sha256"]

    used = set()

    def capture(digest):
        _capture(digest, captures)
        used.add(digest)

    custody = parsed["custody"]["body"]
    validate_exact_fields(custody, ("trust_anchor", "signing_authority",
        "key_custodian", "revocation_path", "custody_capture", "revocation_capture"))
    _require(all(custody[k] == policy[k] for k in
                 ("trust_anchor", "signing_authority", "key_custodian",
                  "revocation_path")), "trust custody allocation mismatch")
    capture(custody["custody_capture"])
    capture(custody["revocation_capture"])

    storage = parsed["storage"]["body"]
    validate_exact_fields(storage, ("storage", "qualification", "capture"))
    _require(storage["storage"] == policy["storage"]
             and storage["qualification"] == "PASS", "storage not qualified")
    capture(storage["capture"])

    target = parsed["target"]["body"]
    validate_exact_fields(target, ("hardware_identity_capture", "flash_capture",
        "boot_capture", "installed_digest"))
    _require(target["installed_digest"] == policy["candidate_digest"],
             "installed identity mismatch")
    for name in ("hardware_identity_capture", "flash_capture", "boot_capture"):
        capture(target[name])

    health = parsed["health"]["body"]
    validate_exact_fields(health, ("installed_digest", "checks", "compatibility",
                                  "compatibility_capture"))
    _require(health["installed_digest"] == target["installed_digest"],
             "health identity mismatch")
    validate_exact_fields(health["checks"], policy["required_checks"])
    outcomes = []
    for row in health["checks"].values():
        validate_exact_fields(row, ("result", "capture"))
        _require(row["result"] in STATES, "invalid health result")
        capture(row["capture"])
        outcomes.append(row["result"])
    _require(health["compatibility"] in STATES, "invalid compatibility result")
    capture(health["compatibility_capture"])
    outcomes.append(health["compatibility"])

    recovery = parsed["recovery"]["body"]
    validate_exact_fields(recovery, ("storage", "interruptions",
        "refused_rollback_capture", "authorized_recovery_capture",
        "authorization_sha256", "recovered_digest"))
    _require(recovery["storage"] == policy["storage"]
             and recovery["recovered_digest"] == policy["previous_digest"],
             "recovery identity mismatch")
    validate_exact_fields(recovery["interruptions"], policy["durable_boundaries"])
    for boundary, row in recovery["interruptions"].items():
        validate_exact_fields(row, ("disposition", "observed_digest", "capture"))
        disposition = row["disposition"]
        expected = {"PREVIOUS": policy["previous_digest"],
                    "CANDIDATE": policy["candidate_digest"], "UNAVAILABLE": None}
        _require(isinstance(disposition, str) and disposition in expected
                 and disposition in policy["durable_boundaries"][boundary]
                 and row["observed_digest"] == expected[disposition],
                 "unallocated interruption outcome")
        capture(row["capture"])
    for name in ("refused_rollback_capture", "authorized_recovery_capture",
                 "authorization_sha256"):
        capture(recovery[name])

    review = parsed["review"]["body"]
    validate_exact_fields(review, ("record_sha256", "decision"))
    _require(review["record_sha256"] == {r: identities[r] for r in ROLES[:-1]}
             and review["decision"] in ("APPROVE", "REJECT")
             and parsed["review"]["observed_at"] >= max(
                 parsed[r]["observed_at"] for r in ROLES[:-1]),
             "independent review does not bind the evidence")
    _require(parsed["health"]["observed_at"] >= parsed["target"]["observed_at"],
             "health predates activation observation")
    _require(set(captures) == used, "unreferenced capture")
    health_state = ("HEALTH_FAILED" if "FAIL" in outcomes else
                    "HEALTH_UNAVAILABLE" if "UNAVAILABLE" in outcomes else
                    "HEALTH_ACCEPTED" if review["decision"] == "APPROVE" else
                    "HEALTH_PENDING")
    return {"schema": "zarc.update-qualification-result/1",
            "policy_sha256": expected_policy_sha256, "challenge": challenge,
            "records": identities, "health_state": health_state,
            "review_decision": review["decision"],
            "physical_activation_authority": False, "acceptance": "NOT RUN"}
