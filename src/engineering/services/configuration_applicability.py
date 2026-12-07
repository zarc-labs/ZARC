# SPDX-License-Identifier: MIT
"""Candidate applicability derived from versioned manifest facts and SRS vocabulary."""
import csv
import hashlib
import io
import re

from engineering.local_exchange.serialization import sha256_object

SCHEMA = "zarc.configuration-applicability/1"
RULESET = "zarc.requirement-selection-rules/1"
TOPOLOGIES = ("standalone", "distributed", "zonal", "companion", "integrated")
DERIVED = {"AI", "EDGE_AI_OR_EXTERNAL_AI", "ZONE", "PRODUCT_LIFECYCLE"}
EXTERNAL_FACT = "EXTERNAL_ADVISORY_AI"
IMPLICATIONS = {
    "BROKER": ("HOST", "TRANSPORT"),
    "CAN_DIAGNOSTICS": ("CAN", "TRANSPORT"),
    "COMMERCIAL_PILOT": ("INDUSTRY_PILOT",),
    "COORDINATED_UPDATE": ("UPDATE",),
    "DOIP": ("ETHERNET", "TRANSPORT"),
    "FLEET": ("HOST", "TRANSPORT"),
    "MANUFACTURING": ("SOFTWARE_INVENTORY",),
    "MIXED_CRITICALITY": ("ISOLATION", "SAFETY_SCOPE"),
    "MULTI_APP": ("COMPONENTS",),
    "RELOCATABLE_COMPONENTS": ("COMPONENTS",),
    "RUNTIME_RELOCATION": ("RELOCATABLE_COMPONENTS",),
    "SAFETY_COMMUNICATION": ("SAFETY_SCOPE", "TRANSPORT"),
    "SDV": ("HOST",),
    "SOC_IPC": ("TRANSPORT",),
    "SOME_IP_HOST": ("SOME_IP", "HOST"),
    "SYSTEM_SLEEP": ("PM",),
    "T1S": ("ETHERNET",),
    "TSN": ("ETHERNET", "TIME_SYNC"),
    "UPDATE": ("SOFTWARE_INVENTORY",),
    "VHAL": ("HOST",),
    "AI_SAFETY": ("SAFETY_SCOPE",),
}
ALTERNATIVES = {
    "AI_SAFETY": ("EDGE_AI", EXTERNAL_FACT),
    "VIRTUAL_PROVIDER": ("VIRTUAL_ECU", "CO_SIMULATION"),
}
REQUIREMENT_FIELDS = (
    "ID", "Parent", "Scope", "Gate", "Owner", "Profile", "Applicability",
    "Claim_scope", "Requirement", "Acceptance", "Verification_method",
    "Stakeholder_needs", "Status", "Evidence",
)


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _pin(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _read_csv(raw, expected, fields, count):
    _require(isinstance(raw, bytes) and 1 <= len(raw) <= 512 * 1024
             and _pin(expected) and hashlib.sha256(raw).hexdigest() == expected,
             "controlled input size or fingerprint mismatch")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    _require(tuple(reader.fieldnames or ()) == fields, "unexpected controlled input columns")
    rows = list(reader)
    _require(len(rows) == count and all(None not in row and None not in row.values() for row in rows),
             "unexpected controlled input inventory")
    return rows


def _selection(values, allowed, name):
    _require(isinstance(values, list) and all(isinstance(v, str) and v in allowed for v in values)
             and len(values) == len(set(values)), f"unknown or duplicate {name}")
    return set(values)


def resolve_applicability(requirements_csv, vocabulary_csv, manifest, *,
                          expected_requirements_sha256, expected_vocabulary_sha256):
    """Report each of the 380 controlled requirement IDs, not product acceptance.

    Explicit feature facts must originate in the caller's resolved configuration.
    No requirement-ID toggles are accepted. Absence review records and input pins
    are caller declarations, not authenticated owner decisions. Portfolio and
    other non-image obligations are never waived by an image manifest.
    """
    requirements = _read_csv(requirements_csv, expected_requirements_sha256, REQUIREMENT_FIELDS, 380)
    vocabulary = _read_csv(vocabulary_csv, expected_vocabulary_sha256, ("Condition", "Meaning", "Kind"), 131)
    conditions = {r["Condition"]: r["Kind"] for r in vocabulary}
    _require(len(conditions) == 131, "duplicate vocabulary identity")
    features = {k.removeprefix("SELECTED:") for k, v in conditions.items()
                if v == "activation" and k.startswith("SELECTED:")}
    qualifiers = {k for k, v in conditions.items() if v == "qualifier"}
    _require(len(features) == 111 and len(qualifiers) == 20, "unexpected vocabulary kind")
    ids = {row["ID"] for row in requirements}
    _require(len(ids) == 380 and all(re.fullmatch(r"ZARC-[A-Z0-9-]+", i) for i in ids),
             "invalid requirement identities")
    fields = {"schema", "ruleset", "configuration", "topology", "scopes",
              "profile_assignments", "features", "reviewed_absence", "qualifiers", "bindings"}
    _require(isinstance(manifest, dict) and set(manifest) == fields
             and manifest["schema"] == SCHEMA and manifest["ruleset"] == RULESET,
             "unsupported manifest or ruleset")
    _require(isinstance(manifest["configuration"], str)
             and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", manifest["configuration"]),
             "invalid configuration identity")
    _require(manifest["topology"] in TOPOLOGIES, "unknown topology")
    scopes = _selection(manifest["scopes"], {"LAB", "P"}, "image scope")
    _require(bool(scopes), "image scope required")
    profile_assignments = _selection(manifest["profile_assignments"],
                                     {r["Profile"] for r in requirements if r["Scope"] == "P"},
                                     "profile assignment")
    _require(("P" in scopes) == bool(profile_assignments), "missing or contradictory profile allocation")
    available_features = (features - DERIVED) | {EXTERNAL_FACT}
    selected = _selection(manifest["features"], available_features, "feature or derived alias")
    selected_qualifiers = _selection(manifest["qualifiers"],
                                    qualifiers - {"ALL", "CONFIGURATION", "PORTFOLIO", "I", "Z", "C:UART", "I:IPC"},
                                    "scope qualifier")
    bindings = _selection(manifest["bindings"], {"UART", "IPC"}, "binding fact")
    absent = manifest["reviewed_absence"]
    _require(isinstance(absent, dict) and set(absent) <= available_features
             and not set(absent).intersection(selected), "contradictory or unknown feature absence")
    for record in absent.values():
        _require(isinstance(record, dict) and set(record) == {"owner", "rationale", "review_sha256"}
                 and isinstance(record["owner"], str) and 1 <= len(record["owner"].strip()) <= 128
                 and isinstance(record["rationale"], str) and 1 <= len(record["rationale"].strip()) <= 1024
                 and _pin(record["review_sha256"]), "missing reviewed absence rationale or reference")
    blockers = []
    for feature in sorted(selected):
        for required in IMPLICATIONS.get(feature, ()):
            if required not in selected:
                blockers.append({"feature": feature, "required": required, "reason": "missing implied selection"})
        alternatives = ALTERNATIVES.get(feature)
        if alternatives and not selected.intersection(alternatives):
            blockers.append({"feature": feature, "required_any": list(alternatives),
                             "reason": "missing implied alternative"})
        if feature in ("CAN_DIAGNOSTICS", "DOIP"):
            # Vocabulary mentions AUTOMOTIVE_DIAGNOSTICS but does not define a
            # corresponding activation condition. Do not equate it silently.
            blockers.append({"feature": feature, "required": "AUTOMOTIVE_DIAGNOSTICS",
                             "reason": "unresolved vocabulary implication"})
    derived_from = {
        "EDGE_AI_OR_EXTERNAL_AI": {"EDGE_AI", EXTERNAL_FACT},
        "AI": {"EDGE_AI", EXTERNAL_FACT, "AI_ASSISTED_DEV", "AI_SAFETY"},
        "PRODUCT_LIFECYCLE": {"MANUFACTURING", "SERVICE", "MULTISTAGE_VEHICLE"},
    }
    for feature, contributors in derived_from.items():
        if selected.intersection(contributors):
            selected.add(feature)
        elif feature != "PRODUCT_LIFECYCLE" and contributors <= set(absent):
            absent = {**absent, feature: {"derived_from": sorted(contributors),
                                        "reviews": [absent[c] for c in sorted(contributors)]}}
    if manifest["topology"] == "zonal":
        selected.add("ZONE")

    def status_for(condition):
        if condition.startswith("SELECTED:"):
            feature = condition.removeprefix("SELECTED:")
            if feature in selected:
                return "APPLICABLE", "selected manifest fact or derived selection", None
            if feature in absent:
                return "NOT_APPLICABLE", "caller-declared reviewed feature absence", absent[feature]
            return "UNRESOLVED", "feature selection or reviewed absence missing", None
        if condition in ("ALL", "CONFIGURATION", "When the assigned scope is selected"):
            return "APPLICABLE", "assigned image scope selected", None
        if condition == "I" and manifest["topology"] == "integrated":
            return "APPLICABLE", "integrated topology selected", None
        if condition == "Z" and manifest["topology"] == "zonal":
            return "APPLICABLE", "zonal topology selected", None
        if condition == "C:UART" and manifest["topology"] == "companion" and "UART" in bindings:
            return "APPLICABLE", "companion UART binding selected", None
        if condition == "I:IPC" and manifest["topology"] == "integrated" and "IPC" in bindings:
            return "APPLICABLE", "integrated IPC binding selected", None
        if condition in selected_qualifiers:
            return "APPLICABLE", "declared scope qualifier selected", None
        if (condition == "Any one of the selected safety, safety-communication or cybersecurity scopes"
                and selected.intersection({"SAFETY_SCOPE", "SAFETY_COMMUNICATION"})):
            return "APPLICABLE", "selected safety allocation; remaining subcases require review", None
        return "UNRESOLVED", "scope-specific allocation or reviewed rationale missing", None

    rows = []
    for row in requirements:
        condition, separator, assessment = row["Applicability"].partition(" / ")
        _require(condition in conditions and (not separator or assessment in qualifiers),
                 f"unknown applicability expression: {row['ID']}")
        portfolio = row["Scope"] == "PORT" or condition == "PORTFOLIO" or assessment == "PORTFOLIO"
        image = (not portfolio and row["Scope"] in scopes
                 and (row["Scope"] != "P" or row["Profile"] in profile_assignments))
        if not image:
            state, reason, review = "UNRESOLVED", ("separate portfolio allocation required" if portfolio
                                                  else "separate scope or profile allocation required"), None
        elif assessment and assessment not in {"CONFIGURATION", "ALL_PROFILES"} and assessment not in selected_qualifiers:
            state, reason, review = "UNRESOLVED", "assessment scope not allocated by this manifest", None
        else:
            state, reason, review = status_for(condition)
        record = {"requirement_id": row["ID"], "scope": row["Scope"], "profile": row["Profile"],
                  "owner": row["Owner"], "condition": condition,
                  "assessment_scope": assessment or "ASSIGNED_SCOPE",
                  "allocation": "PORTFOLIO" if portfolio else "IMAGE" if image else "OTHER_SCOPE",
                  "status": state, "reason": reason}
        if review is not None:
            record["absence_review"] = review
        rows.append(record)
    counts = {state: sum(row["status"] == state for row in rows)
              for state in ("APPLICABLE", "NOT_APPLICABLE", "UNRESOLVED")}
    unresolved_image = sum(row["allocation"] == "IMAGE" and row["status"] == "UNRESOLVED" for row in rows)
    result = {"schema": "zarc.applicability-report/1", "ruleset": RULESET,
              "configuration": manifest["configuration"], "manifest_sha256": sha256_object(manifest),
              "requirements_sha256": expected_requirements_sha256,
              "vocabulary_sha256": expected_vocabulary_sha256, "selected_features": sorted(selected),
              "dependency_blockers": blockers, "counts": counts, "rows": rows,
              "unresolved_image_count": unresolved_image,
              "candidate_image_result": "HOLD" if blockers or unresolved_image else "REVIEW_REQUIRED",
              "authority": "CALLER_DECLARED_NOT_AUTHENTICATED",
              "clause_applicability": "SEPARATE_REVIEW_REQUIRED",
              "acceptance": "NOT RUN"}
    result["report_sha256"] = sha256_object(result)
    return result
