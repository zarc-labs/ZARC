# SPDX-License-Identifier: Apache-2.0
"""Offline, fail-closed review of resolved recipients; never sends email."""
import re

MAX_ROWS = 10000
ADDRESS = re.compile(r"[a-z0-9][a-z0-9._+%-]{0,63}@[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?\.[a-z]{2,63}")


def normalize(value):
    if type(value) is not str or len(value) > 320:
        raise ValueError("unsupported recipient address")
    # Conservative ASCII subset only; no provider-specific dot/plus rewriting.
    value = value.strip().lower()
    if not ADDRESS.fullmatch(value) or ".." in value:
        raise ValueError("unsupported recipient address")
    return value


def review(contacts, exclusions, recipients, *, registry_verified, campaign_reviewed):
    """Contacts and exclusions are private, owner-resolved input, never output.

    All To/Cc/Bcc recipients must be provided as one complete envelope.
    The caller must independently verify registry completeness and resolve
    aliases, forwarding and groups; this helper does not discover identities.
    """
    reasons = []
    if registry_verified is not True:
        reasons.append("REGISTRY_UNVERIFIED")
    if campaign_reviewed is not True:
        reasons.append("CAMPAIGN_UNREVIEWED")
    if type(contacts) is not list or type(exclusions) is not list or type(recipients) is not list:
        raise ValueError("invalid inventory")
    if any(len(x) > MAX_ROWS for x in (contacts, exclusions, recipients)):
        raise ValueError("inventory too large")
    identities = set()
    aliases = {}
    for contact in contacts:
        if type(contact) is not dict or set(contact) != {"id", "aliases"}:
            raise ValueError("invalid contact record")
        identity = contact["id"]
        if type(identity) is not str or not identity or len(identity) > 128 or identity in identities:
            raise ValueError("invalid contact identity")
        identities.add(identity)
        addresses = contact["aliases"]
        if type(addresses) is not list or not 1 <= len(addresses) <= 128:
            raise ValueError("invalid alias inventory")
        for address in addresses:
            key = normalize(address)
            if key in aliases and aliases[key] != identity:
                raise ValueError("ambiguous alias")
            aliases[key] = identity
    if any(type(x) is not str or x not in identities for x in exclusions):
        raise ValueError("unresolved exclusion")
    blocked = set(exclusions)
    if len(blocked) < 2:
        reasons.append("EXCLUSION_INVENTORY_INCOMPLETE")
    seen = set()
    excluded = unknown = duplicate = 0
    for address in recipients:
        identity = aliases.get(normalize(address))
        if identity is None:
            unknown += 1
            continue
        if identity in seen:
            duplicate += 1
        seen.add(identity)
        if identity in blocked:
            excluded += 1
    if not recipients:
        reasons.append("EMPTY_ENVELOPE")
    if excluded:
        reasons.append("EXCLUDED_RECIPIENT")
    if unknown:
        reasons.append("UNRESOLVED_RECIPIENT")
    if duplicate:
        reasons.append("DUPLICATE_CONTACT")
    return {"schema": "zarc.outreach-review/1", "result": "HOLD" if reasons else "NO_MATCH_IN_SUPPLIED_REGISTER",
            "reasons": reasons, "recipient_count": len(recipients), "excluded_count": excluded,
            "unresolved_count": unknown, "duplicate_count": duplicate,
            "send_authority": False, "operational_enforcement": "NOT VERIFIED"}
