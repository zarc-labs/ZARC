"""Bound a development result to configuration and externally supplied trust material."""
# SPDX-License-Identifier: MIT
from pathlib import Path
from engineering.local_exchange.serialization import sha256_file,sha256_object,write_json,load_json
from .composition import is_valid_identifier
MAX_ARTIFACT=32*1024*1024

def record(root, *, identity, configuration, observations, source_commit, environment, state):
    if environment not in {"SIL","SYNTHETIC_HOST"} or state not in {"PASS","FAIL","MISSING","INCONCLUSIVE","NOT RUN"}:
        raise ValueError("unsupported result or environment")
    if not isinstance(configuration, dict):
        raise ValueError("invalid configuration")
    if not is_valid_identifier(identity) or len(source_commit)!=40 or any(c not in "0123456789abcdef" for c in source_commit):
        raise ValueError("invalid evidence identity")
    if not isinstance(observations,list) or not 1<=len(observations)<=128 or not all(is_valid_identifier(p) for p in observations) or len(observations)!=len(set(observations)) or "record.json" in observations:
        raise ValueError("invalid artifact inventory")
    if root.is_symlink() or not root.is_dir(): raise ValueError("invalid root")
    artifacts={}
    for rel in observations:
        p=root/rel
        if p.is_symlink() or not p.is_file() or p.stat().st_size>MAX_ARTIFACT:
            raise ValueError("invalid evidence file")
        artifacts[rel]={"sha256":sha256_file(p),"bytes":p.stat().st_size}
    result={"schema":"zarc.verification-record/1","identity":identity,"configuration_sha256":sha256_object(configuration),
            "source_commit":source_commit,"environment":environment,"source_result":state,"artifacts":artifacts,
            "acceptance":"NOT RUN","conformance":"C0"}
    return result

def verify(root, expected_digest):
    if root.is_symlink() or (root/"record.json").is_symlink(): raise ValueError("invalid evidence root")
    p=root/"record.json"
    if sha256_file(p)!=expected_digest: raise ValueError("trusted record digest mismatch")
    data=load_json(p)
    if data.get("schema")!="zarc.verification-record/1" or data.get("acceptance")!="NOT RUN" or data.get("conformance")!="C0" or data.get("environment") not in {"SIL","SYNTHETIC_HOST"}:
        raise ValueError("invalid development scope")
    inventory=data.get("artifacts")
    if not isinstance(inventory,dict) or not 1<=len(inventory)<=128 or not all(is_valid_identifier(k) for k in inventory):
        raise ValueError("invalid artifact inventory")
    if {p.name for p in root.iterdir()}!={"record.json",*inventory}: raise ValueError("undeclared or missing artifact")
    for rel,meta in inventory.items():
        p=root/rel
        if p.is_symlink() or not p.is_file() or p.stat().st_size>MAX_ARTIFACT or p.stat().st_size!=meta["bytes"] or sha256_file(p)!=meta["sha256"]:
            raise ValueError("artifact integrity mismatch")
    return {"integrity":"PASS","source_result":data["source_result"],"acceptance":"NOT RUN","conformance":"C0"}
