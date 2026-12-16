"""Deterministic, fail-closed composition of declared candidate service capabilities."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from engineering.local_exchange.serialization import sha256_object

MAX_SERVICES=64
MAX_BUDGET=2**31-1
BUDGETS=("ram_bytes","flash_bytes","cpu_permille")
ENVIRONMENTS={"SIL","SYNTHETIC_HOST"}
def is_valid_identifier(value):
    return isinstance(value,str) and 0<len(value)<=80 and all(c.isascii() and (c.isalnum() or c in "-_.") for c in value)

def is_bounded_integer(value, maximum=MAX_BUDGET):
    return type(value) is int and 0<=value<=maximum

def has_unique_identifiers(values):
    return isinstance(values,list) and all(is_valid_identifier(v) for v in values) and len(values)==len(set(values))

class CompositionRejection(ValueError):
    """Refusal tied to the declared candidate constraint, not product authority."""

    def __init__(self, source_constraint, reason):
        super().__init__(reason)
        self.source_constraint = source_constraint


def validate_exact_fields(obj,keys,source="manifest"):
    if not isinstance(obj,dict) or set(obj)!=set(keys):
        raise CompositionRejection(source, f"unknown or missing configuration keys: {sorted(keys)}")

def sort_dependencies(dependencies):
    for key, values in sorted(dependencies.items()):
        if not set(values)<=set(dependencies) or key in values:
            raise CompositionRejection(f"services.{key}.dependencies", "unresolved or self dependency")
    done=[]
    while len(done)<len(dependencies):
        ready=sorted(k for k,v in dependencies.items() if k not in done and set(v)<=set(done))
        if not ready: raise CompositionRejection("services.dependencies", "cyclic dependency")
        done.extend(ready)
    return done

def resolve_service_configuration(manifest):
    validate_exact_fields(manifest,("schema","target","environment","execution_mode","capabilities","budgets","services"))
    if manifest["schema"]!="zarc.service-composition/1":
        raise CompositionRejection("manifest.schema", "unsupported composition schema")
    if not is_valid_identifier(manifest["target"]):
        raise CompositionRejection("manifest.target", "unadmitted target")
    if not isinstance(manifest["environment"], str) or manifest["environment"] not in ENVIRONMENTS:
        raise CompositionRejection("manifest.environment", "unadmitted environment")
    if manifest["execution_mode"] not in ("native-sil","isolated-host"):
        raise CompositionRejection("manifest.execution_mode", "unsupported execution mode")
    if (manifest["environment"]=="SIL")!=(manifest["execution_mode"]=="native-sil"):
        raise CompositionRejection("manifest.environment/execution_mode", "contradictory environment and mode")
    caps=manifest["capabilities"]
    if not isinstance(caps,dict) or not caps or any(not is_valid_identifier(k) or type(v) is not bool for k,v in caps.items()):
        raise CompositionRejection("manifest.capabilities", "unknown capability predicate")
    budgets=manifest["budgets"]
    validate_exact_fields(budgets,BUDGETS,"manifest.budgets")
    for key in BUDGETS:
        if not is_bounded_integer(budgets[key],1000 if key=="cpu_permille" else MAX_BUDGET):
            raise CompositionRejection(f"manifest.budgets.{key}", "invalid resource budget")
    services=manifest["services"]
    if not isinstance(services,list) or not 1<=len(services)<=MAX_SERVICES:
        raise CompositionRejection("manifest.services", "invalid service inventory")
    by_id={}; resources={}; totals=dict.fromkeys(BUDGETS,0)
    for index, service in enumerate(services):
        validate_exact_fields(service,("id","version","selected","mandatory","requires","dependencies","resources","allocation"),f"manifest.services[{index}]")
        sid=service["id"]
        if not is_valid_identifier(sid) or sid in by_id or not is_valid_identifier(service["version"]):
            raise CompositionRejection(f"manifest.services[{index}].id/version", "duplicate or invalid service identity")
        if type(service["selected"]) is not bool or type(service["mandatory"]) is not bool:
            raise CompositionRejection(f"services.{sid}.selected/mandatory", "invalid selection")
        for key in ("requires","dependencies","resources"):
            if not has_unique_identifiers(service[key]):
                raise CompositionRejection(f"services.{sid}.{key}", "invalid requirement/dependency/resource inventory")
        if not set(service["requires"])<=set(caps):
            raise CompositionRejection(f"services.{sid}.requires/manifest.capabilities", "unknown capability")
        if service["mandatory"] and not service["selected"]:
            raise CompositionRejection(f"services.{sid}.mandatory", "mandatory service omitted")
        allocation=service["allocation"];validate_exact_fields(allocation,BUDGETS,f"services.{sid}.allocation")
        for key in BUDGETS:
            if not is_bounded_integer(allocation[key]):
                raise CompositionRejection(f"services.{sid}.allocation.{key}", "invalid allocation")
        by_id[sid]=service
        if not service["selected"]: continue
        for capability in service["requires"]:
            if not caps[capability]:
                raise CompositionRejection(f"manifest.capabilities.{capability}", "selected capability unavailable")
        for r in service["resources"]:
            if r in resources:
                raise CompositionRejection(f"resources.{r}", f"conflicting resource ownership: {resources[r]} and {sid}")
            resources[r]=sid
        for k in BUDGETS:
            totals[k]+=allocation[k]
            if totals[k]>budgets[k]: raise CompositionRejection(f"manifest.budgets.{k}", f"over budget: {k}")
    selected={k:v for k,v in by_id.items() if v["selected"]}
    if not selected: raise CompositionRejection("manifest.services", "empty composition")
    order=sort_dependencies({k:v["dependencies"] for k,v in selected.items()})
    return {"schema":"zarc.resolved-service-configuration/1","manifest_sha256":sha256_object(manifest),
            "target":manifest["target"],"environment":manifest["environment"],"start_order":order,
            "resources":resources,"totals":totals,"budgets":dict(budgets),
            "selected_versions":{k:v["version"] for k,v in sorted(selected.items())},
            "acceptance":"NOT RUN","measured_schedulability":False}


def review_component_placements(manifest, proposals, *, authorized_components):
    """Evaluate independent service placements against an unchanged candidate baseline.

    The caller declares the allowed component IDs for this target. This is a
    synthetic engineering constraint, not independently authenticated authority.
    Every proposal is evaluated against the same valid manifest; no proposal is
    applied or becomes the baseline for another.
    """
    admitted = deepcopy(manifest)
    baseline = resolve_service_configuration(admitted)
    if not has_unique_identifiers(authorized_components) or len(authorized_components) > MAX_SERVICES:
        raise ValueError("invalid declared component authority")
    if not isinstance(proposals, list) or not 1 <= len(proposals) <= MAX_SERVICES:
        raise ValueError("invalid placement proposal inventory")
    identifiers = [p.get("proposal_id") if isinstance(p, dict) else None for p in proposals]
    if not has_unique_identifiers(identifiers):
        raise ValueError("invalid or duplicate placement proposal identity")
    results = []
    for proposal in proposals:
        entry = {"proposal_id": proposal["proposal_id"], "decision": "REJECTED"}
        try:
            validate_exact_fields(proposal, ("proposal_id", "service"), "proposal")
            service = proposal["service"]
            if not isinstance(service, dict) or not is_valid_identifier(service.get("id")):
                raise CompositionRejection("proposal.service.id", "invalid component identity")
            component = service["id"]
            entry["component_id"] = component
            if component not in authorized_components:
                raise CompositionRejection("declared_authority.component_ids", "component placement outside declared authority")
            if service.get("selected") is not True:
                raise CompositionRejection("proposal.service.selected", "placement must select the proposed component")
            candidate = deepcopy(admitted)
            for index, existing in enumerate(candidate["services"]):
                if existing["id"] == component:
                    if service.get("mandatory") is not existing["mandatory"]:
                        raise CompositionRejection(f"services.{component}.mandatory", "placement cannot change the mandatory policy")
                    candidate["services"][index] = deepcopy(service)
                    break
            else:
                if service.get("mandatory") is not False:
                    raise CompositionRejection("proposal.service.mandatory", "new placement cannot declare a mandatory policy")
                candidate["services"].append(deepcopy(service))
            resolved = resolve_service_configuration(candidate)
        except CompositionRejection as exc:
            entry.update(reason=str(exc), source_constraint=exc.source_constraint)
        else:
            entry.update(decision="VALID_CANDIDATE", resolved_configuration=resolved)
        results.append(entry)
    return {
        "schema": "zarc.component-placement-review/1",
        "target": baseline["target"],
        "admitted_configuration": baseline,
        "declared_authority": "CALLER_SUPPLIED_NOT_AUTHENTICATED",
        "placements": results,
        "deployment_authority": False,
        "acceptance": "NOT RUN",
    }
