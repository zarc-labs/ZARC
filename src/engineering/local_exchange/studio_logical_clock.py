# SPDX-License-Identifier: Apache-2.0
"""Project acquisition timestamps onto caller-declared logical clock anchors.

Anchors are supplied observations, not proof of native or physical synchronization.
No extrapolation, timestamp substitution or ordering of overlapping intervals.
Unprojected observations retain their identities and a reason; absence is not a
zero-valued timestamp or a synchronized observation.
"""
from fractions import Fraction


def integer(value):
    return type(value) is int and 0 <= value < 2**63


def project(snapshot, anchors):
    if (type(snapshot) is not dict or snapshot.get("schema")!="zarc.studio-run-acquisition/1"
            or snapshot.get("freshness")!="HISTORICAL"
            or type(snapshot.get("sources")) is not dict or not snapshot["sources"]
            or any(type(source) is not str or not source for source in snapshot["sources"])
            or type(snapshot.get("observations")) is not list
            or type(snapshot.get("run_id")) is not str or not snapshot["run_id"]
            or type(anchors) is not dict or set(anchors)!=set(snapshot["sources"])):
        raise ValueError("Completed acquisition and exact source anchors required")
    maps={}
    for source, pair in anchors.items():
        if type(pair) is not list or len(pair)!=2:
            raise ValueError("Two bounded anchor observations required")
        for a in pair:
            if (type(a) is not dict or set(a)!={"source_ns","logical_ns","uncertainty_ns"}
                    or not all(integer(v) for v in a.values())):
                raise ValueError("Invalid clock anchor")
        first,last=pair
        if not (first["source_ns"]<last["source_ns"] and first["logical_ns"]<last["logical_ns"]):
            raise ValueError("Clock anchors must increase")
        maps[source]=(first,last)
    result=[]
    unprojected=[]
    identities=set()
    ordinals=set()
    for row in snapshot["observations"]:
        if (type(row) is not dict
                or not {"source", "sequence", "source_ns", "arrival_ordinal"} <= row.keys()
                or type(row["source"]) is not str or row["source"] not in maps
                or not integer(row["sequence"]) or not integer(row["arrival_ordinal"])):
            raise ValueError("Invalid acquisition observation")
        identity=(row["source"],row["sequence"])
        ordinal=row["arrival_ordinal"]
        if identity in identities or ordinal in ordinals:
            raise ValueError("Duplicate acquisition observation identity or arrival ordinal")
        identities.add(identity)
        ordinals.add(ordinal)
        if row["source_ns"] is None:
            unprojected.append({"source":row["source"],"sequence":row["sequence"],
                                "arrival_ordinal":ordinal,"source_ns":None,
                                "reason":"SOURCE_TIMESTAMP_UNAVAILABLE"})
            continue
        a,b=maps[row["source"]]
        t=row["source_ns"]
        if not integer(t) or not a["source_ns"]<=t<=b["source_ns"]:
            raise ValueError("Observation outside clock anchor coverage")
        weight=Fraction(t-a["source_ns"],b["source_ns"]-a["source_ns"])
        center=(1-weight)*a["logical_ns"]+weight*b["logical_ns"]
        uncertainty=(1-weight)*a["uncertainty_ns"]+weight*b["uncertainty_ns"]
        lo=center-uncertainty
        hi=center+uncertainty
        result.append({"source":row["source"],"sequence":row["sequence"],
                       "arrival_ordinal":row["arrival_ordinal"],
                       "logical_lower_ns":max(0,lo.numerator//lo.denominator),
                       "logical_upper_ns":-(-hi.numerator//hi.denominator)})
    result.sort(key=lambda row:(row["logical_lower_ns"],row["arrival_ordinal"]))
    unprojected.sort(key=lambda row:row["arrival_ordinal"])
    return {"schema":"zarc.studio-logical-clock-projection/1","run_id":snapshot["run_id"],
            "observations":result,"unprojected_observations":unprojected,
            "observation_counts":{"input":len(snapshot["observations"]),
                                  "projected":len(result),"unprojected":len(unprojected)},
            "clock_scope":"CALLER_DECLARED_INTERPOLATION_ONLY",
            "cross_clock_order":"NOT ASSERTED","physical_synchronization":"NOT VERIFIED",
            "acceptance":"NOT RUN"}
