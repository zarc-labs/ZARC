"""Offline scoped supplier evidence and separately signed recipient decisions."""
# SPDX-License-Identifier: Apache-2.0
from .serialization import sha256_bytes, sha256_object
from engineering.platform.oci_layout import json_object
from engineering.services.composition import validate_exact_fields, is_valid_identifier
from engineering.services.deployment import valid_digest
from engineering.services.trust import verify_detached


def verify_supplier(data, signature, key, artifacts, policy, *, expected_policy_sha256):
    validate_exact_fields(policy, ("supplier", "recipient", "supplier_key_sha256",
                                  "recipient_key_sha256", "scope", "allowed_items",
                                  "competence_sha256", "independence_sha256"))
    if (not valid_digest(expected_policy_sha256) or sha256_object(policy) != expected_policy_sha256
            or not all(is_valid_identifier(policy[k]) for k in ("supplier", "recipient", "scope"))
            or policy["supplier"] == policy["recipient"]
            or not all(valid_digest(policy[k]) for k in ("supplier_key_sha256", "recipient_key_sha256",
                                                         "competence_sha256", "independence_sha256"))
            or policy["supplier_key_sha256"] == policy["recipient_key_sha256"]):
        raise ValueError("invalid or non-independent trust allocation")
    permitted = policy["allowed_items"]
    if (not isinstance(permitted, list) or not 1 <= len(permitted) <= 128
            or not all(is_valid_identifier(x) for x in permitted) or len(set(permitted)) != len(permitted)):
        raise ValueError("invalid permitted item inventory")
    proof = verify_detached(data, signature, key, policy["supplier_key_sha256"])
    package = json_object(data)
    validate_exact_fields(package, ("schema", "evidence_id", "supplier", "recipient", "scope",
                                    "source_decision", "competence_sha256", "independence_sha256", "items"))
    if (package["schema"] != "zarc.supplier-evidence/1"
            or not is_valid_identifier(package["evidence_id"])
            or any(package[k] != policy[k] for k in ("supplier", "recipient", "scope",
                                                     "competence_sha256", "independence_sha256"))
            or package["source_decision"] not in ("SUBMITTED", "WITHHELD")):
        raise ValueError("supplier origin or scope mismatch")
    if not isinstance(artifacts, dict) or not isinstance(package["items"], list) or len(package["items"]) > 128:
        raise ValueError("invalid evidence inventory")
    seen, present, gaps = set(), set(), []
    for item in package["items"]:
        validate_exact_fields(item, ("id", "status", "sha256"))
        identity = item["id"]
        if not is_valid_identifier(identity) or identity not in permitted or identity in seen:
            raise ValueError("unapproved or duplicate evidence item")
        seen.add(identity)
        if item["status"] == "AVAILABLE":
            blob = artifacts.get(identity)
            if (not isinstance(blob, bytes) or not 1 <= len(blob) <= 16*1024*1024
                    or not valid_digest(item["sha256"]) or sha256_bytes(blob) != item["sha256"]):
                raise ValueError("evidence content mismatch")
            present.add(identity)
        elif item["status"] == "PROPRIETARY_UNAVAILABLE" and item["sha256"] is None:
            gaps.append(identity)
        else:
            raise ValueError("unsupported evidence status")
    if seen != set(permitted) or set(artifacts) != present:
        raise ValueError("evidence inventory does not reconcile")
    return {"evidence_id": package["evidence_id"], "scope": package["scope"],
            "supplier": package["supplier"], "recipient": package["recipient"],
            "source_decision": package["source_decision"], "package_sha256": proof["signed_record_sha256"],
            "policy_sha256": expected_policy_sha256, "unresolved_gaps": sorted(gaps),
            "claim_references": "MATCHED_PINNED_DECLARATIONS", "recipient_decision": "NOT_RECORDED",
            "acceptance": "NOT RUN"}


def review_recipient(supplier_data, supplier_signature, supplier_key, artifacts, policy,
                     decision_data, decision_signature, recipient_key, *, expected_policy_sha256):
    verified = verify_supplier(supplier_data, supplier_signature, supplier_key, artifacts, policy,
                               expected_policy_sha256=expected_policy_sha256)
    proof = verify_detached(decision_data, decision_signature, recipient_key, policy["recipient_key_sha256"])
    decision = json_object(decision_data)
    validate_exact_fields(decision, ("schema", "evidence_id", "scope", "recipient",
                                     "package_sha256", "policy_sha256", "decision", "unresolved_gaps"))
    if (decision["schema"] != "zarc.recipient-evidence-decision/1"
            or any(decision[k] != verified[k] for k in ("evidence_id", "scope", "recipient",
                                                       "package_sha256", "policy_sha256", "unresolved_gaps"))
            or decision["decision"] not in ("ACCEPT_SCOPE", "HOLD", "REJECT")
            or (decision["decision"] == "ACCEPT_SCOPE" and
                (verified["unresolved_gaps"] or verified["source_decision"] != "SUBMITTED"))):
        raise ValueError("recipient decision scope or unresolved gap mismatch")
    return {**verified, "recipient_decision": decision["decision"],
            "recipient_decision_sha256": proof["signed_record_sha256"], "acceptance": "NOT RUN"}
