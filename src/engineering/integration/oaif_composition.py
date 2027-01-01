# SPDX-License-Identifier: Apache-2.0
"""Static declarative assembly composition; no runtime component execution."""
from collections import Counter
from .oaif_native import ContractValueError
from .oaif_semantics import NUMERIC, admit_semantic_library, _acyclic


def _fail(code):
    raise ContractValueError(code, "Composition declaration refused")


def _table(items, code="CMP_DUPLICATE_ID"):
    result = {item["id"]:item for item in items}
    if len(result) != len(items):
        _fail(code)
    return result


def _lookup(table, identity, code):
    if identity not in table:
        _fail(code)
    return table[identity]


def _bounds(port):
    default = {"minimum":0,"maximum":1 if port["direction"]=="in" else 4096}
    limit = port.get("cardinality",default)
    if limit["minimum"] > limit["maximum"] or port["direction"]=="in" and limit["maximum"]>1:
        _fail("CMP_CARDINALITY")
    return limit["minimum"],limit["maximum"]


def admit_composition(document,library,schemas):
    """Admit an assembly against the explicitly supplied semantic library."""
    from jsonschema import Draft202012Validator
    if not Draft202012Validator(schemas["composition"]).is_valid(document):
        return "SCHEMA"
    outcome = admit_semantic_library(library,schemas["semantic-library"])
    if outcome != "ADMIT":
        return outcome
    try:
        if document["library"] != {"id":library["library"],"version":library["version"]}:
            _fail("CMP_LIBRARY")
        groups,instances,links = (_table(document[name]) for name in ("groups","instances","links"))
        configurations = _table(document.get("configurations",[]))
        viewpoints = _table(document.get("viewpoints",[]))
        components = {(c["id"],c["version"]):c for c in document["components"]}
        if len(components) != len(document["components"]):
            _fail("CMP_DUPLICATE_ID")
        graph = {key:set() for key in groups}
        for key,group in groups.items():
            if "parent" in group:
                _lookup(groups,group["parent"],"CMP_GROUP_REFERENCE")
                graph[key].add(group["parent"])
        _acyclic(graph,"CMP_GROUP_CYCLE")
        units,quantities,frames,types = (
            {item["id"]:item for item in library[name]} for name in ("units","quantities","frames","types")
        )
        component_ports = {}
        for key,c in components.items():
            ports = _table(c["ports"],"CMP_DUPLICATE_PORT")
            component_ports[key] = ports
            for port in ports.values():
                token = port["type"]
                named = _lookup(types,token[1:],"CMP_TYPE") if token.startswith("@") else None
                if ("quantity" in port) != ("unit" in port):
                    _fail("CMP_QUANTITY_PAIR")
                if "quantity" in port:
                    quantity = _lookup(quantities,port["quantity"],"CMP_QUANTITY_REFERENCE")
                    unit = _lookup(units,port["unit"],"CMP_QUANTITY_REFERENCE")
                    if quantity["dimension"] != unit["dimension"]:
                        _fail("CMP_DIMENSION")
                    if token not in NUMERIC and (named is None or named["kind"]!="fixed"):
                        _fail("CMP_QUANTITY_TYPE")
                if "frame" in port:
                    _lookup(frames,port["frame"],"CMP_FRAME")
                _bounds(port)
        instance_ports = {}
        for key,item in instances.items():
            _lookup(groups,item["group"],"CMP_GROUP_REFERENCE")
            instance_ports[key] = _lookup(component_ports,(item["component"],item["version"]),"CMP_COMPONENT_REFERENCE")
        endpoints = {}
        graph = {key:set() for key in instances}
        producers = set()
        for key,link in links.items():
            source,target = link["source"],link["target"]
            a,b = (source["instance"],source["port"]),(target["instance"],target["port"])
            sp = _lookup(_lookup(instance_ports,a[0],"CMP_ENDPOINT"),a[1],"CMP_ENDPOINT")
            tp = _lookup(_lookup(instance_ports,b[0],"CMP_ENDPOINT"),b[1],"CMP_ENDPOINT")
            if sp["direction"]!="out" or tp["direction"]!="in":
                _fail("CMP_DIRECTION")
            if a[0]==b[0]:
                _fail("CMP_SELF_LINK")
            if any(sp.get(field)!=tp.get(field) for field in ("type","quantity","unit","frame")):
                _fail("CMP_LINK_SEMANTICS")
            if b in producers:
                _fail("CMP_MULTIPLE_PRODUCERS")
            producers.add(b)
            graph[a[0]].add(b[0])
            endpoints[key]=(a,b)
        _acyclic(graph,"CMP_LINK_CYCLE")
        def cardinality(selected_instances,selected_links):
            counts=Counter(p for link in selected_links for p in endpoints[link])
            for instance in selected_instances:
                for port_id,port in instance_ports[instance].items():
                    lo,hi=_bounds(port)
                    if not lo<=counts[instance,port_id]<=hi:
                        _fail("CMP_CARDINALITY")
        cardinality(instances,links)
        def selection(item,ref_code,closure_code):
            selected=set(item["instances"])
            selected_links=set(item["links"])
            if not selected<=instances.keys() or not selected_links<=links.keys():
                _fail(ref_code)
            for link in selected_links:
                if any(ep[0] not in selected for ep in endpoints[link]):
                    _fail(closure_code)
            return selected,selected_links
        for item in configurations.values():
            cardinality(*selection(item,"CMP_CONFIGURATION_REFERENCE","CMP_CONFIGURATION_CLOSURE"))
        for item in viewpoints.values():
            if not set(item["groups"])<=groups.keys():
                _fail("CMP_VIEW_REFERENCE")
            selection(item,"CMP_VIEW_REFERENCE","CMP_VIEW_CLOSURE")
        return "ADMIT"
    except ContractValueError as error:
        return error.code
