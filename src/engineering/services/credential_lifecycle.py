# SPDX-License-Identifier: Apache-2.0
"""Bounded credential lifecycle reference (ZARC-ASR-005).

Models device-identity credential provisioning, authorized replacement,
rotation and revocation against an explicit set of approved security providers
with declared capabilities and a regional policy. The reference is synthetic:
it holds no real key material, performs no hardware operation and grants no
authority. Every result records ``hardware_effect`` and ``acceptance`` as NOT
RUN; approved-provider compatibility, review audit and factory serial/test
records (ZARC-ADOPT-009) remain external obligations.
"""
import re

from engineering.services.composition import is_valid_identifier, validate_exact_fields


class CredentialRejection(ValueError):
    """Refusal tied to the declared lifecycle constraint, not product authority."""


PROVIDER_CAPABILITIES = {
    "reference/1": {"hardware_backed": False},
    "hardware-backed/1": {"hardware_backed": True},
}
CREDENTIAL_FIELDS = ("credential_id", "device_identity", "provider", "region", "hardware_backed")
MAX_CREDENTIALS = 128


def _bounded(value):
    return type(value) is str and 0 < len(value) <= 80


def _pin(value):
    return type(value) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}", value) is not None


class CredentialLifecycle:
    """Explicit provider capabilities, ownership and regional policy, counted refusals."""

    def __init__(self, *, providers, regions, owner):
        if type(providers) is not tuple or not providers or not all(
                type(p) is str and p in PROVIDER_CAPABILITIES for p in providers):
            raise CredentialRejection("providers must be declared approved providers")
        if type(regions) is not tuple or not regions or not all(
                type(r) is str and _bounded(r) for r in regions):
            raise CredentialRejection("regions must be declared regional policy identifiers")
        if not is_valid_identifier(owner):
            raise CredentialRejection("owner must be a valid identifier")
        self._providers = tuple(providers)
        self._regions = tuple(regions)
        self._owner = owner
        self._credentials = {}
        self._versions = {}
        self._audit = []
        self._refused = 0

    def _log(self, action, credential_id, actor, decision, reason=""):
        self._audit.append({"sequence": len(self._audit), "action": action,
                            "credential_id": credential_id, "actor": actor,
                            "decision": decision, "reason": reason})

    def _refuse(self, credential_id, actor, reason):
        self._refused += 1
        self._log("OPERATION", credential_id, actor, "REFUSED", reason)
        raise CredentialRejection(reason)

    def _validate_record(self, record, region):
        validate_exact_fields(record, CREDENTIAL_FIELDS, source="credential")
        if not _pin(record["credential_id"]) or not _pin(record["device_identity"]):
            raise CredentialRejection("credential identity must be a valid identifier")
        if record["provider"] not in self._providers:
            raise CredentialRejection("provider is not an approved provider")
        if type(record["hardware_backed"]) is not bool:
            raise CredentialRejection("hardware_backed must be a boolean")
        if record["hardware_backed"] and not PROVIDER_CAPABILITIES[record["provider"]]["hardware_backed"]:
            raise CredentialRejection("provider does not support hardware-backed storage")
        if region is not None and record["region"] not in region:
            raise CredentialRejection("region is outside the declared regional policy")

    def _active_for(self, device_identity):
        for cid, record in self._credentials.items():
            if record["device_identity"] == device_identity and record["status"] == "ACTIVE":
                return cid
        return None

    def provision(self, record):
        actor = self._owner
        try:
            self._validate_record(record, self._regions)
        except ValueError as rejection:
            self._refuse(record.get("credential_id") if type(record) is dict else None,
                         actor, str(rejection))
        if len(self._credentials) >= MAX_CREDENTIALS:
            self._refuse(record["credential_id"], actor, "credential capacity exceeded")
        existing = self._active_for(record["device_identity"])
        if existing is not None:
            self._refuse(record["credential_id"], actor, "duplicate identity for an active credential")
        self._credentials[record["credential_id"]] = {**record, "status": "ACTIVE"}
        self._versions[record["credential_id"]] = 1
        self._log("PROVISION", record["credential_id"], actor, "RECORDED")
        return {**self._credentials[record["credential_id"]], "version": 1,
                "authority_granted": False, "hardware_effect": "NOT RUN", "acceptance": "NOT RUN"}

    def replace(self, credential_id, record, *, actor, authorized):
        if not is_valid_identifier(actor):
            self._refuse(credential_id, actor, "actor must be a valid identifier")
        current = self._credentials.get(credential_id)
        if current is None or current["status"] != "ACTIVE":
            self._refuse(credential_id, actor, "credential to replace is not active")
        if actor != self._owner:
            self._refuse(credential_id, actor, "replacement requires the accountable owner")
        if authorized is not True:
            self._refuse(record["credential_id"], actor, "replacement is not authorized")
        try:
            self._validate_record(record, self._regions)
        except ValueError as rejection:
            self._refuse(record.get("credential_id") if type(record) is dict else None,
                         actor, str(rejection))
        if record["device_identity"] != current["device_identity"]:
            self._refuse(record["credential_id"], actor, "replacement must preserve device identity")
        current["status"] = "REVOKED"
        self._log("REPLACE", credential_id, actor, "RECORDED", "superseded")
        result = self.provision(record)
        return {**result, "replaced": credential_id}

    def rotate(self, credential_id, *, actor):
        current = self._credentials.get(credential_id)
        if current is None or current["status"] != "ACTIVE":
            self._refuse(credential_id, actor, "credential to rotate is not active")
        if actor != self._owner:
            self._refuse(credential_id, actor, "rotation requires the accountable owner")
        version = self._versions[credential_id] + 1
        self._versions[credential_id] = version
        self._log("ROTATE", credential_id, actor, "RECORDED")
        return {**current, "version": version, "authority_granted": False,
                "hardware_effect": "NOT RUN", "acceptance": "NOT RUN"}

    def revoke(self, credential_id, *, actor, reason):
        current = self._credentials.get(credential_id)
        if current is None:
            self._refuse(credential_id, actor, "credential to revoke is unknown")
        if current["status"] != "ACTIVE":
            self._refuse(credential_id, actor, "credential is not active")
        if actor != self._owner:
            self._refuse(credential_id, actor, "revocation requires the accountable owner")
        if not _bounded(reason):
            self._refuse(credential_id, actor, "revocation reason must be recorded")
        current["status"] = "REVOKED"
        self._log("REVOKE", credential_id, actor, "RECORDED", reason)
        return {**current, "authority_granted": False, "hardware_effect": "NOT RUN",
                "acceptance": "NOT RUN"}

    def report(self):
        active = sum(r["status"] == "ACTIVE" for r in self._credentials.values())
        revoked = sum(r["status"] == "REVOKED" for r in self._credentials.values())
        return {"schema": "zarc.credential-lifecycle/1", "owner": self._owner,
                "providers": list(self._providers), "regions": list(self._regions),
                "credentials": len(self._credentials), "active": active, "revoked": revoked,
                "refused_count": self._refused, "audit_entries": len(self._audit),
                "authority_granted": False, "hardware_effect": "NOT RUN", "acceptance": "NOT RUN"}
