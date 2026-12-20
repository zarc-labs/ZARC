"""Declared allocation of raw camera/radar/LiDAR traffic to isolation-domain MCU budgets (ZARC-ADOPT-023).

A perception stream is admitted only when its traffic class is approved and it
is routed to a named processing path that already carries an allocated budget.
The rate model below is a declared profile contract the platform owner pins, not
a measurement: it exists so an owner can exercise the isolation accounting and
report the workload evidence. Nothing here authenticates a capability
declaration, enforces a bound at runtime, or accepts the obligation.
"""
# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass
import re

from .isolation_budget import IsolationBudget, LIVE, MAX_TICKETS, METRICS, WINDOW

MODALITIES = ("camera", "radar", "lidar")
PROFILES = ("raw", "encoded", "fused")
# Declared per-byte/per-frame charges in the units IsolationBudget admits:
# cpu nanoseconds and heap frames are proportional to the advertised frame rate,
# a source keeps one queue slot per pending frame until its deadline passes.
CHARGE_MODEL = {
    "raw": {"cpu_ns_per_byte": 1, "heap_frames_per_deadline": 1, "queue_items_per_deadline": 1},
    "encoded": {"cpu_ns_per_byte": 3, "heap_frames_per_deadline": 1, "queue_items_per_deadline": 1},
    "fused": {"cpu_ns_per_byte": 5, "heap_frames_per_deadline": 2, "queue_items_per_deadline": 2},
}
ADMITTED = WINDOW + LIVE
REFUSALS = ("UNALLOCATED", "UNKNOWN_CLASS", "UNKNOWN_DOMAIN", "LIMIT", "EXCEEDED", "OVERCOMMITTED",
            "EXHAUSTED", "CONFLICT")
MAX_STREAMS = 128
MAX_PATHS = 64
MAX_BYTES = 16 * 1024 * 1024
MAX_DEADLINE = 65536
MAX_CHARGE_TICKS = 1024
MAX_VALUE = (1 << 63) - 1


def bound(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("numeric allocation bounds")
    return value


def identity(value):
    if type(value) is not str or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", value) is None:
        raise ValueError("allocated identity required")
    return value


def refusal(kind, detail):
    """Report a design refusal: a token from REFUSALS and its sorted offenders."""
    if kind not in REFUSALS:
        raise ValueError("unlisted perception refusal")
    return kind, detail


def _quantities(record, keys):
    if type(record) is not dict or set(record) != set(keys):
        raise ValueError("incomplete resource allocation")
    if any(type(v) is not int or not 0 <= v <= MAX_VALUE for v in record.values()):
        raise ValueError("invalid resource quantity")
    return dict(record)


def _class_key(value):
    if type(value) is not tuple or len(value) != 3:
        raise ValueError("composite traffic class required")
    return tuple(map(identity, value))


@dataclass(frozen=True)
class PerceptionStream:
    modality: str
    source_id: str
    profile: str
    bytes_per_tick: int
    deadline_ticks: int

    def __post_init__(self):
        for value in (self.modality, self.source_id, self.profile):
            identity(value)
        bound(self.bytes_per_tick, 1, MAX_BYTES)
        bound(self.deadline_ticks, 1, MAX_DEADLINE)

    @property
    def key(self):
        return (self.modality, self.source_id, self.profile)

    @property
    def approved(self):
        return self.modality in MODALITIES and self.profile in CHARGE_MODEL

    def demand(self):
        """Return the per-tick isolation charge, or None for an unapproved class."""
        if not self.approved:
            return None
        rate = CHARGE_MODEL[self.profile]
        return {"cpu_ns": self.bytes_per_tick * rate["cpu_ns_per_byte"],
                "heap_bytes": self.bytes_per_tick * self.deadline_ticks * rate["heap_frames_per_deadline"],
                "io_bytes": self.bytes_per_tick,
                "queue_items": self.deadline_ticks * rate["queue_items_per_deadline"]}


def _inventory(streams):
    if type(streams) is not tuple or not 1 <= len(streams) <= MAX_STREAMS:
        raise ValueError("bounded perception inventory required")
    declared = {}
    for stream in streams:
        if type(stream) is not PerceptionStream or stream.key in declared:
            raise ValueError("duplicate or invalid perception stream")
        declared[stream.key] = stream
    return declared


def _allocation(budget):
    if type(budget) is not dict or set(budget) != {"total", "limits", "capabilities"}:
        raise ValueError("incomplete resource allocation")
    total = _quantities(budget["total"], METRICS)
    rows = budget["limits"]
    if type(rows) is not dict or not 1 <= len(rows) <= MAX_PATHS:
        raise ValueError("bounded path budget table required")
    limits = {identity(domain): _quantities(values, METRICS) for domain, values in rows.items()}
    return total, limits


def _routing(domains, declared=None):
    if type(domains) is not tuple or not 1 <= len(domains) <= MAX_PATHS:
        raise ValueError("bounded routing inventory required")
    routes, owner = {}, {}
    for row in domains:
        if type(row) is not dict or set(row) != {"domain", "streams"}:
            raise ValueError("invalid processing path routing")
        domain = identity(row["domain"])
        if domain in routes:
            raise ValueError("duplicate processing path")
        if type(row["streams"]) is not tuple:
            raise ValueError("routed class inventory required")
        routed = []
        for key in row["streams"]:
            key = _class_key(key)
            if key in owner:
                raise ValueError("stream routed to more than one path")
            if declared is not None and key not in declared:
                raise ValueError("undeclared perception class")
            owner[key] = domain
            routed.append(key)
        routes[domain] = tuple(sorted(routed))
    return routes, owner


class PerceptionAllocation:
    """One serialized owner's perception ledger over cooperative isolation-domain budgets.

    No borrowing between reservations: a stream is charged only to the processing
    path that declared it, a refused charge moves nothing in either ledger, and an
    idle path never lends its allocation to a saturated one. IsolationBudget is
    admission accounting, so a passing charge proves only that the declared rates
    fit the allocated budget; the native provider named by the capability
    declaration still has to enforce CPU, memory and I/O access.
    """

    def __init__(self, workload, streams, domains, budget):
        identity(workload)
        self.workload = workload
        self._streams = _inventory(streams)
        total, limits = _allocation(budget)
        self._routes, self._owner = _routing(domains, self._streams)
        unknown = [domain for domain in self._routes if domain not in limits]
        if unknown:
            raise ValueError("unknown isolation domain")
        self._limits = limits
        self._budget = IsolationBudget(total, [{"domain": domain, "limits": limits[domain]}
                                               for domain in sorted(limits)], budget["capabilities"])
        self._leases = []
        self._ticks = 0

    def paths(self):
        return tuple(sorted(self._routes))

    def streams(self, domain):
        domain = identity(domain)
        return tuple(self._routes.get(domain, ()))

    def demand(self, ticks=1):
        """Aggregate the declared stream rates of every routed path over `ticks`."""
        bound(ticks, 1, MAX_CHARGE_TICKS)
        plan = {domain: dict.fromkeys(ADMITTED, 0) for domain, keys in self._routes.items() if keys}
        for domain, totals in plan.items():
            for key in self._routes[domain]:
                charge = self._streams[key].demand()
                if charge is None:
                    raise ValueError("unapproved perception class")
                for metric, value in charge.items():
                    totals[metric] += value * ticks
        return plan

    def state(self):
        """Detached isolation view of the current window, keyed by domain."""
        report = self._budget.report()
        return report, {row["id"]: row for row in report["domains"]}

    def charge(self, ticks=1):
        """Reserve `ticks` service ticks of perception demand across every routed path.

        Every path is measured before the first reservation, so an over-budget
        demand is refused as a whole: no path is charged and no lease is taken.
        """
        plan = self.demand(ticks)
        report, rows = self.state()
        blockers = []
        for domain, values in plan.items():
            allocated, used = rows[domain]["limits"], rows[domain]["reserved_or_charged"]
            blockers.extend((domain, metric) for metric, value in values.items()
                            if value > allocated[metric] - used[metric])
        if blockers:
            return refusal("LIMIT", tuple(sorted(blockers)))
        leased = sum(1 for values in plan.values() if values["heap_bytes"] or values["queue_items"])
        if report["active_leases"] + leased > MAX_TICKETS:
            return refusal("EXHAUSTED", tuple(sorted(domain for domain, values in plan.items()
                                                    if values["heap_bytes"] or values["queue_items"])))
        taken = []
        for domain in sorted(plan):
            status, ticket = self._budget.reserve(domain, plan[domain])
            if status != "OK":
                # Unreachable while this ledger is the only writer: the headroom
                # check above is the same arithmetic. A broken invariant is
                # reported as a conflict, never as a budget verdict.
                return refusal("CONFLICT", (domain, status))
            if ticket is not None:
                taken.append((domain, ticket))
        self._leases.extend(taken)
        self._ticks += ticks
        return "OK", len(taken)

    def next_window(self, generation):
        """Advance the shared accounting window and retire this ledger's frame leases."""
        status = self._budget.next_window(generation)
        if status != "OK":
            return refusal("CONFLICT", None)
        outcomes = tuple(self._budget.release(domain, ticket) for domain, ticket in sorted(self._leases))
        self._leases = []
        if any(outcome != "OK" for outcome in outcomes):
            return refusal("CONFLICT", outcomes)
        return "OK", len(outcomes)

    def verify(self):
        """Adjudicate the allocation claim: fits the path budgets, or names the offenders.

        Offenders are (domain, metric) pairs where one service tick of the routed
        perception demand exceeds the allocated budget. The verdict is a token; a
        passing check is not acceptance and not runtime enforcement.
        """
        plan = self.demand()
        offenders = tuple(sorted((domain, metric) for domain, values in plan.items()
                                 for metric, value in values.items()
                                 if value > self._limits[domain][metric]))
        if offenders:
            return refusal("EXCEEDED", offenders)
        return "OK", self.report()

    def budget_report(self):
        return self._budget.report()

    def report(self):
        report, rows = self.state()
        plan = self.demand()
        idle = dict.fromkeys(ADMITTED, 0)
        by_modality = dict.fromkeys(MODALITIES, 0)
        by_profile = dict.fromkeys(PROFILES, 0)
        for stream in self._streams.values():
            if stream.modality in by_modality:
                by_modality[stream.modality] += 1
            if stream.profile in by_profile:
                by_profile[stream.profile] += 1
        routed = set(self._owner)
        domains = []
        for domain in sorted(self._limits):
            allocated, used = self._limits[domain], rows[domain]["reserved_or_charged"]
            planned = dict(plan.get(domain, idle))
            domains.append({"id": domain, "allocated": dict(allocated), "planned_per_tick": planned,
                            "charged": {metric: used[metric] for metric in ADMITTED},
                            "peak": {metric: rows[domain]["peak_reserved_or_observed"][metric]
                                     for metric in ADMITTED},
                            "headroom": {metric: allocated[metric] - used[metric] for metric in ADMITTED},
                            "saturated": [metric for metric in ADMITTED
                                          if allocated[metric] and allocated[metric] == used[metric]],
                            "exceeds_allocation": sorted(metric for metric in planned
                                                         if planned[metric] > allocated[metric]),
                            "streams": list(self._routes.get(domain, ()))})
        return {"schema": "zarc.perception-allocation/1", "workload": self.workload,
                "window": report["window"], "service_ticks": self._ticks,
                "modalities": MODALITIES, "by_modality": by_modality, "by_profile": by_profile,
                "unrouted": sorted(set(self._streams) - routed),
                "streams": [{"key": key, "path": self._owner[key], "bytes_per_tick": stream.bytes_per_tick,
                             "deadline_ticks": stream.deadline_ticks, "charge": stream.demand()}
                            for key, stream in sorted(self._streams.items()) if key in self._owner],
                "domains": domains,
                "totals": {"streams": len(self._streams), "paths": len(self._limits), "routed": len(routed),
                           **{metric: sum(values[metric] for values in plan.values()) for metric in ADMITTED}},
                "active_leases": len(self._leases),
                "native_enforcement": "NOT ASSESSED", "acceptance": "NOT RUN"}


def allocate(streams, domains, budget, *, workload):
    """Admit an allocation table, or report the blocking design refusal as a token.

    Checks run in a fixed order so an owner always sees the first blocking
    condition: UNKNOWN_CLASS for a traffic class that is not an approved sensor
    modality and profile, or that no declared stream carries; UNKNOWN_DOMAIN for a
    routed path with no allocated budget; UNALLOCATED for raw traffic no path
    carries, which is what keeps it off an unallocated core; OVERCOMMITTED for a
    path table whose allocation exceeds the declared MCU envelope. Whether the
    perception rates fit inside those path budgets is a separate claim: verify()
    adjudicates it and charge() exercises it, so admission here never implies
    acceptance. Malformed input is a contract violation and raises ValueError,
    exactly as PerceptionAllocation does.
    """
    identity(workload)
    declared = _inventory(streams)
    total, limits = _allocation(budget)
    routes, owner = _routing(domains)
    classes = tuple(sorted({key for key in owner if key not in declared}
                           | {key for key, stream in declared.items() if not stream.approved}))
    if classes:
        return refusal("UNKNOWN_CLASS", classes)
    paths = tuple(sorted(domain for domain in routes if domain not in limits))
    if paths:
        return refusal("UNKNOWN_DOMAIN", paths)
    unallocated = tuple(sorted(set(declared) - set(owner)))
    if unallocated:
        return refusal("UNALLOCATED", unallocated)
    oversubscribed = tuple(sorted(metric for metric in METRICS
                                  if sum(row[metric] for row in limits.values()) > total[metric]))
    if oversubscribed:
        return refusal("OVERCOMMITTED", oversubscribed)
    return "OK", PerceptionAllocation(workload, streams, domains, budget)


# --- Approved supervision/control contract limb (second ZARC-ADOPT-023 obligation) ---
#
# Allocating traffic to processing paths bounds the budget; this layer bounds the
# integration: a perception consumer may only receive perception output under an
# approved supervision/control contract that names the consumer, the permitted
# mode and the exact traffic classes in scope. The contract reference is a
# declaration an owner pins, not an authenticated approval, and nothing here
# enforces a bound at runtime.
CONTRACT_SCHEMA = "zarc.perception-supervision-contract/1"
INTEGRATION_SCHEMA = "zarc.perception-integration/1"
CONTRACT_MODES = ("SUPERVISION", "CONTROL")
CONTRACT_REFUSALS = ("CONTRACT_ABSENT", "CONSUMER_MISMATCH", "MODE_EXCEEDED",
                     "SCOPE_EXCEEDED", "APPROVAL_UNBOUND")
MAX_CONTRACTS = 64
MAX_SCOPE = 256
MAX_INTEGRATIONS = MAX_STREAMS


@dataclass(frozen=True)
class PerceptionContract:
    """One approved supervision/control contract over named perception classes."""

    contract_id: str
    consumer: str
    mode: str
    scope: tuple
    approval_record: str
    approval_sha256: str

    def __post_init__(self):
        identity(self.contract_id)
        identity(self.consumer)
        if self.mode not in CONTRACT_MODES:
            raise ValueError("contract mode must be supervision or control")
        if type(self.scope) is not tuple or not 1 <= len(self.scope) <= MAX_SCOPE:
            raise ValueError("bounded contract scope required")
        for key in self.scope:
            if type(key) is not tuple or len(key) != 3:
                raise ValueError("scope entries are traffic classes")
            modality, source_id, profile = key
            if modality not in MODALITIES or profile not in CHARGE_MODEL:
                raise ValueError("scope carries unapproved perception classes")
            identity(source_id)
        if len(set(self.scope)) != len(self.scope):
            raise ValueError("duplicate contract scope entry")
        identity(self.approval_record)
        if type(self.approval_sha256) is not str or re.fullmatch(r"[0-9a-f]{64}",
                                                                 self.approval_sha256) is None:
            raise ValueError("contract approval must cite a pinned record digest")


def contract_refusal(kind, detail):
    """Report a contract refusal: a CONTRACT_REFUSALS token and its offenders."""
    if kind not in CONTRACT_REFUSALS:
        raise ValueError("unlisted contract refusal")
    return kind, detail


def admit_integration(contracts, request):
    """Admit one perception integration under an approved contract, or refuse it.

    `contracts` is a bounded tuple of PerceptionContract; `request` names the
    consumer, the traffic class and the mode the consumer asks for. A request is
    admitted only when exactly one contract covers the consumer, the requested
    mode does not exceed the contract mode (a supervision contract never feeds
    control), the class sits inside the contract scope and the contract cites a
    pinned approval record. The admission is a declaration-level verdict: it
    grants no runtime enforcement, authenticates no approver and accepts nothing.
    """
    if type(contracts) is not tuple or not 1 <= len(contracts) <= MAX_CONTRACTS:
        raise ValueError("bounded contract inventory required")
    for contract in contracts:
        if type(contract) is not PerceptionContract:
            raise ValueError("invalid perception contract")
    if type(request) is not dict or set(request) != {"consumer", "class", "mode"}:
        raise ValueError("invalid integration request")
    consumer = identity(request["consumer"])
    mode = request["mode"]
    if mode not in CONTRACT_MODES:
        raise ValueError("integration mode must be supervision or control")
    key = _class_key(request["class"])
    modality, source_id, profile = key
    if modality not in MODALITIES or profile not in CHARGE_MODEL:
        return contract_refusal("SCOPE_EXCEEDED", (key,))
    covering = [c for c in contracts if c.consumer == consumer]
    if not covering:
        return contract_refusal("CONTRACT_ABSENT", (consumer,))
    if len(covering) > 1:
        # Ambiguous authority is never resolved by picking one contract.
        return contract_refusal("CONSUMER_MISMATCH", tuple(sorted(c.contract_id for c in covering)))
    contract = covering[0]
    if mode == "CONTROL" and contract.mode != "CONTROL":
        return contract_refusal("MODE_EXCEEDED", (contract.contract_id, contract.mode))
    if key not in contract.scope:
        return contract_refusal("SCOPE_EXCEEDED", (key,))
    return "OK", {"schema": INTEGRATION_SCHEMA, "contract_id": contract.contract_id,
                  "consumer": consumer, "mode": mode, "class": key,
                  "approval_record": contract.approval_record,
                  "approval_authentication": "NOT ASSERTED",
                  "runtime_enforcement": "NOT ASSESSED",
                  "acceptance": "NOT RUN"}

