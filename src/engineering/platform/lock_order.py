"""Bounded lock-policy and selected trace reconciliation (ZARC-RT-007)."""
# SPDX-License-Identifier: Apache-2.0

MAX_LOCKS = 64
MAX_EVENTS = 100000
MAX_NS = (1 << 63) - 1


def _positive(value):
    if type(value) is not int or not 1 <= value <= MAX_NS:
        raise ValueError("positive bounded allocation required")
    return value


def _name(value):
    if not isinstance(value, str) or not value or len(value) > 128:
        raise ValueError("invalid identity")
    return value


def check_lock_trace(locks, events):
    """Check selected normalized acquisition/release/wait events.

    Each event uses one declared monotonic nanosecond time base. The
    collector must report actual acquisition and release boundaries, and
    remote/I/O waits, including error paths. This function cannot establish
    completeness or independently measure native priority inversion.
    """
    if not isinstance(locks, list) or not 1 <= len(locks) <= MAX_LOCKS:
        raise ValueError("invalid lock inventory")
    policies, ranks = {}, set()
    for lock in locks:
        if not isinstance(lock, dict) or set(lock) != {
            "id", "rank", "hold_ns", "block_ns", "priority_protocol"
        }:
            raise ValueError("incomplete lock policy")
        identity = _name(lock["id"])
        rank = _positive(lock["rank"])
        hold, block = _positive(lock["hold_ns"]), _positive(lock["block_ns"])
        protocol = lock["priority_protocol"]
        if protocol not in ("inheritance", "ceiling") or identity in policies or rank in ranks:
            raise ValueError("duplicate or unsupported lock allocation")
        policies[identity] = (rank, hold, block)
        ranks.add(rank)
    if not isinstance(events, list) or not 1 <= len(events) <= MAX_EVENTS:
        raise ValueError("invalid bounded trace")
    stacks, pending, owners, issues = {}, {}, {}, []
    stats = {key: {"acquisitions": 0, "max_hold_ns": 0, "max_block_ns": 0}
             for key in policies}
    previous = 0
    for index, event in enumerate(events):
        if not isinstance(event, dict) or set(event) != {"actor", "kind", "lock", "time_ns"}:
            raise ValueError("invalid trace event")
        actor = _name(event["actor"])
        time = event["time_ns"]
        if type(time) is not int or not previous <= time <= MAX_NS:
            raise ValueError("nonmonotonic trace")
        previous = time
        kind, lock = event["kind"], event["lock"]
        stack = stacks.setdefault(actor, [])
        def fail(reason):
            issues.append({"index": index, "actor": actor, "reason": reason})
        if kind in ("remote_wait", "io_wait"):
            if lock is not None:
                raise ValueError("wait event cannot name a lock")
            if stack:
                fail("EXTERNAL_WAIT_WHILE_HELD")
            continue
        if not isinstance(lock, str) or lock not in policies:
            raise ValueError("undeclared lock")
        rank, hold, block = policies[lock]
        if kind == "request":
            if actor in pending or any(item[0] == lock for item in stack):
                fail("NESTED_REQUEST_OR_REENTRY")
                continue
            if stack and rank <= policies[stack[-1][0]][0]:
                fail("LOCK_ORDER")
            pending[actor] = (lock, time)
        elif kind == "acquire":
            if actor not in pending or pending[actor][0] != lock or lock in owners:
                fail("UNMATCHED_OR_COMPETING_ACQUIRE")
                continue
            _, start = pending.pop(actor)
            owners[lock] = actor
            stack.append((lock, time))
            entry = stats[lock]
            entry["acquisitions"] += 1
            entry["max_block_ns"] = max(entry["max_block_ns"], time - start)
            if time - start > block:
                fail("BLOCK_LIMIT")
        elif kind == "release":
            if not stack or stack[-1][0] != lock or owners.get(lock) != actor:
                fail("UNMATCHED_OR_OUT_OF_ORDER_RELEASE")
                continue
            _, start = stack.pop()
            del owners[lock]
            stats[lock]["max_hold_ns"] = max(stats[lock]["max_hold_ns"], time - start)
            if time - start > hold:
                fail("HOLD_LIMIT")
        elif kind == "cancel":
            if actor not in pending or pending[actor][0] != lock:
                fail("UNMATCHED_CANCEL")
                continue
            _, start = pending.pop(actor)
            stats[lock]["max_block_ns"] = max(stats[lock]["max_block_ns"], time - start)
            if time - start > block:
                fail("BLOCK_LIMIT")
        else:
            raise ValueError("unknown event kind")
    if owners or pending:
        issues.append({"index": len(events), "actor": None, "reason": "INCOMPLETE_TRACE"})
    if any(not entry["acquisitions"] for entry in stats.values()):
        issues.append({"index": len(events), "actor": None, "reason": "UNOBSERVED_LOCK"})
    return {"schema": "zarc.lock-trace/1", "locks": stats, "issues": issues,
            "trace_verdict": "REFUSED" if issues else "MATCH",
            "collector_completeness": "NOT ASSESSED", "priority_enforcement": "NOT RUN",
            "physical_timing": "NOT RUN", "acceptance": "NOT RUN"}
