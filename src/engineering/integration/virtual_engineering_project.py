# SPDX-License-Identifier: Apache-2.0
"""Offline virtual engineering project and experiment exchange (not an OAIF format).

Platform entries are descriptions, never executable configuration. Measurement
payloads retain the frozen OAIF admission and comparison semantics. Imported
provenance is a declaration, not independently authenticated execution evidence.
"""
from __future__ import annotations

from copy import deepcopy
import json
import re

from ..local_exchange.serialization import canonical_bytes, duplicate_key_rejector, sha256_object
from .oaif_native import rational_value
from .oaif_measurement_document import (
    import_measurement_document, export_measurement_document,
)
from .oaif_measurement_comparison import compare_cross_document_series
from .virtual_engineering_technology import platform_technology_labels

PROJECT = "zarc.virtual-engineering-project/1"
EXPERIMENT = "zarc.virtual-engineering-experiment/1"
OAIF_EDITION = "7.0.0"
# Keep legacy spellings and values byte-compatible. Additional names are
# declarations only and never establish provider availability or execution.
PLATFORMS = tuple(dict.fromkeys(("AAOS", "Linux", "Zephyr", "QEMU", "Renode", "FMI",
                                "AUTOSAR", "ASAM", "custom", "Ubuntu", "Debian", "ThreadX", "Xen",
                                *platform_technology_labels())))
MODES = ("synthetic", "modeled", "replayed", "reported-host", "reported-emulator")
MAX_BYTES = 16_000_000


class ProjectError(ValueError):
    """Invalid or incompatible offline engineering record."""


def _require(condition, message):
    if not condition:
        raise ProjectError(message)


def _fields(value, names, context):
    _require(type(value) is dict and set(value) == set(names.split()), context + ": fields")


def _label(value, context):
    _require(type(value) is str and 0 < len(value) <= 256 and value == value.strip(), context)


def _id(value, context):
    _require(type(value) is str and re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,127}", value), context)


def _index(rows, context):
    _require(type(rows) is list and len(rows) <= 4096, context + ": list")
    result = {}
    for row in rows:
        _require(type(row) is dict, context + ": object")
        identifier = row.get("id")
        _id(identifier, context + ": id")
        _require(identifier not in result, context + ": duplicate id")
        result[identifier] = row
    return result


def _refs(values, index, context):
    _require(type(values) is list and all(type(v) is str and v in index for v in values), context)
    _require(len(values) == len(set(values)), context + ": repeated reference")


def _header(record, format_name):
    _require(record["format"] == format_name, "unsupported record version")
    _require(record["oaifEdition"] == OAIF_EDITION, "unsupported OAIF edition")


def _revision(value):
    _require(type(value) is str and re.fullmatch(r"[0-9a-f]{40}", value), "source revision")


def _size(record):
    try:
        _require(len(canonical_bytes(record)) <= MAX_BYTES, "record too large")
    except (ValueError, TypeError, RecursionError, UnicodeError) as exc:
        raise ProjectError("record not representable as JSON") from exc


def validate_project(record):
    """Admit an authored project with explicit platform, variant and scenario references."""
    _fields(record, "format oaifEdition id name sourceRevision providers components relationships parameters variants scenarios", "project")
    _header(record, PROJECT)
    _id(record["id"], "project id")
    _label(record["name"], "project name")
    _revision(record["sourceRevision"])
    providers = _index(record["providers"], "providers")
    for p in providers.values():
        _fields(p, "id technology version artifactFormats fidelity timingSemantics limitations", "provider")
        _require(p["technology"] in PLATFORMS, "unsupported technology label")
        for field in ("version", "fidelity", "timingSemantics"):
            _label(p[field], "provider " + field)
        for field in ("artifactFormats", "limitations"):
            _require(type(p[field]) is list and len(p[field]) <= 64, "provider " + field)
            for entry in p[field]:
                _label(entry, "provider " + field)
            _require(len(set(p[field])) == len(p[field]), "duplicate provider " + field)
        _require(bool(p["limitations"]), "provider limitations required")
    components = _index(record["components"], "components")
    for c in components.values():
        _fields(c, "id name version provider", "component")
        _label(c["name"], "component name")
        _label(c["version"], "component version")
        _refs([c["provider"]], providers, "component provider")
    for rel in _index(record["relationships"], "relationships").values():
        _fields(rel, "id source target description", "relationship")
        _refs([rel["source"], rel["target"]], components, "relationship endpoints")
        _label(rel["description"], "relationship description")
    parameters = _index(record["parameters"], "parameters")
    for p in parameters.values():
        _fields(p, "id unit default", "parameter")
        _label(p["unit"], "parameter unit label")
        rational_value(p["default"])
    variants = _index(record["variants"], "variants")
    for v in variants.values():
        _fields(v, "id components overrides", "variant")
        _refs(v["components"], components, "variant components")
        _require(type(v["overrides"]) is dict and set(v["overrides"]) <= parameters.keys(), "variant overrides")
        for value in v["overrides"].values():
            rational_value(value)
    for s in _index(record["scenarios"], "scenarios").values():
        _fields(s, "id name variant description seed", "scenario")
        _label(s["name"], "scenario name")
        _label(s["description"], "scenario description")
        _refs([s["variant"]], variants, "scenario variant")
        _require(type(s["seed"]) is int and 0 <= s["seed"] <= 2**53-1, "scenario seed")
    _size(record)
    return deepcopy(record)


def resolve_scenario(project, scenario_id):
    """Return exact parameter values and selected components, without modifying inputs."""
    project = validate_project(project)
    scenarios = _index(project["scenarios"], "scenarios")
    _refs([scenario_id], scenarios, "scenario selection")
    scenario = scenarios[scenario_id]
    variant = _index(project["variants"], "variants")[scenario["variant"]]
    return {"scenario": deepcopy(scenario), "components": deepcopy(variant["components"]),
            "parameters": [{"id": p["id"], "unit": p["unit"],
                            "value": deepcopy(variant["overrides"].get(p["id"], p["default"]))}
                           for p in project["parameters"]]}


def provider_catalog(project):
    """Publish declared capabilities separately from results and qualification."""
    project = validate_project(project)
    return [{**p, "capabilityState": "declared", "availability": "not-assessed",
             "verifiedArtifactFormats": [], "externalQualification": "NOT RUN"}
            for p in project["providers"]]


def compare_projects(before, after):
    """Describe exact authored changes; never infer that existing evidence transfers."""
    before, after = validate_project(before), validate_project(after)
    _require(before["id"] == after["id"], "different project identities")
    sections = {}
    for section in ("providers", "components", "relationships", "parameters", "variants", "scenarios"):
        left, right = _index(before[section], section), _index(after[section], section)
        sections[section] = {
            "added": sorted(right.keys() - left.keys()),
            "removed": sorted(left.keys() - right.keys()),
            "changed": sorted(k for k in left.keys() & right.keys() if left[k] != right[k]),
            "orderChanged": list(left) != list(right),
        }
    return {"format": "zarc.virtual-engineering-project-comparison/1",
            "beforeDigest": sha256_object(before), "afterDigest": sha256_object(after),
            "nameChanged": before["name"] != after["name"],
            "sourceRevisionChanged": before["sourceRevision"] != after["sourceRevision"],
            "sections": sections, "evidenceApplicability": "NOT ASSESSED"}


def validate_experiment(project, record, schemas):
    """Bind imported results to a project revision, scenario and selected component."""
    project = validate_project(project)
    _fields(record, "format oaifEdition id projectDigest scenario component mode tool toolVersion outcome reason document selection", "experiment")
    _header(record, EXPERIMENT)
    _id(record["id"], "experiment id")
    _require(record["projectDigest"] == sha256_object(project), "project identity mismatch")
    resolved = resolve_scenario(project, record["scenario"])
    _refs([record["component"]], dict.fromkeys(resolved["components"]), "experiment component")
    _require(record["mode"] in MODES, "unknown provenance mode")
    _label(record["tool"], "tool")
    _label(record["toolVersion"], "tool version")
    _require(record["outcome"] in ("complete", "failed", "not-run"), "outcome")
    if record["outcome"] == "complete":
        _require(record["reason"] is None, "complete record reason must be absent")
        doc = import_measurement_document(export_measurement_document(record["document"], schemas), schemas)
        _refs(record["selection"], _index(doc["measurements"], "measurements"), "measurement selection")
        _require(bool(record["selection"]), "empty measurement selection")
    else:
        _label(record["reason"], "incomplete experiment reason")
        _require(record["document"] is None and record["selection"] == [], "incomplete record has results")
    _size(record)
    return deepcopy(record)


def export_project(project):
    return canonical_bytes(validate_project(project))


def _decode(data):
    _require(type(data) is bytes and len(data) <= MAX_BYTES, "invalid exchange bytes")
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=duplicate_key_rejector(
            "duplicate JSON key", guard=_require))
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ProjectError("invalid exchange JSON") from exc


def import_project(data):
    return validate_project(_decode(data))


def export_experiment(project, record, schemas):
    return canonical_bytes(validate_experiment(project, record, schemas))


def import_experiment(project, data, schemas):
    return validate_experiment(project, _decode(data), schemas)


def compare_experiments(project, reference, candidate, mapping, schemas):
    """Use the existing exact OAIF comparison; no implicit equivalence or interpolation."""
    left = validate_experiment(project, reference, schemas)
    right = validate_experiment(project, candidate, schemas)
    _require(left["outcome"] == right["outcome"] == "complete", "incomplete experiment")
    _require(left["id"] != right["id"], "experiment identities must differ")
    comparison = compare_cross_document_series(left["document"], right["document"],
        left["selection"], right["selection"], mapping, schemas)
    return {"format": "zarc.virtual-engineering-comparison/1", "oaifEdition": OAIF_EDITION,
            "projectDigest": left["projectDigest"], "referenceId": left["id"],
            "candidateId": right["id"], "referenceDigest": sha256_object(left),
            "candidateDigest": sha256_object(right), "referenceMode": left["mode"],
            "candidateMode": right["mode"], "referenceScenario": left["scenario"],
            "candidateScenario": right["scenario"], "externalQualification": "NOT RUN",
            "comparison": comparison}
