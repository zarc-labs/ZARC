"""Explicit, bounded precedence for selected benign shared-resource intents."""
# SPDX-License-Identifier: Apache-2.0
import re

MAX_REQUESTERS = 64
MAX_TICK = (1 << 63) - 1


def _identity(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", value):
        raise ValueError("invalid identity")
    return value


def _integer(value, low=0, high=MAX_TICK):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("invalid bounded integer")
    return value


def arbitrate(policy, requests, *, now, epoch):
    """Select a desired state, not an actual effect or hardware command.

    The caller supplies authenticated requester identities and the complete
    authorized arbitration window. Priorities are policy-owned, never supplied
    by requests. Equal precedence conflicting intents are refused. No arrival
    order is considered. Request IDs are scoped to this batch and epoch;
    durable replay retention and execution are separate contract obligations.
    """
    now, epoch = _integer(now), _integer(epoch, 1)
    if not isinstance(policy, dict) or set(policy) != {"resource", "minimum", "maximum", "requesters"}:
        raise ValueError("invalid arbitration policy")
    resource = _identity(policy["resource"])
    low = _integer(policy["minimum"], -MAX_TICK)
    high = _integer(policy["maximum"], low)
    requesters = policy["requesters"]
    if not isinstance(requesters, dict) or not 1 <= len(requesters) <= MAX_REQUESTERS:
        raise ValueError("invalid precedence allocation")
    priorities = {_identity(k): _integer(v, 0, 65535) for k,v in requesters.items()}
    if not isinstance(requests, list) or len(requests) > MAX_REQUESTERS:
        raise ValueError("invalid arbitration batch")
    valid, decisions, seen = [], {}, set()
    for row in requests:
        if not isinstance(row, dict) or set(row) != {"principal", "id", "resource", "epoch", "value", "valid_from", "valid_until"}:
            raise ValueError("invalid intent record")
        principal, identity = _identity(row["principal"]), _identity(row["id"])
        key = principal, identity
        if key in seen:
            raise ValueError("duplicate intent identity in arbitration window")
        seen.add(key)
        target = _identity(row["resource"])
        request_epoch = _integer(row["epoch"], 1)
        value = _integer(row["value"], -MAX_TICK)
        start = _integer(row["valid_from"])
        end = _integer(row["valid_until"], start)
        if principal not in priorities or target != resource:
            decisions[key] = "DENIED"
        elif request_epoch != epoch:
            decisions[key] = "STALE_EPOCH"
        elif not start <= now <= end:
            decisions[key] = "OUTSIDE_VALIDITY"
        elif not low <= value <= high:
            decisions[key] = "OUT_OF_RANGE"
        else:
            valid.append((priorities[principal], key, value))
    # A requester must not gain additional authority by submitting multiple
    # eligible requests. Reject ambiguous input rather than selecting the last.
    if len({key[0] for _,key,_ in valid}) != len(valid):
        raise ValueError("multiple eligible intents for a requester")
    selected = None
    status = "NO_ELIGIBLE_INTENT"
    if valid:
        highest = max(priority for priority,_,_ in valid)
        top = [(key,value) for priority,key,value in valid if priority == highest]
        conflict = len({value for _,value in top}) != 1
        status = "CONFLICT" if conflict else "SELECTED"
        if not conflict:
            selected = top[0][1]
        for priority,key,_ in valid:
            decisions[key] = ("CONFLICT" if conflict else "SELECTED") if priority == highest else "LOWER_PRECEDENCE"
    return {"schema": "zarc.intent-arbitration/1", "resource": resource, "epoch": epoch,
            "decision": status, "desired_value": selected, "actual_effect": "UNKNOWN",
            "results": [{"principal": key[0], "id": key[1], "status": decisions[key]}
                        for key in sorted(decisions)], "acceptance": "NOT RUN"}
