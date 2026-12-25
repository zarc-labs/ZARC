# SPDX-License-Identifier: Apache-2.0
"""Verify mutually signed supplier contract and customer build acceptance records.

The caller supplies externally trusted identities and actual artifact bytes.
A signature demonstrates agreement to the bound record, not legal enforceability
or qualification of the underlying production build.
"""
from engineering.local_exchange.serialization import (sha256_bytes, sha256_object,
                                                     strict_json_object)
from engineering.services.composition import validate_exact_fields, is_valid_identifier
from engineering.services.deployment import valid_digest
from engineering.services.trust import verify_detached


def verify_contract(contract, supplier_signature, supplier_key, customer_signature,
                    customer_key, policy, artifacts, *, expected_policy_sha256):
    validate_exact_fields(policy, ("supplier", "customer", "scope",
                                  "supplier_key_sha256", "customer_key_sha256",
                                  "contract_sha256", "ip_schedule_sha256",
                                  "build_policy_sha256"))
    if (sha256_object(policy) != expected_policy_sha256
            or not all(is_valid_identifier(policy[k]) for k in ("supplier", "customer", "scope"))
            or policy["supplier"] == policy["customer"]
            or not all(valid_digest(policy[k]) for k in (
                "supplier_key_sha256", "customer_key_sha256", "contract_sha256",
                "ip_schedule_sha256", "build_policy_sha256"))
            or policy["supplier_key_sha256"] == policy["customer_key_sha256"]):
        raise ValueError("invalid or unpinned contract trust allocation")
    verify_detached(contract, supplier_signature, supplier_key, policy["supplier_key_sha256"])
    proof = verify_detached(contract, customer_signature, customer_key, policy["customer_key_sha256"])
    record = strict_json_object(contract)
    fields = ("supplier", "customer", "scope", "contract_sha256",
              "ip_schedule_sha256", "build_policy_sha256")
    validate_exact_fields(record, ("schema", "contract_id", *fields))
    if (record["schema"] != "zarc.supplier-contract/1"
            or not is_valid_identifier(record["contract_id"])
            or any(record[k] != policy[k] for k in fields)):
        raise ValueError("contract identity or scope mismatch")
    _check_artifacts(artifacts, {k: record[k] for k in fields[3:]})
    return {"contract_id": record["contract_id"], "contract_record_sha256": proof["signed_record_sha256"],
            "policy_sha256": expected_policy_sha256, "supplier": record["supplier"],
            "customer": record["customer"], "scope": record["scope"],
            "build_policy_sha256": record["build_policy_sha256"],
            "mutual_signature_verification": "PASS", "legal_review": "NOT RUN"}


def _check_artifacts(artifacts, pins):
    if not isinstance(artifacts, dict) or set(artifacts) != set(pins):
        raise ValueError("artifact inventory mismatch")
    for identity, expected in pins.items():
        data = artifacts[identity]
        if (not valid_digest(expected) or not isinstance(data, bytes)
                or not 1 <= len(data) <= 64*1024*1024
                or sha256_bytes(data) != expected):
            raise ValueError("artifact fingerprint mismatch")


def verify_build_acceptance(contract, supplier_signature, supplier_key, customer_signature,
                            customer_key, policy, contract_artifacts, decision,
                            decision_signature, build_artifacts, *, expected_policy_sha256):
    verified = verify_contract(contract, supplier_signature, supplier_key, customer_signature,
                               customer_key, policy, contract_artifacts,
                               expected_policy_sha256=expected_policy_sha256)
    proof = verify_detached(decision, decision_signature, customer_key, policy["customer_key_sha256"])
    record = strict_json_object(decision)
    bound = ("contract_id", "contract_record_sha256", "policy_sha256",
             "customer", "scope", "build_policy_sha256")
    evidence = ("binary_sha256", "build_log_sha256", "ip_review_sha256", "test_report_sha256")
    validate_exact_fields(record, ("schema", *bound, *evidence, "decision"))
    if (record["schema"] != "zarc.customer-build-decision/1"
            or any(record[k] != verified[k] for k in bound)
            or record["decision"] not in ("ACCEPT_SCOPE", "HOLD", "REJECT")):
        raise ValueError("customer decision is not bound to admitted contract")
    _check_artifacts(build_artifacts, {k: record[k] for k in evidence})
    return {**verified, "customer_decision": record["decision"],
            "decision_sha256": proof["signed_record_sha256"],
            "build_artifacts_sha256": {k: record[k] for k in evidence},
            "native_build_verification": "NOT RUN", "product_acceptance": "NOT RUN"}
