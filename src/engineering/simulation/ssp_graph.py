"""Bind a selected flat SSP document to a trusted synchronous graph implementation."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from engineering.local_exchange.serialization import sha256_object
from .cosim_master import GraphMaster, SCHEMA, validate_graph
from .interchange import SSP, _archive, _xml, inspect_ssp

# Deliberately refuse parameter bindings, transformations, nested systems,
# system connectors and unknown elements instead of silently ignoring them.
CHILDREN = {
    "SystemStructureDescription": {"System"},
    "System": {"Elements", "Connections"},
    "Elements": {"Component"},
    "Component": {"Connectors"},
    "Connectors": {"Connector"},
    "Connector": set(),
    "Connections": {"Connection"},
    "Connection": set(),
}
ATTRIBUTES = {
    "SystemStructureDescription": {"version", "name"},
    "System": {"name"},
    "Elements": set(),
    "Component": {"name", "source", "type"},
    "Connectors": set(),
    "Connector": {"name", "kind"},
    "Connections": set(),
    "Connection": {"startElement", "startConnector", "endElement", "endConnector"},
}


def _check_subset(node):
    if not node.tag.startswith(SSP):
        raise ValueError("foreign SSP element not admitted")
    tag = node.tag[len(SSP):]
    if tag not in CHILDREN or set(node.attrib) - ATTRIBUTES[tag]:
        raise ValueError("unsupported SSP element or attribute")
    if node.text and node.text.strip():
        raise ValueError("unsupported SSP text content")
    if node.tail and node.tail.strip():
        raise ValueError("unsupported SSP text content")
    if tag == "Component" and node.get("type", "application/x-fmu-sharedlibrary") != "application/x-fmu-sharedlibrary":
        raise ValueError("unsupported component type")
    children = [child.tag[len(SSP):] for child in node]
    if any(not child.tag.startswith(SSP) or name not in CHILDREN[tag] for child, name in zip(node, children)):
        raise ValueError("unsupported SSP child")
    if tag not in ("Elements", "Connectors", "Connections") and len(set(children)) != len(children):
        raise ValueError("duplicate SSP container")
    for child in node:
        _check_subset(child)


def compile_graph(data, step_ms, steps):
    members = _archive(data)
    if "SystemStructure.ssd" not in members:
        raise ValueError("missing SSP system description")
    _check_subset(_xml(members["SystemStructure.ssd"]))
    report = inspect_ssp(data)
    components = {}
    for name, component in report["components"].items():
        model = component["model"]
        if "CoSimulation" not in model["interfaces"]:
            raise ValueError("co-simulation interface required")
        inputs, outputs = {}, {}
        declared = {port for port, var in model["variables"].items() if var["causality"] in ("input", "output")}
        if declared != set(component["connectors"]):
            raise ValueError("all model inputs and outputs must be declared")
        for port, kind in component["connectors"].items():
            variable = model["variables"][port]
            if variable["type"] not in ("Real", "Float64") or not variable["unit"]:
                raise ValueError("explicit units and real scalar ports required")
            (inputs if kind == "input" else outputs)[port] = variable["unit"]
        components[name] = {"model": model["source_sha256"], "inputs": inputs, "outputs": outputs}
    return validate_graph({"schema": SCHEMA, "step_ms": step_ms, "steps": steps,
                           "components": components, "connections": report["connections"]})


def run_ssp_graph(data, step_ms, stimuli, approved_factories):
    """Factories are trusted local equivalents; no FMU bytes are executed here."""
    if type(stimuli) is not list:
        raise ValueError("stimulus list required")
    graph = compile_graph(data, step_ms, len(stimuli))
    required = {component["model"] for component in graph["components"].values()}
    if type(approved_factories) is not dict or set(approved_factories) != required:
        raise ValueError("exact approved model digest inventory required")
    participants = {name: approved_factories[component["model"]]()
                    for name, component in graph["components"].items()}
    master = GraphMaster(graph, participants)
    master.start()
    for inputs in stimuli:
        master.step(inputs)
    record = {"schema": "zarc.ssp-bound-graph/1", "ssp_sha256": inspect_ssp(data)["source_sha256"],
              "graph": graph, "result": master.report(), "binding": "CALLER_APPROVED_LOCAL_MODELS",
              "fmu_binary_execution": "NOT RUN", "acceptance": "NOT RUN"}
    return {"record": record, "record_sha256": sha256_object(record)}
