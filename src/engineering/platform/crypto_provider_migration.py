# SPDX-License-Identifier: Apache-2.0
"""Bounded crypto-provider migration reference (ZARC-ASR-014).

Models controlled algorithm and key-format migration between two approved
provider configurations without changing application logic or silently weakening
approved security policy. The reference is synthetic: it performs no real
cryptography, measures no target resource cost and grants no provider or key
authority. A migration to an unsupported provider stays OPEN rather than being
forced; policy-disallowed or unsupported algorithms and key formats are refused.
Threat horizon, measured cost and provider qualification remain external
obligations.
"""
from engineering.services.composition import is_valid_identifier


class MigrationRejection(ValueError):
    """Refusal tied to the declared migration policy, not product authority."""


USAGE_FIELDS = ("algorithm", "key_format")
MAX_USAGES = 64


def _bounded(value):
    return type(value) is str and 0 < len(value) <= 128


class CryptoProviderMigration:
    """Approved-provider capability check with counted migration outcomes."""

    def __init__(self, *, providers, approved_algorithms):
        if type(providers) is not dict or not providers:
            raise MigrationRejection("providers must be a declared provider capability map")
        for provider, capability in providers.items():
            if not is_valid_identifier(provider) or type(capability) is not dict:
                raise MigrationRejection("invalid provider capability declaration")
            algorithms = capability.get("algorithms")
            key_formats = capability.get("key_formats")
            if type(algorithms) is not tuple or not algorithms or not all(_bounded(a) for a in algorithms):
                raise MigrationRejection("provider algorithms must be a bounded tuple")
            if type(key_formats) is not tuple or not key_formats or not all(_bounded(k) for k in key_formats):
                raise MigrationRejection("provider key formats must be a bounded tuple")
        if type(approved_algorithms) is not tuple or not approved_algorithms or not all(
                _bounded(a) for a in approved_algorithms):
            raise MigrationRejection("approved algorithms must be a bounded tuple")
        self._providers = providers
        self._approved = frozenset(approved_algorithms)
        self._migrated = 0
        self._open = 0
        self._refused = 0

    def migrate(self, source, target, usages, *, actor):
        if not is_valid_identifier(source) or not is_valid_identifier(target):
            raise MigrationRejection("source and target must be valid provider identifiers")
        if source not in self._providers:
            raise MigrationRejection("source provider is not a declared provider")
        if not is_valid_identifier(actor):
            raise MigrationRejection("actor must be a valid identifier")
        if type(usages) is not list or len(usages) > MAX_USAGES:
            raise MigrationRejection("usages must be a bounded list")
        if target not in self._providers:
            self._open += 1
            return {"state": "OPEN", "reason": "TARGET_PROVIDER_UNSUPPORTED",
                    "source": source, "target": target, "migrated_usages": 0,
                    "authority_granted": False, "acceptance": "NOT RUN"}
        target_capability = self._providers[target]
        for usage in usages:
            from engineering.services.composition import validate_exact_fields
            try:
                validate_exact_fields(usage, USAGE_FIELDS, source="usage")
            except ValueError as rejection:
                self._refused += 1
                raise MigrationRejection(str(rejection))
            if not _bounded(usage["algorithm"]) or not _bounded(usage["key_format"]):
                self._refused += 1
                raise MigrationRejection("usage algorithm or key format out of bounds")
            if usage["algorithm"] not in self._approved:
                self._refused += 1
                raise MigrationRejection("algorithm is not policy-approved")
            if usage["algorithm"] not in target_capability["algorithms"]:
                self._refused += 1
                raise MigrationRejection("target provider does not support the algorithm")
            if usage["key_format"] not in target_capability["key_formats"]:
                self._refused += 1
                raise MigrationRejection("target provider does not support the key format")
        self._migrated += 1
        return {"state": "MIGRATED", "reason": "", "source": source, "target": target,
                "migrated_usages": len(usages), "authority_granted": False,
                "hardware_effect": "NOT RUN", "acceptance": "NOT RUN"}

    def report(self):
        return {"schema": "zarc.crypto-provider-migration/1",
                "providers": sorted(self._providers), "migrated": self._migrated,
                "open": self._open, "refused": self._refused,
                "authority_granted": False, "hardware_effect": "NOT RUN", "acceptance": "NOT RUN"}
