# SPDX-License-Identifier: Apache-2.0
"""Admission of finite recorded engineering interaction declarations and histories."""
from .oaif_native import ContractValueError
from .oaif_semantics import admit_semantic_library
from .oaif_value_document import _values

PATTERNS = ("queries","tasks","events","streams","properties","lifecycles")
HISTORIES = {"taskHistories":("tasks","task"),"eventSamples":("events","event"),
             "streamHistories":("streams","stream"),"propertySamples":("properties","property"),
             "lifecycleHistories":("lifecycles","lifecycle"),"queryHistories":("queries","query")}


def _fail(code):
    raise ContractValueError(code,"Interaction declaration refused")


def _table(items,code):
    result={item["id"]:item for item in items}
    if len(result)!=len(items):
        _fail(code)
    return result


def _reach(start,edges):
    seen=set(start)
    pending=list(start)
    while pending:
        for target in edges[pending.pop()]:
            if target not in seen:
                seen.add(target)
                pending.append(target)
    return seen


def _lifecycle(item):
    states=set(item["states"])
    terminal=set(item["terminal"])
    if item["initial"] not in states or not terminal<=states:
        _fail("IQ_LIFECYCLE")
    transitions=_table(item["transitions"],"IQ_LIFECYCLE")
    edges={state:set() for state in states}
    reverse={state:set() for state in states}
    triggers=set()
    for t in transitions.values():
        a,b=t["from"],t["to"]
        key=(a,t["trigger"])
        if a not in states or b not in states or a in terminal or key in triggers:
            _fail("IQ_LIFECYCLE")
        triggers.add(key)
        edges[a].add(b)
        reverse[b].add(a)
    if _reach([item["initial"]],edges)!=states:
        _fail("IQ_LIFECYCLE")
    policy=item.get("terminationPolicy")
    if policy!="mixed" and "nonterminatingStates" in item:
        _fail("IQ_LIFECYCLE")
    if policy=="continuous":
        if terminal or any(not v for v in edges.values()):
            _fail("IQ_LIFECYCLE")
    else:
        if not terminal:
            _fail("IQ_LIFECYCLE")
        trapped=states-_reach(terminal,reverse)
        if policy=="finite" and trapped:
            _fail("IQ_LIFECYCLE")
        if policy=="mixed" and ("nonterminatingStates" not in item or set(item["nonterminatingStates"])!=trapped):
            _fail("IQ_LIFECYCLE")
    return transitions


def _version(value):
    return tuple((len(part),part) for part in value.split("."))


def admit_interactions(document,library,schemas,timing=None):
    """Check finite histories; no interaction or lifecycle is executed."""
    from jsonschema import Draft202012Validator
    if not Draft202012Validator(schemas["interaction"]).is_valid(document):
        return "SCHEMA"
    outcome=admit_semantic_library(library,schemas["semantic-library"])
    if outcome!="ADMIT":
        return outcome
    types={t["id"]:t for t in library["types"]}
    clocks={c["id"] for c in timing["clocks"]} if timing is not None else set()
    def typed(name,value):
        if name not in types:
            _fail("IQ_TYPE")
        _values("@"+name,value,types,clocks)
    try:
        if document["library"]!={"id":library["library"],"version":library["version"]}:
            _fail("IQ_LIBRARY")
        tables={name:_table(document.get(name,[]),"IQ_QUERY_ID" if name=="queries" else "IQ_PATTERN_ID") for name in PATTERNS}
        pattern_ids=set()
        for table in tables.values():
            if pattern_ids & table.keys():
                _fail("IQ_PATTERN_ID")
            pattern_ids.update(table)
        outcomes={}
        for q in tables["queries"].values():
            if q["requestType"] not in types:
                _fail("IQ_TYPE")
            out=_table(q["outcomes"],"IQ_OUTCOME_ID")
            if sorted(o["kind"] for o in out.values())!=["declined","success","unavailable"]:
                _fail("IQ_OUTCOME_KIND")
            for o in out.values():
                if ("payloadType" in o)!=(o["kind"]=="success"):
                    _fail("IQ_PAYLOAD")
                if "payloadType" in o and o["payloadType"] not in types:
                    _fail("IQ_TYPE")
            outcomes[q["id"]]=out
        for category,fields in (("tasks",("requestType","progressType","resultType","errorType")),
                                ("events",("payloadType",)),("streams",("itemType",)),("properties",("valueType",))):
            for item in tables[category].values():
                if any(item[f] not in types for f in fields):
                    _fail("IQ_TYPE")
        transitions={key:_lifecycle(item) for key,item in tables["lifecycles"].items()}
        for stream in tables["streams"].values():
            qos=stream.get("qos")
            if qos and (not 0<int(qos["maxInterSampleNs"])<2**64 or
                        qos["reliability"]=="reliable" and (stream["sequencePolicy"]!="contiguous" or qos["overflow"]!="block")):
                _fail("IQ_QOS")
        history_ids=set()
        for name,(category,field) in HISTORIES.items():
            for h in document.get(name,[]):
                if h["id"] in history_ids:
                    _fail("IQ_HISTORY_ID")
                history_ids.add(h["id"])
                if h[field] not in tables[category]:
                    _fail("IQ_HISTORY_REFERENCE")
                item=tables[category][h[field]]
                if name=="taskHistories":
                    previous=None
                    terminal={"declined","succeeded","failed","cancelled"}
                    for step in h["steps"]:
                        stage=step["stage"]
                        if previous in terminal:
                            _fail("IQ_TERMINAL")
                        if stage not in ({None:{"requested"},"requested":{"accepted","declined"}}
                            .get(previous,{"progress","succeeded","failed","cancelled"})):
                            _fail("IQ_TRANSITION")
                        if stage=="cancelled" and not item["cancellable"]:
                            _fail("IQ_CANCELLATION")
                        field_type={"requested":"requestType","progress":"progressType","succeeded":"resultType","failed":"errorType"}.get(stage)
                        if ("payload" in step)!=(field_type is not None):
                            _fail("IQ_PAYLOAD")
                        if field_type:
                            typed(item[field_type],step["payload"])
                        previous=stage
                    if h["complete"]!=(previous in terminal):
                        _fail("IQ_COMPLETE")
                elif name=="eventSamples":
                    typed(item["payloadType"],h["payload"])
                elif name=="streamHistories":
                    previous=-1
                    elapsed=None
                    qos=item.get("qos")
                    for sample in h["samples"]:
                        n=sample["sequence"]
                        if n<=previous or item["sequencePolicy"]=="contiguous" and n!=previous+1:
                            _fail("IQ_SEQUENCE")
                        if ("elapsedNs" in sample)!=(qos is not None):
                            _fail("IQ_QOS_HISTORY")
                        if qos:
                            now=int(sample["elapsedNs"])
                            if not 0<=now<2**64 or (elapsed is None and now!=0) or (elapsed is not None and not 0<now-elapsed<=int(qos["maxInterSampleNs"])):
                                _fail("IQ_QOS_HISTORY")
                            elapsed=now
                        typed(item["itemType"],sample["payload"])
                        previous=n
                elif name=="propertySamples":
                    if h["observation"]=="accepted-write" and item["access"]!="read-write":
                        _fail("IQ_PROPERTY_WRITE")
                    typed(item["valueType"],h["value"])
                elif name=="lifecycleHistories":
                    state=h["initial"]
                    if state!=item["initial"]:
                        _fail("IQ_LIFECYCLE_HISTORY")
                    for identity in h["transitions"]:
                        transition=transitions[item["id"]].get(identity)
                        if transition is None or transition["from"]!=state:
                            _fail("IQ_LIFECYCLE_HISTORY")
                        state=transition["to"]
                    if h["complete"]!=(state in item["terminal"]):
                        _fail("IQ_LIFECYCLE_HISTORY")
                elif name=="queryHistories":
                    typed(item["requestType"],h["request"])
                    if h["complete"]!=("outcome" in h):
                        _fail("IQ_COMPLETE")
                    if "outcome" not in h:
                        if "payload" in h:
                            _fail("IQ_PAYLOAD")
                    else:
                        selected=outcomes[item["id"]].get(h["outcome"])
                        if selected is None:
                            _fail("IQ_QUERY_OUTCOME")
                        if ("payload" in h)!=(selected["kind"]=="success"):
                            _fail("IQ_PAYLOAD")
                        if "payload" in h:
                            typed(selected["payloadType"],h["payload"])
        providers=_table(document.get("providers",[]),"IQ_OFFER")
        requirements=_table(document.get("requirements",[]),"IQ_REQUIREMENT")
        selections=_table(document.get("selections",[]),"IQ_SELECTION")
        for provider in providers.values():
            seen=set()
            for offer in provider["offers"]:
                key=(offer["pattern"],offer["version"])
                if offer["pattern"] not in pattern_ids or key in seen:
                    _fail("IQ_OFFER")
                seen.add(key)
        for requirement in requirements.values():
            if requirement["pattern"] not in pattern_ids or _version(requirement["minimumVersion"])>_version(requirement["maximumVersion"]):
                _fail("IQ_REQUIREMENT")
        for selection in selections.values():
            r=requirements.get(selection["requirement"])
            if r is None:
                _fail("IQ_SELECTION")
            eligible={(p["id"],o["version"]) for p in providers.values() for o in p["offers"]
                      if o["pattern"]==r["pattern"] and
                      _version(r["minimumVersion"])<=_version(o["version"])<=_version(r["maximumVersion"])
                      and set(r["features"])<=set(o["features"])}
            if selection["outcome"]=="selected":
                if (selection.get("provider"),selection.get("version")) not in eligible:
                    _fail("IQ_SELECTION")
            elif "provider" in selection or "version" in selection or eligible:
                _fail("IQ_SELECTION")
        return "ADMIT"
    except ContractValueError as error:
        return error.code
