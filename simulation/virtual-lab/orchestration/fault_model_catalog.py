"""Static validation for the benign virtual fault model catalog (B07).

The catalog in fault_model_catalog.json allocates approved benign fault cases
across the lifecycle phases named by ZARC-ADOPT-050. This validator checks the
catalog against the fault vocabulary the caller supplies (for example the
FaultType and FaultSeverity names of the candidate host fault framework, which
this module deliberately does not import). Validation is static: it never
injects a fault and never claims any physical fault behaviour.
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import json

SCHEMA = "zarc.vhl-fault-model-catalog/1"
PHASES = ("startup", "normal", "shutdown")
TARGET_CLASSES = ("sensor", "actuator", "bus", "ecu", "power")

REQUIRED_CASE_KEYS = ("case_id", "phase", "fault_type", "target_class",
                      "severity", "model_expectation", "physical_equivalence")


def load_catalog(path):
    """Read the catalog JSON; a missing or unreadable file is a failure."""
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def validate_catalog(catalog, fault_type_names, severity_names):
    """Return every finding for one catalog against the supplied vocabularies.

    An empty list means the catalog is internally consistent and every case is
    a declared benign model-level case. Findings name the case and the exact
    defect; nothing here is a pass certificate for physical behaviour."""
    findings = []
    if catalog.get("schema") != SCHEMA:
        findings.append(f"schema is {catalog.get('schema')!r}, expected {SCHEMA!r}")
    if catalog.get("benign_only") is not True:
        findings.append("catalog must declare benign_only true; hazardous "
                        "exposure cases are out of scope for this track")
    declared_phases = tuple(catalog.get("phases") or ())
    if declared_phases != PHASES:
        findings.append(f"phases {declared_phases!r} must equal {PHASES!r}")
    declared_targets = tuple(catalog.get("target_classes") or ())
    if declared_targets != TARGET_CLASSES:
        findings.append(f"target_classes {declared_targets!r} must equal {TARGET_CLASSES!r}")

    cases = catalog.get("cases")
    if not isinstance(cases, list) or not cases:
        return findings + ["cases must be a non-empty list"]

    seen_ids = set()
    covered_phases = set()
    for case in cases:
        case_id = case.get("case_id", "<missing>")
        missing = [key for key in REQUIRED_CASE_KEYS if key not in case]
        if missing:
            findings.append(f"{case_id}: missing keys {missing}")
            continue
        if case_id in seen_ids:
            findings.append(f"{case_id}: duplicate case_id")
        seen_ids.add(case_id)
        if case["phase"] not in PHASES:
            findings.append(f"{case_id}: unknown phase {case['phase']!r}")
        else:
            covered_phases.add(case["phase"])
        if case["fault_type"] not in fault_type_names:
            findings.append(f"{case_id}: fault_type {case['fault_type']!r} "
                            "is not in the supplied fault vocabulary")
        if case["target_class"] not in TARGET_CLASSES:
            findings.append(f"{case_id}: target_class {case['target_class']!r} "
                            "is not an approved component class")
        if case["severity"] not in severity_names:
            findings.append(f"{case_id}: severity {case['severity']!r} "
                            "is not in the supplied severity vocabulary")
        if not str(case.get("model_expectation", "")).strip():
            findings.append(f"{case_id}: empty model_expectation")
        if case["physical_equivalence"] is not False:
            findings.append(f"{case_id}: physical_equivalence must be false; a "
                            "model fault case can never claim hardware equivalence")

    for phase in PHASES:
        if phase not in covered_phases:
            findings.append(f"phase {phase!r} has no allocated benign case "
                            "(ZARC-ADOPT-050 requires all three lifecycle phases)")
    return findings


def cases_for_phase(catalog, phase):
    """The declared cases allocated to one lifecycle phase, in catalog order."""
    return [case for case in catalog.get("cases", []) if case.get("phase") == phase]