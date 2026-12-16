# SPDX-License-Identifier: Apache-2.0
"""Parse native RT-019 observations and refuse incomplete or unmatched evidence.

This gate checks observed threads and explicitly registered callback probes;
usable stack sizes are not complete memory reservations. No acceptance or
observation-completeness claim is made by this gate.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

HEADER = re.compile(r"ZARC-RT019 (startup|steady) count=(\d+) unnamed=([01]) duplicate=([01]) overflow=([01])")
THREAD = re.compile(r"ZARC-RT019 (startup|steady) thread=([a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,47}) priority=(-?\d+) usable_stack=(\d+)")
CALLBACK = re.compile(r"ZARC-RT019 steady timer_isr=([01]) work_thread=([01]) completeness=NOT_ASSESSED")


def parse_observations(log):
    phases = {phase: {"header": None, "threads": {}} for phase in ("startup", "steady")}
    callback = None
    for line in log.splitlines():
        if not line.startswith("ZARC-RT019 "):
            continue
        header = HEADER.fullmatch(line)
        thread = THREAD.fullmatch(line)
        summary = CALLBACK.fullmatch(line)
        if header:
            phase, count, unnamed, duplicate, overflow = header.groups()
            state = phases[phase]
            if state["header"] is not None or not 1 <= int(count) <= 32:
                raise ValueError("duplicate or invalid phase header")
            if any(x != "0" for x in (unnamed, duplicate, overflow)):
                raise ValueError("native inventory reports an incomplete collection")
            state["header"] = int(count)
        elif thread:
            phase, name, priority, stack = thread.groups()
            state = phases[phase]
            if state["header"] is None or name in state["threads"]:
                raise ValueError("thread record without header or duplicate identity")
            if len(state["threads"]) >= state["header"] or not 0 < int(stack) < 2**32:
                raise ValueError("invalid thread count or usable stack size")
            if not -(2**31) <= int(priority) < 2**31:
                raise ValueError("invalid native priority")
            state["threads"][name] = {"priority": int(priority), "usable_stack_bytes": int(stack)}
        elif summary:
            if callback is not None:
                raise ValueError("duplicate callback summary")
            callback = {"timer_isr": summary[1] == "1", "work_thread": summary[2] == "1"}
        else:
            raise ValueError("malformed native inventory evidence line")
    for state in phases.values():
        if state["header"] is None or len(state["threads"]) != state["header"]:
            raise ValueError("missing or truncated phase inventory")
    if callback is None:
        raise ValueError("missing callback evidence")
    return {"startup": phases["startup"]["threads"], "steady": phases["steady"]["threads"], "callbacks": callback}


def reconcile_observed(observed, expected):
    """Use an independently declared thread catalog, never infer it from the log."""
    if not isinstance(expected, dict) or set(expected) != {"threads", "callbacks"}:
        raise ValueError("invalid expected inventory")
    threads = expected["threads"]
    if not isinstance(threads, dict) or not 1 <= len(threads) <= 32:
        raise ValueError("invalid expected thread catalog")
    for name, allocation in threads.items():
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,47}", name):
            raise ValueError("invalid expected thread identity")
        if not isinstance(allocation, dict) or set(allocation) != {"priority", "usable_stack_bytes"}:
            raise ValueError("invalid expected thread allocation")
        if type(allocation["priority"]) is not int or not -(2**31) <= allocation["priority"] < 2**31:
            raise ValueError("invalid expected priority")
        if type(allocation["usable_stack_bytes"]) is not int or not 0 < allocation["usable_stack_bytes"] < 2**32:
            raise ValueError("invalid expected usable stack")
    if expected["callbacks"] != {"timer_isr": True, "work_thread": True} or any(
            type(value) is not bool for value in expected["callbacks"].values()):
        raise ValueError("invalid callback allocation")
    issues = []
    for phase in ("startup", "steady"):
        actual = observed[phase]
        for name in sorted(set(threads) | set(actual)):
            if name not in threads:
                reason = "UNEXPECTED"
            elif name not in actual:
                reason = "MISSING"
            elif threads[name] != actual[name]:
                reason = "ALLOCATION_MISMATCH"
            else:
                continue
            issues.append({"phase": phase, "id": name, "reason": reason})
    if observed["callbacks"] != expected["callbacks"]:
        issues.append({"phase": "steady", "id": "callbacks", "reason": "DOMAIN_MISMATCH"})
    return {"requirement": "ZARC-RT-019", "gate": "HOLD" if issues else "MATCH",
            "observations": observed, "issues": issues, "complete_stack_reservations": "NOT ASSESSED",
            "collector_completeness": "NOT ASSESSED", "acceptance": "NOT RUN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("log", "expected", "elf", "report"):
        parser.add_argument("--" + field, type=Path, required=True)
    args = parser.parse_args()
    log, expected, elf = (p.read_bytes() for p in (args.log, args.expected, args.elf))
    if elf[:4] != b"\x7fELF":
        raise ValueError("actual ELF image required")
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate expected inventory key")
            result[key] = value
        return result
    report = reconcile_observed(parse_observations(log.decode("utf-8")),
                                json.loads(expected, object_pairs_hook=unique))
    report.update({"log_sha256": hashlib.sha256(log).hexdigest(),
                   "expected_sha256": hashlib.sha256(expected).hexdigest(),
                   "build_sha256": hashlib.sha256(elf).hexdigest()})
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0 if report["gate"] == "MATCH" else 1


if __name__ == "__main__":
    raise SystemExit(main())
