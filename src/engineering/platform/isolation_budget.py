"""Bounded application/isolation-domain resource admission and accounting."""
# SPDX-License-Identifier: Apache-2.0
import re

METRICS = ("cpu_ns", "stack_bytes", "heap_bytes", "static_bytes", "queue_items", "io_bytes")
LIVE = ("heap_bytes", "queue_items")
WINDOW = ("cpu_ns", "io_bytes")
MAX_VALUE = (1 << 63) - 1
MAX_DOMAINS = 128
MAX_TICKETS = 4096


def _identity(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,127}", value):
        raise ValueError("invalid budget identity")
    return value


def _values(record, keys):
    if not isinstance(record, dict) or set(record) != set(keys):
        raise ValueError("incomplete resource allocation")
    if any(type(value) is not int or not 0 <= value <= MAX_VALUE for value in record.values()):
        raise ValueError("invalid resource quantity")
    return dict(record)


class IsolationBudget:
    """Cooperative single-owner boundary, not a scheduler or memory protector.

    The native provider must enforce actual CPU, memory and I/O access. Its
    capability declarations must be obtained from the admitted configuration;
    they are not authenticated or proven by this object. CPU/I/O charges are
    non-refundable until an explicit new window. Heap/queue leases are released
    once by ticket, and static/stack reservations remain fixed.
    """

    def __init__(self, total, allocations, capabilities):
        total = _values(total, METRICS)
        if not isinstance(capabilities, dict) or set(capabilities) != set(METRICS):
            raise ValueError("missing enforcement capability")
        if any(value is not True for value in capabilities.values()):
            raise ValueError("unsupported required enforcement")
        if not isinstance(allocations, list) or not 1 <= len(allocations) <= MAX_DOMAINS:
            raise ValueError("invalid domain allocation count")
        self._limits, self._usage, self._peak, self._tickets = {}, {}, {}, {}
        reserved = dict.fromkeys(METRICS, 0)
        self._window = 1
        self._next = 1
        for row in allocations:
            if not isinstance(row, dict) or set(row) != {"domain", "limits"}:
                raise ValueError("invalid domain allocation")
            domain = _identity(row["domain"])
            if domain in self._limits:
                raise ValueError("duplicate isolation domain")
            limits = _values(row["limits"], METRICS)
            for metric, value in limits.items():
                reserved[metric] += value
                if reserved[metric] > total[metric]:
                    raise ValueError("total budget exceeded")
            self._limits[domain] = limits
            self._usage[domain] = dict.fromkeys(METRICS, 0)
            for metric in ("static_bytes", "stack_bytes"):
                self._usage[domain][metric] = limits[metric]
            self._peak[domain] = dict(self._usage[domain])

    def reserve(self, domain, demand):
        """Refuse the entire request if any resource cannot be reserved."""
        domain = _identity(domain)
        values = _values(demand, LIVE + WINDOW)
        if domain not in self._limits:
            return "UNKNOWN_DOMAIN", None
        usage, limits = self._usage[domain], self._limits[domain]
        if any(values[key] > limits[key] - usage[key] for key in values):
            return "LIMIT", None
        live = {key: values[key] for key in LIVE}
        has_lease = any(live.values())
        if has_lease and (len(self._tickets) >= MAX_TICKETS or self._next > MAX_VALUE):
            return "EXHAUSTED", None
        ticket = None
        if has_lease:
            ticket = self._next
            self._next += 1
            self._tickets[ticket] = (domain, live)
        for key, value in values.items():
            usage[key] += value
            self._peak[domain][key] = max(self._peak[domain][key], usage[key])
        return "OK", ticket

    def release(self, domain, ticket):
        domain = _identity(domain)
        if type(ticket) is not int or ticket <= 0:
            raise ValueError("invalid lease ticket")
        entry = self._tickets.get(ticket)
        if entry is None or entry[0] != domain:
            return "UNKNOWN_TICKET"
        for key, value in entry[1].items():
            self._usage[domain][key] -= value
        del self._tickets[ticket]
        return "OK"

    def next_window(self, generation):
        """Trusted owner advances exactly one approved accounting window."""
        if type(generation) is not int or generation != self._window + 1 or generation > MAX_VALUE:
            return "CONFLICT"
        self._window = generation
        for usage in self._usage.values():
            for key in WINDOW:
                usage[key] = 0
        return "OK"

    def observe_stack(self, domain, used_bytes):
        """Record a native stack watermark, not a runtime stack guard."""
        domain = _identity(domain)
        value = _values({"stack_bytes": used_bytes}, ("stack_bytes",))["stack_bytes"]
        if domain not in self._limits:
            return "UNKNOWN_DOMAIN"
        self._peak[domain]["stack_bytes"] = max(self._peak[domain]["stack_bytes"], value)
        return "LIMIT" if value > self._limits[domain]["stack_bytes"] else "OK"

    def report(self):
        return {"schema": "zarc.isolation-budget/1", "window": self._window,
                "domains": [{"id": domain, "limits": dict(self._limits[domain]),
                             "reserved_or_charged": dict(self._usage[domain]),
                             "peak_reserved_or_observed": dict(self._peak[domain])}
                            for domain in sorted(self._limits)],
                "active_leases": len(self._tickets),
                "native_enforcement": "NOT ASSESSED", "acceptance": "NOT RUN"}
