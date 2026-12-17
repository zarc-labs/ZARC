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
# Controlled register value sets, fail-closed on the service side as well as in the
# canonical verifier (docs/verify_requirements_5.py). Scope is a single controlled
# applicability code; the SRS separates an applicability condition from its
# assessment scope with a slash, so a prose description of a review is not a Scope.
CONTROLLED_SCOPES = frozenset({"H0", "H1", "D", "LAB", "P", "PORT", "R"})
# Profile is one controlled profile code, a slash-joined compound of distinct codes,
# or one controlled non-profile record label. Adopting another code or label
# requires an explicit edit here, in the register and in the canonical verifier.
PROFILE_CODES = frozenset({
    "P-ACCEL", "P-AAOS", "P-AI", "P-BROKER", "P-CALIBRATION", "P-COMPANION",
    "P-DATA", "P-DIAG", "P-FLEET", "P-HPC", "P-INDUSTRIAL", "P-INTEROP",
    "P-LEGACY", "P-MIGRATION", "P-PLATFORM", "P-POWER", "P-PROVIDER", "P-SAFETY",
    "P-SDV", "P-SECURITY", "P-SMP", "P-TOOLING", "P-UPDATE", "P-VIRTUAL",
    "P-ZBUS", "P-ZONAL",
})
RECORD_PROFILES = frozenset({
    "Core", "Engineering handoff", "Public specification",
    "Standard governance and interoperability",
})
PROGRAMME_AREAS = frozenset({
    "Adoption", "Economics", "Governance", "Manufacturing", "Supplier",
})
PROGRAMME_PROFILES = frozenset(f"Programme / {area}" for area in PROGRAMME_AREAS)
# The controlled register inventory. A row-count change is a register amendment:
# it is recorded in the register manifest and repeated here deliberately.
REGISTER_ROWS = 382
CLAUSE_ROWS = 46
NEED_ROWS = 54
VOCABULARY_ROWS = 132
ACTIVATION_CONDITIONS = 112
SCOPE_QUALIFIERS = 20


def controlled_scope(value):
    """True only for one controlled applicability scope code."""
    return isinstance(value, str) and value in CONTROLLED_SCOPES


def controlled_profile(value):
    """True only for a controlled Profile record: label, code or distinct-code compound."""
    if not isinstance(value, str) or not value:
        return False
    if value in RECORD_PROFILES or value in PROGRAMME_PROFILES:
        return True
    parts = value.split(" / ")
    return all(part in PROFILE_CODES for part in parts) and len(set(parts)) == len(parts)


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
    """Report each of the 382 controlled requirement IDs, not product acceptance.

    Explicit feature facts must originate in the caller's resolved configuration.
    No requirement-ID toggles are accepted. Absence review records and input pins
    are caller declarations, not authenticated owner decisions. Portfolio and
    other non-image obligations are never waived by an image manifest.
    """
    requirements = _read_csv(requirements_csv, expected_requirements_sha256, REQUIREMENT_FIELDS,
                             REGISTER_ROWS)
    vocabulary = _read_csv(vocabulary_csv, expected_vocabulary_sha256, ("Condition", "Meaning", "Kind"),
                           VOCABULARY_ROWS)
    conditions = {r["Condition"]: r["Kind"] for r in vocabulary}
    _require(len(conditions) == VOCABULARY_ROWS, "duplicate vocabulary identity")
    features = {k.removeprefix("SELECTED:") for k, v in conditions.items()
                if v == "activation" and k.startswith("SELECTED:")}
    qualifiers = {k for k, v in conditions.items() if v == "qualifier"}
    _require(len(features) == ACTIVATION_CONDITIONS and len(qualifiers) == SCOPE_QUALIFIERS,
             "unexpected vocabulary kind")
    ids = {row["ID"] for row in requirements}
    _require(len(ids) == REGISTER_ROWS and all(re.fullmatch(r"ZARC-[A-Z0-9-]+", i) for i in ids),
             "invalid requirement identities")
    _require(all(controlled_scope(row["Scope"]) for row in requirements)
             and all(controlled_profile(row["Profile"]) for row in requirements),
             "requirement Scope or Profile is outside the controlled register value sets")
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
    _require(("UART" not in bindings or manifest["topology"] == "companion")
             and ("IPC" not in bindings or manifest["topology"] == "integrated"),
             "binding fact contradicts declared topology")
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


CLAUSE_FIELDS = ("Clause_ID", "Parent_ID", "Scope", "Requirement", "Acceptance")
# Clause scopes that are allocated outside the image manifest. "H1 scope review" was
# prose, not a controlled Scope; the clause carries the controlled code H1.
SEPARATE_CLAUSE_SCOPES = {"D", "H1", "R"}


def resolve_obligation_applicability(requirements_csv, vocabulary_csv, clauses_csv, manifest,
                                     clause_policy, *, expected_requirements_sha256,
                                     expected_vocabulary_sha256, expected_clauses_sha256,
                                     expected_clause_policy_sha256):
    """Reconcile the controlled requirement and independently scoped clause inventory.

    The image manifest remains the only source of image feature selection.
    Separately allocated scope reviews and clause-specific review references are
    necessary to establish the candidate clause disposition. A clause cannot
    independently toggle its parent feature or waive a portfolio obligation.
    Review references are pinned declarations, not authenticated approvals.
    """
    base = resolve_applicability(requirements_csv, vocabulary_csv, manifest,
                                 expected_requirements_sha256=expected_requirements_sha256,
                                 expected_vocabulary_sha256=expected_vocabulary_sha256)
    clauses = _read_csv(clauses_csv, expected_clauses_sha256, CLAUSE_FIELDS, CLAUSE_ROWS)
    parents = {row["requirement_id"]: row for row in base["rows"]}
    ids = set()
    for clause in clauses:
        cid, parent, scope = (clause[k] for k in ("Clause_ID", "Parent_ID", "Scope"))
        _require(controlled_scope(scope), f"clause Scope is not a controlled value: {cid}")
        _require(parent in parents and cid not in ids
                 and re.fullmatch(re.escape(parent) + r"\.[1-9][0-9]*", cid)
                 and scope in SEPARATE_CLAUSE_SCOPES | {"P"}
                 and clause["Requirement"].strip() and clause["Acceptance"].strip(),
                 "invalid or duplicate controlled clause")
        ids.add(cid)
    _require(isinstance(clause_policy, dict)
             and set(clause_policy) == {"schema", "scopes", "reviews"}
             and clause_policy["schema"] == "zarc.clause-scope-policy/1"
             and _pin(expected_clause_policy_sha256)
             and sha256_object(clause_policy) == expected_clause_policy_sha256,
             "clause scope policy identity mismatch")
    scopes, reviews = clause_policy["scopes"], clause_policy["reviews"]
    _require(isinstance(scopes, dict) and set(scopes) <= SEPARATE_CLAUSE_SCOPES
             and isinstance(reviews, dict) and set(reviews) <= ids,
             "unknown separate scope or clause review")
    for scope, allocation in scopes.items():
        _require(isinstance(allocation, dict)
                 and set(allocation) == {"authority", "allocation_sha256"}
                 and isinstance(allocation["authority"], str)
                 and 1 <= len(allocation["authority"].strip()) <= 128
                 and _pin(allocation["allocation_sha256"]),
                 "invalid separate scope allocation")
    clause_rows = []
    for clause in clauses:
        cid, pid, scope = (clause[k] for k in ("Clause_ID", "Parent_ID", "Scope"))
        parent = parents[pid]
        review = reviews.get(cid)
        text_pin = sha256_object(clause)
        state, reason = "UNRESOLVED", "independent clause scope or review missing"
        basis = None
        if scope in SEPARATE_CLAUSE_SCOPES and scope in scopes:
            basis = {"kind": "SEPARATE_SCOPE", "scope": scope, "allocation": scopes[scope]}
        elif scope == "P" and parent["scope"] == "P" and parent["allocation"] == "IMAGE":
            if parent["status"] in ("APPLICABLE", "NOT_APPLICABLE"):
                basis = {"kind": "PARENT_IMAGE_FACT", "scope": scope,
                         "parent_status": parent["status"], "parent_condition": parent["condition"],
                         "manifest_sha256": base["manifest_sha256"],
                         "absence_review": parent.get("absence_review")}
        if review is not None:
            _require(basis is not None and isinstance(review, dict)
                     and set(review) == {"owner", "clause_sha256", "basis_sha256", "review_sha256", "rationale"}
                     and review["owner"] == parent["owner"]
                     and review["clause_sha256"] == text_pin
                     and review["basis_sha256"] == sha256_object(basis)
                     and _pin(review["review_sha256"])
                     and isinstance(review["rationale"], str)
                     and 1 <= len(review["rationale"].strip()) <= 1024,
                     "clause review does not match controlled text, owner and scope facts")
            state = ("NOT_APPLICABLE" if basis["kind"] == "PARENT_IMAGE_FACT"
                     and basis["parent_status"] == "NOT_APPLICABLE" else "APPLICABLE")
            reason = "candidate disposition derived from allocated scope and reviewed clause"
        row = {"clause_id": cid, "parent_id": pid, "scope": scope,
               "owner": parent["owner"], "parent_status": parent["status"],
               "clause_sha256": text_pin, "basis": basis, "status": state,
               "reason": reason, "acceptance": "NOT RUN"}
        if review is not None:
            row["review_sha256"] = review["review_sha256"]
            row["rationale"] = review["rationale"]
        clause_rows.append(row)
    counts = {state: base["counts"][state] + sum(row["status"] == state for row in clause_rows)
              for state in ("APPLICABLE", "NOT_APPLICABLE", "UNRESOLVED")}
    result = {"schema": "zarc.obligation-applicability/1",
              "requirement_report": base, "clauses_sha256": expected_clauses_sha256,
              "clause_policy_sha256": expected_clause_policy_sha256,
              "clause_rows": clause_rows, "counts": counts, "obligation_count": len(parents) + len(clause_rows),
              "candidate_complete": "HOLD" if counts["UNRESOLVED"] or base["dependency_blockers"]
                                    else "REVIEW_REQUIRED",
              "authority": "CALLER_DECLARED_NOT_AUTHENTICATED", "acceptance": "NOT RUN"}
    result["report_sha256"] = sha256_object(result)
    return result
