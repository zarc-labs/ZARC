"""H0-04: disclosure filtering with denial records at permitted visibility."""

from __future__ import annotations

from .serialization import canonical_bytes
from .input_inspection import normalize_fact
from .model import LoadedWorkspace, fact_key


class ViewPermissionError(ValueError):
    pass


PROTECTIONS = ("SECRET", "DEVICE_AUTHORITY")
PROTECTION_REASONS = {"SECRET": "PROTECTED_SECRET",
                      "DEVICE_AUTHORITY": "DEVICE_AUTHORITY_EXCLUDED"}


def _protected_fields(permissions: dict) -> dict:
    """Validate the optional protected-class registry; protected fields never disclose."""
    entries = permissions.get("protected_fields", [])
    if not isinstance(entries, list):
        raise ViewPermissionError("invalid protected field registry")
    registry: dict = {}
    for rule in entries:
        if (
            not isinstance(rule, dict)
            or set(rule) != {"subject_id", "attribute", "protection"}
            or rule.get("protection") not in PROTECTIONS
        ):
            raise ViewPermissionError("invalid protected classification")
        registry[(rule["subject_id"], rule["attribute"])] = rule["protection"]
    return registry


def _field_sensitivity(workspace: LoadedWorkspace, permissions: dict, fact: dict) -> str:
    for rule in permissions.get("field_classification", []):
        if (
            rule.get("subject_id") == fact.get("subject_id")
            and rule.get("attribute") == fact.get("attribute")
        ):
            return rule.get("sensitivity", fact.get("sensitivity"))
    return fact.get("sensitivity")


def build_view(workspace: LoadedWorkspace, role: str) -> tuple[dict, dict]:
    permissions = workspace.one("permissions")
    role_entry = next(
        (item for item in permissions.get("roles", []) if item.get("role") == role),
        None,
    )
    if role_entry is None:
        raise ViewPermissionError(f"unknown role: {role}")
    allowed = set(role_entry.get("allowed_sensitivities", []))
    protected = _protected_fields(permissions)
    active_revision = workspace.manifest.get("active_revision")
    view_id = f"VIEW-{role.upper()}-{workspace.configuration_id}"

    visible: list[dict] = []
    denials: list[dict] = []
    for fact in workspace.facts_by_revision(active_revision):
        protection = protected.get((fact.get("subject_id"), fact.get("attribute")))
        if protection is not None:
            # A protected secret or a device-authority field is excluded for every
            # role, regardless of the role's allowed sensitivities.
            denials.append(
                {
                    "field_ref": fact_key(fact),
                    "reason": PROTECTION_REASONS[protection],
                    "value_disclosed": False,
                }
            )
            continue
        sensitivity = _field_sensitivity(workspace, permissions, fact)
        if sensitivity in allowed:
            visible.append(normalize_fact(fact))
        else:
            denials.append(
                {
                    "field_ref": fact_key(fact),
                    "reason": "SENSITIVITY_NOT_PERMITTED",
                    "value_disclosed": False,
                }
            )

    view = {
        "schema": "zarc.filtered-view/1.0.0",
        "view_id": view_id,
        "role": role,
        "workspace_id": workspace.workspace_id,
        "configuration_id": workspace.configuration_id,
        "revision": active_revision,
        "default_visibility": "deny",
        "facts": sorted(visible, key=lambda item: item["fact_id"]),
        "denied_count": len(denials),
        "denied_reason_codes": sorted({item["reason"] for item in denials}),
        "audit_visibility": permissions.get("audit", {}).get("record_visibility"),
    }
    audit = {
        "schema": "zarc.permission-audit/1.0.0",
        "view_id": view_id,
        "role": role,
        "record_visibility": permissions.get("audit", {}).get("record_visibility", "internal-audit"),
        "denied_count": len(denials),
        "denials": sorted(denials, key=lambda item: item["field_ref"]),
    }
    return view, audit


def check_permission_case(
    permitted_view: dict,
    denied_view: dict,
    audit: dict,
    case: dict,
) -> dict:
    permission_case = case.get("permission_case", {})
    protected = permission_case.get("protected_field")
    forbidden = permission_case.get("forbidden_value")
    expected_reason = permission_case.get("denial_reason", "SENSITIVITY_NOT_PERMITTED")
    checks = []

    permitted_fields = {
        fact_key(fact)
        for fact in permitted_view.get("facts", [])
    }
    denied_fields = {
        fact_key(fact)
        for fact in denied_view.get("facts", [])
    }
    checks.append(
        {
            "check": "permitted_view_contains_protected_field",
            "status": "PASS" if protected in permitted_fields else "FAIL",
        }
    )
    checks.append(
        {
            "check": "denied_view_omits_protected_field",
            "status": "PASS" if protected not in denied_fields else "FAIL",
        }
    )
    forbidden_bytes = canonical_bytes(forbidden)
    view_bytes = canonical_bytes(denied_view)
    audit_bytes = canonical_bytes(audit)
    checks.append(
        {
            "check": "denied_view_omits_protected_value",
            "status": "PASS" if forbidden_bytes not in view_bytes else "FAIL",
        }
    )
    checks.append(
        {
            "check": "permitted_denial_record_omits_value",
            "status": "PASS" if forbidden_bytes not in audit_bytes else "FAIL",
        }
    )
    reasons = [item.get("reason") for item in audit.get("denials", [])]
    checks.append(
        {
            "check": "denial_reason_recorded",
            "status": "PASS" if expected_reason in reasons else "FAIL",
        }
    )
    field_refs = [item.get("field_ref") for item in audit.get("denials", [])]
    checks.append(
        {
            "check": "denial_field_reference_recorded",
            "status": "PASS" if protected in field_refs else "FAIL",
        }
    )
    verdict = "PASS" if all(item["status"] == "PASS" for item in checks) else "FAIL"
    return {"verdict": verdict, "checks": checks}
