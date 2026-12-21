# SPDX-License-Identifier: Apache-2.0
"""Guarded runtime intent path: arbitration decides, only a selection changes state.

ZARC-ASR-004 wires the reference arbitrator into a bounded software state store so
the acceptance margin is exercised: a denied role, an invalid domain request, a
stale or out-of-window intent and an unresolved conflict all leave the stored
value untouched. The store is a software state only; it issues no hardware or
vehicle effect and grants no execution authority.
"""
from collections import Counter

from .intent_arbitration import arbitrate

MAX_INITIAL = (1 << 63) - 1


def _identity(value):
    if type(value) is not str or not value.strip() or len(value) > 128:
        raise ValueError("invalid resource identity")
    return value


class GuardedResource:
    """One bounded resource whose stored value changes only on an explicit selection."""

    __slots__ = ("_resource", "_value", "_changes", "_submissions", "_decisions")

    def __init__(self, resource, *, initial=0):
        self._resource = _identity(resource)
        if type(initial) is not int or not 0 <= initial <= MAX_INITIAL:
            raise ValueError("invalid initial state value")
        self._value = initial
        self._changes = 0
        self._submissions = 0
        self._decisions = Counter()

    def submit(self, policy, requests, *, now, epoch):
        """Arbitrate one window; apply ``desired_value`` only when the decision is SELECTED."""
        if not isinstance(policy, dict) or policy.get("resource") != self._resource:
            raise ValueError("policy outside the runtime path resource")
        result = arbitrate(policy, requests, now=now, epoch=epoch)
        before = self._value
        if (result["decision"] == "SELECTED" and result["desired_value"] is not None
                and result["desired_value"] != before):
            self._value = result["desired_value"]
            self._changes += 1
        self._submissions += 1
        self._decisions[result["decision"]] += 1
        return {"schema": "zarc.intent-runtime/1", "resource": self._resource,
                "decision": result["decision"], "desired_value": result["desired_value"],
                "state_value": self._value, "state_changed": self._value != before,
                "results": result["results"], "effect": "SOFTWARE_STATE_ONLY",
                "hardware_effect": "NOT RUN", "acceptance": "NOT RUN"}

    def status(self):
        """Detached view of the stored value and the per-decision submission counts."""
        return {"schema": "zarc.intent-runtime/1", "resource": self._resource,
                "value": self._value, "changes": self._changes,
                "submissions": self._submissions, "decisions": dict(self._decisions),
                "effect": "SOFTWARE_STATE_ONLY", "hardware_effect": "NOT RUN",
                "acceptance": "NOT RUN"}
