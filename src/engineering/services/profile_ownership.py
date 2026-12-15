"""Validate a candidate requirement-ownership catalog; no release approval."""
# SPDX-License-Identifier: Apache-2.0
import re

MAX_REQUIREMENTS = 4096
MAX_PROFILES = 128
MAX_CONFIGURATIONS = 256


def identifiers(values, maximum, label):
    if (not isinstance(values, list) or len(values) > maximum
            or any(not isinstance(value, str)
                   or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", value)
                   for value in values)):
        raise ValueError("invalid " + label)
    if len(set(values)) != len(values):
        raise ValueError("duplicate " + label)
    return set(values)


def validate_catalog(catalog, *, requirement_ids, allowed_profile_ids):
    """Check declared ownership against caller-selected controlled inventories.

    This candidate accepts identity-only C0 records. Higher conformance and
    actual supported configurations require separately approved evidence.
    """
    required = identifiers(requirement_ids, MAX_REQUIREMENTS, "requirement inventory")
    allowed = identifiers(allowed_profile_ids, MAX_PROFILES, "profile inventory")
    if not required or "Core" not in allowed:
        raise ValueError("empty requirement inventory or absent Core profile")
    if (not isinstance(catalog, dict) or set(catalog) != {"schema", "version", "profiles"}
            or catalog["schema"] != "zarc.profile-ownership/1"
            or not isinstance(catalog["version"], str)
            or not re.fullmatch(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}", catalog["version"])
            or not isinstance(catalog["profiles"], list)
            or not 1 <= len(catalog["profiles"]) <= MAX_PROFILES):
        raise ValueError("invalid candidate catalog")
    profiles = {}
    owners = {}
    for entry in catalog["profiles"]:
        if (not isinstance(entry, dict) or set(entry) != {
                "id", "required", "optional", "dependencies", "conformance",
                "candidate_configurations", "evidence_ids"}):
            raise ValueError("invalid profile fields")
        profile = entry["id"]
        if not isinstance(profile, str) or profile not in allowed or profile in profiles:
            raise ValueError("unknown or duplicate profile")
        mandatory = identifiers(entry["required"], MAX_REQUIREMENTS, "required obligations")
        optional = identifiers(entry["optional"], MAX_REQUIREMENTS, "optional obligations")
        if mandatory & optional:
            raise ValueError("multiple ownership in profile")
        for requirement in mandatory | optional:
            if requirement not in required:
                raise ValueError("unknown requirement: " + requirement)
            if requirement in owners:
                raise ValueError("multiple ownership: " + requirement)
            owners[requirement] = profile
        dependencies = identifiers(entry["dependencies"], MAX_PROFILES, "dependencies")
        if profile in dependencies or not dependencies <= allowed:
            raise ValueError("unknown or self dependency")
        identifiers(entry["candidate_configurations"], MAX_CONFIGURATIONS, "configurations")
        if entry["conformance"] != "C0" or entry["evidence_ids"] != []:
            raise ValueError("candidate cannot claim execution or higher conformance")
        profiles[profile] = dependencies
    if "Core" not in profiles or profiles["Core"]:
        raise ValueError("Core profile missing or dependent on another profile")
    if set(owners) != required:
        raise ValueError("unassigned requirements: " + ", ".join(sorted(required - owners.keys())))
    if any(not dependencies <= profiles.keys() for dependencies in profiles.values()):
        raise ValueError("dependency not declared in catalog")
    # Bounded deterministic topological ordering; reject cycles.
    pending = dict(profiles)
    order = []
    while pending:
        ready = sorted(profile for profile, deps in pending.items() if not deps.intersection(pending))
        if not ready:
            raise ValueError("cyclic profile dependencies")
        for profile in ready:
            del pending[profile]
            order.append(profile)
    return {"schema": catalog["schema"], "version": catalog["version"],
            "ownership": dict(sorted(owners.items())), "profile_order": order,
            "unassigned": [], "multiply_assigned": [],
            "scope": "CALLER_DECLARED_CANDIDATE", "conformance": "C0",
            "acceptance": "NOT RUN", "release_authority": False}
