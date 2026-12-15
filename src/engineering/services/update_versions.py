"""Offline version-policy decisions for selected update artifacts."""
# SPDX-License-Identifier: Apache-2.0
from engineering.local_exchange.serialization import sha256_object
from engineering.platform.oci_layout import json_object
from .composition import validate_exact_fields, is_valid_identifier, is_bounded_integer
from .deployment import valid_digest
from .trust import verify_detached


def _artifact(row):
    validate_exact_fields(row, ("class", "target", "digest", "release", "interface", "state", "security_epoch"))
    if (not all(is_valid_identifier(row[k]) for k in ("class", "target", "interface", "state"))
            or not valid_digest(row["digest"]) or not is_bounded_integer(row["release"])
            or (row["security_epoch"] is not None and not is_bounded_integer(row["security_epoch"]))):
        raise ValueError("invalid artifact version identity")


def version_decision(current, candidate, policy, *, expected_policy_sha256, now,
                     recovery=None):
    _artifact(current)
    _artifact(candidate)
    validate_exact_fields(policy, ("class", "target", "compatibility", "security_floor",
                                  "epoch_not_applicable_rationale", "recovery_key_sha256"))
    if (not valid_digest(expected_policy_sha256) or sha256_object(policy) != expected_policy_sha256
            or not valid_digest(policy["recovery_key_sha256"])
            or not is_bounded_integer(now, 2**63-1)
            or any(current[k] != candidate[k] or current[k] != policy[k] for k in ("class", "target"))):
        raise ValueError("version policy identity mismatch")
    pairs = policy["compatibility"]
    if (not isinstance(pairs, list) or not 1 <= len(pairs) <= 128
            or any(not isinstance(p, list) or len(p) != 4 or
                   not all(is_valid_identifier(v) for v in p) for p in pairs)):
        raise ValueError("invalid compatibility rules")
    if [current["interface"], current["state"], candidate["interface"], candidate["state"]] not in pairs:
        raise ValueError("incompatible interface or state schema")
    floor = policy["security_floor"]
    rationale = policy["epoch_not_applicable_rationale"]
    if floor is None:
        if (not isinstance(rationale, str) or not rationale.strip()
                or current["security_epoch"] is not None or candidate["security_epoch"] is not None):
            raise ValueError("security epoch applicability unresolved")
    elif (not is_bounded_integer(floor) or rationale is not None
          or current["security_epoch"] is None or candidate["security_epoch"] is None
          or candidate["security_epoch"] < max(floor, current["security_epoch"])):
        raise ValueError("security epoch rollback refused")
    if current["digest"] == candidate["digest"] or candidate["release"] == current["release"]:
        raise ValueError("ambiguous or unchanged release identity")
    decision = "UPGRADE"
    recovery_digest = None
    if candidate["release"] < current["release"]:
        if not isinstance(recovery, tuple) or len(recovery) != 3:
            raise ValueError("separate recovery authorization required")
        data, signature, key = recovery
        proof = verify_detached(data, signature, key, policy["recovery_key_sha256"])
        auth = json_object(data)
        validate_exact_fields(auth, ("schema", "current_digest", "candidate_digest", "policy_sha256",
                                     "target", "class", "not_before", "expires", "decision"))
        if (auth["schema"] != "zarc.recovery-authorization/1" or auth["decision"] != "ALLOW_RECOVERY"
                or auth["current_digest"] != current["digest"] or auth["candidate_digest"] != candidate["digest"]
                or auth["policy_sha256"] != expected_policy_sha256
                or auth["target"] != policy["target"] or auth["class"] != policy["class"]
                or not all(is_bounded_integer(auth[k], 2**63-1) for k in ("not_before", "expires"))
                or not auth["not_before"] <= now < auth["expires"]):
            raise ValueError("recovery authorization scope or time refused")
        decision = "AUTHORIZED_RECOVERY_CANDIDATE"
        recovery_digest = proof["signed_record_sha256"]
    elif recovery is not None:
        raise ValueError("unexpected recovery authorization for upgrade")
    return {"decision": decision, "current": dict(current), "candidate": dict(candidate),
            "policy_sha256": expected_policy_sha256, "recovery_sha256": recovery_digest,
            "physical_activation_authority": False, "acceptance": "NOT RUN"}
