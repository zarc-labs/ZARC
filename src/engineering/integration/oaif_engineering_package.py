# SPDX-License-Identifier: Apache-2.0
"""Portable engineering package admission; no provenance or release authorization."""
from hashlib import sha256
from .oaif_native import ContractValueError, canonical_artifact_bytes
from .oaif_module_set import admit_module_set, matches_schema
from .oaif_semantics import _acyclic


def _fail(code):
    raise ContractValueError(code, "Engineering package declaration refused")


def _table(items, code="EP_DUPLICATE"):
    result = {item["id"]: item for item in items}
    if len(result) != len(items):
        _fail(code)
    return result


def _get(table, key, code):
    if key not in table:
        _fail(code)
    return table[key]


def _identity(item):
    return item["id"], item["version"], item["digest"]


def admit_engineering_package(document, schemas):
    """Check all declared references and content identity, not actual engineering approval."""
    if not matches_schema(document, "engineering-package", schemas):
        return "SCHEMA"
    try:
        if not document["id"].startswith(document["namespace"] + "."):
            _fail("EP_NAMESPACE")
        for passport in document["passports"]:
            if not passport["id"].startswith(passport["organization"] + "."):
                _fail("EP_NAMESPACE")
        artifacts = {}
        pairs = set()
        for artifact in document["artifacts"]:
            key = _identity(artifact)
            if key[:2] in pairs:
                _fail("EP_DUPLICATE")
            pairs.add(key[:2])
            module = artifact["document"]
            if key[:2] != (module["id"], module["version"]):
                _fail("EP_ARTIFACT_IDENTITY")
            if sha256(canonical_artifact_bytes(module)).hexdigest() != artifact["digest"]:
                _fail("EP_DIGEST")
            if admit_module_set(module, schemas) != "ADMIT":
                _fail("EP_MODULE")
            artifacts[key] = artifact

        def resolve(reference):
            return _get(artifacts, _identity(reference), "EP_ARTIFACT_REFERENCE")

        graph = {}
        for key, artifact in artifacts.items():
            dependencies = [_identity(resolve(ref)) for ref in artifact["dependsOn"]]
            if len(set(dependencies)) != len(dependencies):
                _fail("EP_DUPLICATE")
            graph[key] = set(dependencies)
        _acyclic(graph, "EP_DEPENDENCY_CYCLE")
        passports, requirements, assessments, evidence, decisions = (
            _table(document[name]) for name in ("passports", "requirements", "assessments", "evidence", "decisions")
        )
        capabilities = {}
        for pid, passport in passports.items():
            ref = passport["component"]
            module = resolve(ref["artifact"])["document"]
            component = next((c for c in module.get("composition", {}).get("components", [])
                              if (c["id"], c["version"]) == (ref["id"], ref["version"])), None)
            if component is None:
                _fail("EP_COMPONENT")
            ports = {p["id"]: p for p in component["ports"]}
            capabilities[pid] = _table(passport["capabilities"], "EP_CAPABILITY_ID")
            for cap in capabilities[pid].values():
                port = _get(ports, cap["port"], "EP_PORT")
                if port["direction"] != ("out" if cap["direction"] == "provided" else "in"):
                    _fail("EP_DIRECTION")
            for model in passport["models"]:
                resolve(model)
        for requirement in requirements.values():
            subject = requirement["subject"]
            _get(passports, subject, "EP_REQUIREMENT_SUBJECT")
            _get(capabilities[subject], requirement["capability"], "EP_REQUIREMENT_CAPABILITY")
        for assessment in assessments.values():
            requirement = _get(requirements, assessment["requirement"], "EP_ASSESSMENT_REQUIREMENT")
            if assessment["subject"] != requirement["subject"]:
                _fail("EP_ASSESSMENT_SUBJECT")
            passport = passports[assessment["subject"]]
            if assessment["artifact"] != passport["component"]["artifact"]:
                _fail("EP_ASSESSMENT_ARTIFACT")
        for item in evidence.values():
            assessment = _get(assessments, item["assessment"], "EP_EVIDENCE_ASSESSMENT")
            if item["artifact"] != assessment["artifact"]:
                _fail("EP_EVIDENCE_ARTIFACT")
            if item["outcome"] != ("matched" if item["observed"] == assessment["expected"] else "mismatched"):
                _fail("EP_EVIDENCE_OUTCOME")
        for pid, passport in passports.items():
            for eid in passport["evidence"]:
                item = _get(evidence, eid, "EP_PASSPORT_EVIDENCE")
                if assessments[item["assessment"]]["subject"] != pid:
                    _fail("EP_PASSPORT_EVIDENCE")
        for decision in decisions.values():
            assessment = _get(assessments, decision["assessment"], "EP_DECISION_SUBJECT")
            if decision["subject"] != assessment["subject"]:
                _fail("EP_DECISION_SUBJECT")
            item = _get(evidence, decision["evidence"], "EP_DECISION_EVIDENCE")
            if item["assessment"] != decision["assessment"]:
                _fail("EP_DECISION_EVIDENCE")
            if decision["outcome"] == "accepted" and not (
                decision["basis"] == "recorded-review" and item["provenance"]["basis"] == "measured"
                and assessment["expected"] == item["observed"] == "satisfied"
                and item["outcome"] == "matched"
            ):
                _fail("EP_DECISION_ACCEPTANCE")
        return "ADMIT"
    except ContractValueError as error:
        return error.code
