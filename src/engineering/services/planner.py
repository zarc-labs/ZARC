"""Explicit local provider plans and controlled change scheduling; no shell expansion."""
# SPDX-License-Identifier: MIT
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from engineering.local_exchange.serialization import sha256_object
from engineering.simulation.provider import RenodeArtifactProvider, compare_replays, VARIANTS
from .composition import sort_dependencies, resolve_service_configuration

@dataclass(frozen=True)
class ProviderCapability:
    id:str
    environment:str
    time_model:str
    supported:tuple[str,...]
    limitations:tuple[str,...]

class SimulationProvider(Protocol):
    capability:ProviderCapability
    def execute(self, scenario:str, variant:str, captures:Path)->dict: ...

class RecordedRenodeProvider:
    # Observation/replay only, not a simulator process launcher.
    capability=ProviderCapability("renode-recorded","SIL","device uptime, logical order",
        ("DEMO-LIGHT-001",),("recorded artifacts only","no exact timing replay","no physical equivalence"))
    def execute(self, scenario, variant, captures):
        if scenario not in self.capability.supported or variant not in VARIANTS:
            raise ValueError("provider cannot execute requested scenario")
        provider=RenodeArtifactProvider()
        a,b=[provider.observe(captures/run,variant) for run in ("a","b")]
        return {"source":"recorded native SIL","variant":variant,"first":a,"second":b,
                "replay":compare_replays(a,b),"acceptance":"NOT RUN"}

def create_change_plan(manifest, changes, dependency_graph, mandatory_tests):
    resolved=resolve_service_configuration(manifest)
    if not isinstance(dependency_graph,dict) or len(dependency_graph)>256:
        raise ValueError("invalid dependency graph")
    order=sort_dependencies(dependency_graph)
    if not changes or not set(changes)<=set(order) or not set(mandatory_tests)<=set(order):
        raise ValueError("unknown change or mandatory test")
    affected=set(changes)
    for node in order:
        if affected.intersection(dependency_graph[node]): affected.add(node)
    selected=affected|set(mandatory_tests)
    # All selected tasks also need their prerequisites.
    for node in reversed(order):
        if node in selected: selected.update(dependency_graph[node])
    result={"schema":"zarc.change-plan/1","configuration":resolved,
            "affected":[n for n in order if n in affected],
            "scheduled":[n for n in order if n in selected],
            "reuse_candidates":[n for n in order if n not in selected],
            "old_evidence_disposition":"REVIEW_REQUIRED; no automatic reuse or acceptance",
            "mandatory_tests":sorted(set(mandatory_tests)),"acceptance":"NOT RUN"}
    result["plan_sha256"]=sha256_object(result)
    return result

def observe(provider:SimulationProvider, scenario, variant, captures):
    if scenario not in provider.capability.supported or provider.capability.environment!="SIL":
        raise ValueError("provider capability is not admitted for this fixture")
    return provider.execute(scenario,variant,captures)
