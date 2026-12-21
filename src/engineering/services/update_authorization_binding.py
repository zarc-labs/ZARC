"""Bind a declared update authorization to a scoped qualification result."""
# SPDX-License-Identifier: Apache-2.0
from .composition import is_valid_identifier

SCHEMA = "zarc.update-authorization-binding/1"
BINDING_FIELDS = ("schema", "authorization_ref", "authorization_sha256", "release_record_sha256",
                  "campaign_classification", "unit", "hardware", "configuration_sha256",
                  "authorized_at", "expires_at", "recovery_disposition", "accountable_role")
QUALIFICATION_FIELDS = ("schema", "policy_sha256", "challenge", "records", "health_state",
                        "review_decision", "physical_activation_authority", "acceptance")
RECOVERY_DISPOSITIONS = ("CONTROLLED", "REFUSED", "UNAVAILABLE")
MAX_TIME = 2**63 - 1


def _digest(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _time(value):
    return type(value) is int and 0 <= value <= MAX_TIME


def bind_update_authorization(binding, qualification, *, policy, now_ms):
    """Distinguish missing authorization, installed-unaccepted, accepted and recovery.

    The authorization, release record, campaign classification and recovery
    disposition are declared by the caller and bound to the exact scoped
    qualification result; no human approver is recorded here and the accountable
    role stays a declared reference. Nothing in this module activates hardware,
    grants platform type approval or decides regulatory applicability, which stays
    with ZARC-ADOPT-027.
    """
    if not isinstance(policy, dict) or set(policy) != {
            "schema", "policy_ref", "qualification_policy_sha256", "unit", "hardware",
            "configuration_sha256", "campaign_classifications", "max_age_seconds"}:
        raise ValueError("invalid update authorization policy fields")
    if (policy["schema"] != "zarc.update-authorization-policy/1"
            or not is_valid_identifier(policy["policy_ref"])
            or not _digest(policy["qualification_policy_sha256"])
            or not all(is_valid_identifier(policy[k]) for k in ("unit", "hardware"))
            or not _digest(policy["configuration_sha256"])
            or not isinstance(policy["campaign_classifications"], list)
            or not policy["campaign_classifications"]
            or not all(is_valid_identifier(v) for v in policy["campaign_classifications"])
            or not _time(policy["max_age_seconds"]) or policy["max_age_seconds"] <= 0
            or not _time(now_ms)):
        raise ValueError("invalid update authorization policy")
    if not isinstance(qualification, dict) or set(qualification) != set(QUALIFICATION_FIELDS):
        raise ValueError("invalid scoped qualification result fields")
    if (qualification["schema"] != "zarc.update-qualification-result/1"
            or qualification["policy_sha256"] != policy["qualification_policy_sha256"]
            or not _digest(qualification["challenge"])
            or not isinstance(qualification["records"], dict)
            or qualification["health_state"] not in ("HEALTH_ACCEPTED", "HEALTH_PENDING",
                                                     "HEALTH_FAILED", "HEALTH_UNAVAILABLE")
            or qualification["review_decision"] not in ("APPROVE", "REJECT")
            or qualification["physical_activation_authority"] is not False
            or qualification["acceptance"] != "NOT RUN"):
        raise ValueError("qualification result is not the bound scoped evidence")
    base = {"schema": SCHEMA, "policy_ref": policy["policy_ref"],
            "health_state": qualification["health_state"],
            "review_decision": qualification["review_decision"],
            "accountable_review": "DECLARED_REFERENCE_ONLY", "independent_review": "NOT RUN",
            "physical_activation_authority": False, "platform_type_approval": "NOT CLAIMED",
            "regulatory_applicability": "ZARC-ADOPT-027", "acceptance": "NOT RUN"}
    if binding is None:
        return dict(base, state="MISSING_AUTHORIZATION", authorization_ref=None,
                    campaign_classification=None, recovery_disposition=None, accountable_role=None)
    if not isinstance(binding, dict) or set(binding) != set(BINDING_FIELDS):
        raise ValueError("invalid update authorization binding fields")
    if (binding["schema"] != "zarc.update-authorization/1"
            or not is_valid_identifier(binding["authorization_ref"])
            or not is_valid_identifier(binding["accountable_role"])
            or not _digest(binding["authorization_sha256"])
            or not _digest(binding["release_record_sha256"])
            or not is_valid_identifier(binding["campaign_classification"])
            or binding["unit"] != policy["unit"] or binding["hardware"] != policy["hardware"]
            or binding["configuration_sha256"] != policy["configuration_sha256"]
            or binding["recovery_disposition"] not in RECOVERY_DISPOSITIONS
            or not _time(binding["authorized_at"]) or binding["authorized_at"] > now_ms
            or not _time(binding["expires_at"])):
        raise ValueError("authorization binding is not bound to the governed configuration")
    reported = dict(base, state=None, authorization_ref=binding["authorization_ref"],
                    campaign_classification=binding["campaign_classification"],
                    recovery_disposition=binding["recovery_disposition"],
                    accountable_role=binding["accountable_role"],
                    authorization_age_seconds=now_ms - binding["authorized_at"])
    if binding["campaign_classification"] not in policy["campaign_classifications"]:
        reported["state"] = "REFUSED_CAMPAIGN_CLASSIFICATION"
    elif now_ms - binding["authorized_at"] > policy["max_age_seconds"]:
        reported["state"] = "AUTHORIZATION_EXPIRED"
    elif qualification["health_state"] == "HEALTH_FAILED":
        reported["state"] = "REFUSED_HEALTH_FAILED"
    elif qualification["review_decision"] == "REJECT" or qualification["health_state"] in (
            "HEALTH_PENDING", "HEALTH_UNAVAILABLE"):
        reported["state"] = "INSTALLED_UNACCEPTED"
    elif binding["recovery_disposition"] == "CONTROLLED":
        reported["state"] = "ACCEPTED_UPDATE_WITH_CONTROLLED_RECOVERY"
    else:
        reported["state"] = "RECOVERY_UNCONTROLLED"
    return reported
