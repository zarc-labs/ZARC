"""Policy-bound admission of selected non-executing update artifacts."""
# SPDX-License-Identifier: Apache-2.0
from engineering.local_exchange.serialization import sha256_bytes, sha256_object
from engineering.platform.oci_layout import json_object
from .composition import validate_exact_fields, is_valid_identifier, is_bounded_integer
from .deployment import stage, valid_digest
from .trust import verify_detached


def admit_update(state, metadata, signature, public_key, artifact, policy, *,
                 expected_policy_sha256, observed_units, observed_hardware, configuration):
    if (not valid_digest(expected_policy_sha256)
            or sha256_object(policy) != expected_policy_sha256):
        raise ValueError("update policy identity mismatch")
    validate_exact_fields(policy, ("schema", "target", "hardware", "configuration_sha256",
                                  "trust_anchor", "signing_authority", "key_custodian",
                                  "revocation_path", "revoked_keys", "maintenance_authority",
                                  "dependencies", "dependents"))
    if (policy["schema"] != "zarc.update-admission-policy/1"
            or not all(is_valid_identifier(policy[k]) for k in
                       ("target", "hardware", "signing_authority", "key_custodian",
                        "revocation_path", "maintenance_authority"))
            or not valid_digest(policy["trust_anchor"])
            or not valid_digest(configuration)
            or configuration != policy["configuration_sha256"]
            or observed_hardware != policy["hardware"]):
        raise ValueError("unapproved hardware, configuration or trust allocation")
    revoked = policy["revoked_keys"]
    if (not isinstance(revoked, list) or not all(valid_digest(x) for x in revoked)
            or len(set(revoked)) != len(revoked) or policy["trust_anchor"] in revoked):
        raise ValueError("invalid or revoked trust anchor")
    if not isinstance(artifact, bytes) or not 1 <= len(artifact) <= 32*1024*1024:
        raise ValueError("invalid update artifact")
    proof = verify_detached(metadata, signature, public_key, policy["trust_anchor"])
    m = json_object(metadata)
    validate_exact_fields(m, ("schema", "target", "hardware", "configuration_sha256",
                             "artifact_sha256", "counter", "signing_authority", "maintenance_authority"))
    if (m["schema"] != "zarc.signed-update/2"
            or any(m[k] != policy[k] for k in ("target", "hardware", "configuration_sha256",
                                               "signing_authority", "maintenance_authority"))
            or m["artifact_sha256"] != sha256_bytes(artifact)
            or not is_bounded_integer(m["counter"])):
        raise ValueError("artifact identity or eligibility refused")
    if not isinstance(observed_units, dict) or any(
            not is_valid_identifier(k) or not is_bounded_integer(v)
            for k, v in observed_units.items()):
        raise ValueError("invalid dependent-unit inventory")
    allocated = set()
    for direction in ("dependencies", "dependents"):
        rules = policy[direction]
        if not isinstance(rules, dict) or len(rules) > 64:
            raise ValueError("invalid compatibility inventory")
        for unit, pairs in rules.items():
            if (not is_valid_identifier(unit) or unit == policy["target"]
                    or not isinstance(pairs, list) or not 1 <= len(pairs) <= 64
                    or any(not isinstance(p, list) or len(p) != 2 or
                           not all(is_bounded_integer(v) for v in p) for p in pairs)):
                raise ValueError("invalid compatibility rule")
            allocated.add(unit)
            if unit not in observed_units:
                raise ValueError("dependent unit unavailable")
            # Pairs always encode [updated target counter, observed peer counter].
            if ([state.active_counter, observed_units[unit]] not in pairs
                    or [m["counter"], observed_units[unit]] not in pairs):
                raise ValueError("incompatible dependency window")
    if set(observed_units) != allocated:
        raise ValueError("unallocated dependent-unit identity")
    next_state = stage(state, m["artifact_sha256"], m["counter"], signature_verified=True,
                       compatible=True, maintenance_authorized=True)
    return next_state, {**proof, "policy_sha256": expected_policy_sha256,
                        "target": m["target"], "hardware": observed_hardware,
                        "configuration_sha256": configuration, "artifact_sha256": m["artifact_sha256"],
                        "signing_authority": policy["signing_authority"],
                        "key_custodian": policy["key_custodian"], "revocation_path": policy["revocation_path"],
                        "observed_units": dict(observed_units), "physical_activation_authority": False}
