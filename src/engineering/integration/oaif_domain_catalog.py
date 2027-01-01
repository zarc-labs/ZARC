# SPDX-License-Identifier: Apache-2.0
"""Portable, static engineering domain catalog declarations and numerical witnesses."""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from .oaif_native import ContractValueError, canonical_artifact_bytes
from .oaif_semantics import admit_semantic_library, _acyclic, _ratio
from .oaif_value_document import _values

TABLES=("records","transforms","nodes","connections","joints","resources","allocations",
        "models","mappings","transformTrials","exchangeTrials")


def _fail(code):
    raise ContractValueError(code,"Domain catalog declaration refused")


def _table(items,code):
    result={item["id"]:item for item in items}
    if len(result)!=len(items):
        _fail(code)
    return result


def _lookup(table,key,code):
    if key not in table:
        _fail(code)
    return table[key]


def _mem(value):
    count=int(value)
    if not 0<count<2**64:
        _fail("DOMAIN_CAPACITY")
    return count


def _rational(value):
    return Fraction(*_ratio(value,False))


def admit_domain_catalog(document,schemas):
    """Admit static declarations; no execution, control or external mapping implied."""
    from jsonschema import Draft202012Validator
    from referencing import Registry, Resource
    registry=Registry().with_resources((s["$id"],Resource.from_contents(s)) for s in schemas.values())
    if not Draft202012Validator(schemas["domain-catalog"],registry=registry).is_valid(document):
        return "SCHEMA"
    try:
        libraries=_table(document["libraries"],"DOMAIN_LIBRARY_ID")
        identities={(item["document"]["library"],item["document"]["version"]) for item in libraries.values()}
        if len(identities)!=len(libraries):
            _fail("DOMAIN_LIBRARY_ID")
        libtables={}
        for alias,item in libraries.items():
            library=item["document"]
            outcome=admit_semantic_library(library,schemas["semantic-library"])
            if outcome!="ADMIT":
                return outcome
            if sha256(canonical_artifact_bytes(library)).hexdigest()!=item["digest"]:
                _fail("DOMAIN_LIBRARY_DIGEST")
            libtables[alias]={name:{entry["id"]:entry for entry in library[name]}
                              for name in ("types","frames","units")}
        tables={name:_table(document.get(name,[]),"DOMAIN_DUPLICATE") for name in TABLES}
        def resolve(ref,kind):
            return _lookup(_lookup(libtables,ref["library"],"DOMAIN_REFERENCE")[kind],ref["member"],"DOMAIN_REFERENCE")
        def value(ref,item):
            resolve(ref,"types")
            _values("@"+ref["member"],item,libtables[ref["library"]]["types"],set())
        for record in tables["records"].values():
            fields=_table(record["fields"],"DOMAIN_RECORD")
            if set(record["value"])!=set(fields):
                _fail("DOMAIN_RECORD")
            for key,field in fields.items():
                value(field["type"],record["value"][key])
        transform_data={}
        for transform in tables["transforms"].values():
            a,b,u=resolve(transform["from"],"frames"),resolve(transform["to"],"frames"),resolve(transform["unit"],"units")
            n=len(a["axes"])
            if (transform["from"]==transform["to"] or n!=len(b["axes"]) or
                len(transform["axisMap"])!=n or sorted(abs(x) for x in transform["axisMap"])!=list(range(1,n+1)) or
                len(transform["translation"])!=n or u["dimension"]!=[1,0,0,0,0,0,0] or
                _rational(u["scale"])!=1 or _rational(u["offset"])!=0):
                _fail("DOMAIN_TRANSFORM")
            transform_data[transform["id"]]=(transform["axisMap"],[_rational(x) for x in transform["translation"]])
        nodes=tables["nodes"]
        for connection in tables["connections"].values():
            a,b=connection["from"],connection["to"]
            for ep in (a,b):
                node=_lookup(nodes,ep["node"],"DOMAIN_TOPOLOGY")
                if ep["port"] not in node["ports"]:
                    _fail("DOMAIN_TOPOLOGY")
            if a["node"]==b["node"]:
                _fail("DOMAIN_TOPOLOGY")
        graph={key:set() for key in nodes}
        children=set()
        for joint in tables["joints"].values():
            a,b=joint["parent"],joint["child"]
            if a not in nodes or b not in nodes or a==b or b in children:
                _fail("DOMAIN_JOINT")
            children.add(b)
            graph[a].add(b)
        _acyclic(graph,"DOMAIN_JOINT")
        capacities={}
        for key,r in tables["resources"].items():
            if _lookup(nodes,r["node"],"DOMAIN_RESOURCE")["kind"]!="compute":
                _fail("DOMAIN_RESOURCE")
            capacities[key]=(r["slots"],_mem(r["memoryBytes"]))
        slots,memory=Counter(),Counter()
        for a in tables["allocations"].values():
            key=a["resource"]
            limit_slots,limit_memory=_lookup(capacities,key,"DOMAIN_RESOURCE")
            slots[key]+=a["slots"]; memory[key]+=_mem(a["memoryBytes"])
            if slots[key]>limit_slots or memory[key]>limit_memory:
                _fail("DOMAIN_CAPACITY")
        for model in tables["models"].values():
            resolve(model["input"],"types"); resolve(model["output"],"types")
            if model["state"]=="evaluated" and "evidence" not in model:
                _fail("DOMAIN_MODEL")
        for mapping in tables["mappings"].values():
            resolve(mapping["source"],"types")
        for trial in tables["transformTrials"].values():
            axis,translation=_lookup(transform_data,trial["transform"],"DOMAIN_TRANSFORM_TRIAL")
            if len(trial["input"])!=len(axis) or len(trial["output"])!=len(axis):
                _fail("DOMAIN_TRANSFORM_TRIAL")
            source=[_rational(x) for x in trial["input"]]
            target=[_rational(x) for x in trial["output"]]
            result=[(1 if index>0 else -1)*source[abs(index)-1]+offset for index,offset in zip(axis,translation)]
            if result!=target:
                _fail("DOMAIN_TRANSFORM_RESULT")
        for trial in tables["exchangeTrials"].values():
            sref,tref=trial["sourceType"],trial["targetType"]
            source,target=resolve(sref,"types"),resolve(tref,"types")
            if source["kind"]!="record" or target["kind"]!="record":
                _fail("DOMAIN_EXCHANGE_TYPE")
            sf={f["name"]:f for f in source["fields"]}; tf={f["name"]:f for f in target["fields"]}
            pairs=trial["fields"]
            if len(pairs)!=len(sf) or len(pairs)!=len(tf) or {p["source"] for p in pairs}!=set(sf) or {p["target"] for p in pairs}!=set(tf):
                _fail("DOMAIN_EXCHANGE_FIELDS")
            for p in pairs:
                a,b=sf[p["source"]],tf[p["target"]]
                if a["type"]!=b["type"] or a["optional"]!=b["optional"]:
                    _fail("DOMAIN_EXCHANGE_TYPE")
                metadata=("quantity","unit","frame")
                if any(a.get(k)!=b.get(k) for k in metadata):
                    _fail("DOMAIN_EXCHANGE_TYPE")
                if (a["type"].startswith("@") or any(k in a for k in metadata)) and sref["library"]!=tref["library"]:
                    _fail("DOMAIN_EXCHANGE_TYPE")
            value(sref,trial["source"]); value(tref,trial["target"])
            for p in pairs:
                a,b=p["source"],p["target"]
                if (a in trial["source"])!=(b in trial["target"]) or trial["source"].get(a)!=trial["target"].get(b):
                    _fail("DOMAIN_EXCHANGE_VALUE")
        return "ADMIT"
    except ContractValueError as error:
        return error.code
