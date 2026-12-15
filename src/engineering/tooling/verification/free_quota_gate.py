# SPDX-License-Identifier: Apache-2.0
"""Offline review of a proposed free-only operation, not a provider enforcement control."""

MAX_QUANTITY = (1 << 63) - 1


def assess(*, auto_recharge_disabled, paid_fallback_disabled, terms_verified,
           observation_current, unit, remaining, worst_case, reserve):
    flags = {"AUTO_RECHARGE_DISABLED": auto_recharge_disabled,
             "PAID_FALLBACK_DISABLED": paid_fallback_disabled,
             "TERMS_VERIFIED": terms_verified,
             "OBSERVATION_CURRENT": observation_current}
    reasons = []
    for label, value in flags.items():
        if value is not None and type(value) is not bool:
            raise ValueError("invalid control state")
        if value is not True:
            reasons.append("UNCONFIRMED_" + label)
    if unit is not None and (type(unit) is not str or not unit.strip() or len(unit) > 64):
        raise ValueError("invalid quota unit")
    for value in (remaining, worst_case, reserve):
        if value is not None and (type(value) is not int or not 0 <= value <= MAX_QUANTITY):
            raise ValueError("invalid quota quantity")
    if worst_case == 0:
        raise ValueError("operation requires a positive bound")
    if unit is None or any(v is None for v in (remaining, worst_case, reserve)):
        reasons.append("UNKNOWN_QUOTA")
    elif remaining < worst_case + reserve:
        reasons.append("INSUFFICIENT_FREE_QUOTA")
    return {"schema": "zarc.free-quota-review/1", "reasons": reasons,
            "result": "HOLD" if reasons else "WITHIN_DECLARED_FREE_BOUND",
            "unit": unit, "remaining": remaining, "worst_case": worst_case,
            "reserve": reserve, "execution_authority": False,
            "provider_enforcement": "NOT VERIFIED", "billing_authority": False}
