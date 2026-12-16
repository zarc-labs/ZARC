# SPDX-License-Identifier: Apache-2.0
"""Validation of virtual OS fixture profiles (B06 platform abstraction).

Validates the structure and consistency of os-profile definitions used by
simulation runners. Ensures each profile declares required fields, valid
CPU architectures, supported OS types and coherent runner/oracle references.
Does not execute builds or claim physical evidence.
"""
import json
import re
from copy import deepcopy

SCHEMA = "zarc.virtual-os-fixtures/1"
VALID_CPUS = frozenset({
    "ARM Cortex-M3", "ARM Cortex-M4", "ARM Cortex-M7",
    "ARM Cortex-A53", "ARM Cortex-A72", "ARM Cortex-R5",
    "RISC-V RV32", "RISC-V RV64",
    "x86-64",
})
VALID_OS = frozenset({"FreeRTOS", "Zephyr", "Linux", "bare-metal", "RTOS"})
VALID_STATES = frozenset({"IMPLEMENTED", "IMPLEMENTED NOT RUN", "PLANNED", "DEPRECATED"})
VALID_ROLES = frozenset({
    "zone controller candidate", "central compute candidate",
    "gateway candidate", "domain controller candidate",
})
IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}")
MAX_PROFILES = 32


def _identity(value, field):
    if not isinstance(value, str) or not IDENTITY.fullmatch(value):
        raise ValueError(f"invalid {field}")
    return value


def validate_profile(profile, index):
    """Validate one OS fixture profile entry."""
    required = {"id", "cpu", "role", "os", "source", "machine", "runner", "oracle", "state"}
    optional = {"configuration", "guest"}
    if not isinstance(profile, dict):
        raise ValueError(f"profile[{index}]: must be a dict")
    fields = set(profile.keys())
    if not required <= fields:
        missing = required - fields
        raise ValueError(f"profile[{index}]: missing fields: {sorted(missing)}")
    if not fields <= (required | optional):
        extra = fields - required - optional
        raise ValueError(f"profile[{index}]: unexpected fields: {sorted(extra)}")
    _identity(profile["id"], f"profile[{index}].id")
    if profile["cpu"] not in VALID_CPUS:
        raise ValueError(f"profile[{index}]: unsupported CPU: {profile['cpu']}")
    if profile["role"] not in VALID_ROLES:
        raise ValueError(f"profile[{index}]: unsupported role: {profile['role']}")
    if profile["os"] not in VALID_OS:
        raise ValueError(f"profile[{index}]: unsupported OS: {profile['os']}")
    if not isinstance(profile["source"], str) or len(profile["source"]) < 10:
        raise ValueError(f"profile[{index}]: invalid source reference")
    _identity(profile["machine"], f"profile[{index}].machine")
    _identity(profile["runner"], f"profile[{index}].runner")
    if not isinstance(profile["oracle"], str) or not profile["oracle"].strip():
        raise ValueError(f"profile[{index}]: invalid oracle")
    if profile["state"] not in VALID_STATES:
        raise ValueError(f"profile[{index}]: invalid state: {profile['state']}")
    if "configuration" in profile:
        _identity(profile["configuration"], f"profile[{index}].configuration")
    if "guest" in profile:
        _identity(profile["guest"], f"profile[{index}].guest")


def validate_profiles_document(document):
    """Validate a complete profiles.json document.

    Returns the document if valid; raises ValueError on any violation.
    """
    if not isinstance(document, dict):
        raise ValueError("profiles document must be a dict")
    if document.get("schema") != SCHEMA:
        raise ValueError(f"unsupported schema: {document.get('schema')}")
    if not isinstance(document.get("scope"), str) or not document["scope"].strip():
        raise ValueError("invalid scope")
    profiles = document.get("profiles")
    if not isinstance(profiles, list) or not 1 <= len(profiles) <= MAX_PROFILES:
        raise ValueError("invalid profiles inventory")
    seen_ids = set()
    for i, profile in enumerate(profiles):
        validate_profile(profile, i)
        pid = profile["id"]
        if pid in seen_ids:
            raise ValueError(f"profile[{i}]: duplicate id: {pid}")
        seen_ids.add(pid)
    return document


def load_and_validate(path):
    """Load a profiles JSON file and validate its structure.

    Returns the validated document. Raises ValueError or FileNotFoundError.
    """
    with open(path, "r", encoding="utf-8") as stream:
        document = json.load(stream)
    return validate_profiles_document(document)