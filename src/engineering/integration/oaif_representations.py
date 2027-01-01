# SPDX-License-Identifier: Apache-2.0
"""Portable representation classification and explicit finite value trials."""
from .oaif_native import ContractValueError
from .oaif_semantics import admit_semantic_library
from .oaif_value_document import _values

REASONS = {"exact":"exact-value-domain","unsupported":"kind-mismatch",
           "conditional":"restricted-integer-domain","lossy":"explicit-prefix-loss"}
LIMIT = 2**53-1


def _fail(code):
    raise ContractValueError(code,"Representation declaration refused")


def _classification(mapping,t):
    domain,kind = mapping["representation"],t["kind"]
    if ("maxUtf8Bytes" in mapping) != (domain=="utf8-prefix"):
        _fail("BM_PARAMETER")
    if domain=="json-integer-53" and kind in ("enum","flags"):
        symbols=[int(s["value"]) for s in t["symbols"]]
        maximum=max(symbols) if kind=="enum" else sum(symbols)
        return "exact" if maximum<=LIMIT else "conditional"
    if domain=="utf8-prefix" and kind=="boundedText":
        return "exact" if mapping["maxUtf8Bytes"]>=t["maxUtf8Bytes"] else "lossy"
    if (domain=="decimal-integer-text" and kind in ("enum","flags") or
        domain=="utf8-text" and kind=="boundedText" or domain=="octets" and kind=="boundedBytes"):
        return "exact"
    return "unsupported"


def _prefix(value,limit):
    size=0
    chars=[]
    for char in value:
        size+=len(char.encode("utf-8"))
        if size>limit:
            break
        chars.append(char)
    return "".join(chars)


def _same(a,b):
    if type(a) is not type(b):
        return False
    if isinstance(a,list):
        return len(a)==len(b) and all(_same(x,y) for x,y in zip(a,b))
    return a==b


def admit_representations(document,library,schemas):
    from jsonschema import Draft202012Validator
    if not Draft202012Validator(schemas["representations"]).is_valid(document):
        return "SCHEMA"
    outcome=admit_semantic_library(library,schemas["semantic-library"])
    if outcome!="ADMIT":
        return outcome
    try:
        if document["library"]!={"id":library["library"],"version":library["version"]}:
            _fail("BM_LIBRARY")
        types={t["id"]:t for t in library["types"]}
        mappings={m["id"]:m for m in document["mappings"]}
        if len(mappings)!=len(document["mappings"]):
            _fail("BM_ID")
        pairs=set()
        for m in mappings.values():
            if m["type"] not in types:
                _fail("BM_TYPE")
            pair=(m["type"],m["representation"])
            if pair in pairs:
                _fail("BM_PAIR")
            pairs.add(pair)
            actual=_classification(m,types[m["type"]])
            if actual!=m["classification"]:
                _fail("BM_CLASSIFICATION")
            if REASONS[actual]!=m["reason"]:
                _fail("BM_REASON")
        trials=document.get("trials",[])
        if len({t["id"] for t in trials})!=len(trials):
            _fail("BM_TRIAL_ID")
        for trial in trials:
            if trial["mapping"] not in mappings:
                _fail("BM_TRIAL_REFERENCE")
            m=mappings[trial["mapping"]]
            source=trial["input"]
            _values("@"+m["type"],source,types,set())
            refused=m["classification"]=="unsupported"
            output,loss=source,False
            if not refused and m["representation"]=="json-integer-53":
                output=int(source)
                refused=output>LIMIT
            elif not refused and m["representation"]=="utf8-prefix":
                output=_prefix(source,m["maxUtf8Bytes"])
                loss=output!=source
            if trial["outcome"]!=("refused" if refused else "represented"):
                _fail("BM_TRIAL_OUTCOME")
            if not refused:
                if not _same(output,trial["output"]):
                    _fail("BM_TRIAL_OUTPUT")
                if loss!=trial["loss"]:
                    _fail("BM_TRIAL_LOSS")
        return "ADMIT"
    except ContractValueError as error:
        return error.code
