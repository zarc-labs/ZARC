# SPDX-License-Identifier: Apache-2.0
"""Logical readiness supervision above the engine, for virtual fixtures only.

Single serialized owner; time and observations are supplied by a trusted
local caller. Tickets identify attempts within this instance only.
No callback dispatch, process termination, resource release or physical effect.
Cleanup confirmation records a trusted engine observation, not cleanup itself.
"""
from engineering.local_exchange.serialization import sha256_object

from .composition import (
    MAX_BUDGET,
    is_bounded_integer,
    resolve_service_configuration,
    validate_exact_fields,
)

FAILURES = ("FAILED", "TIMEOUT", "RESOURCE_EXHAUSTED")


class LifecycleSupervisor:
    """Track admitted service availability without taking engine authority."""

    def __init__(self, manifest, policies):
        resolved = resolve_service_configuration(manifest)
        if resolved["environment"] != "SYNTHETIC_HOST":
            raise ValueError("only synthetic host supervision is admitted")
        self._order = tuple(resolved["start_order"])
        selected = {s["id"]: s for s in manifest["services"] if s["selected"]}
        validate_exact_fields(policies, self._order)
        self._policy = {}
        for sid in self._order:
            policy = policies[sid]
            validate_exact_fields(policy, ("startup_ticks", "max_restarts"))
            deadline, restarts = policy["startup_ticks"], policy["max_restarts"]
            if (not is_bounded_integer(deadline) or deadline == 0
                    or not is_bounded_integer(restarts, MAX_BUDGET - 1)):
                raise ValueError("invalid supervision policy")
            self._policy[sid] = (deadline, restarts)
        self._dependencies = {
            sid: tuple(selected[sid]["dependencies"]) for sid in self._order
        }
        self._mandatory = tuple(sid for sid in self._order
                                if selected[sid]["mandatory"])
        self._manifest_sha256 = resolved["manifest_sha256"]
        self._policy_sha256 = sha256_object(policies)
        self._tick = 0
        self._states = {
            sid: dict(state="NOT_STARTED", attempt=0, deadline=None, reason=None,
                      cleanup_pending=False)
            for sid in self._order
        }

    def _service(self, sid):
        if not isinstance(sid, str) or sid not in self._states:
            raise ValueError("unknown selected service")
        return self._states[sid]

    def _dependencies_ready(self, sid):
        return all(self._states[d]["state"] == "READY"
                   for d in self._dependencies[sid])

    def begin_start(self, sid, *, authorized):
        """Admit a start attempt; admission is not observed readiness."""
        if authorized is not True:
            raise ValueError("start not authorized")
        state = self._service(sid)
        window, restarts = self._policy[sid]
        if state["state"] not in ("NOT_STARTED", "FAULT", "BLOCKED"):
            raise ValueError("start not allowed in current state")
        if state["cleanup_pending"]:
            raise ValueError("cleanup confirmation required")
        if not self._dependencies_ready(sid):
            raise ValueError("dependencies unavailable")
        if state["attempt"] >= 1 + restarts:
            raise ValueError("restart budget exhausted")
        if self._tick > MAX_BUDGET - window:
            raise ValueError("deadline outside logical clock range")
        state.update(state="STARTING", attempt=state["attempt"] + 1,
                     deadline=self._tick + window, reason=None)
        return state["attempt"]

    def _fault(self, sid, reason):
        self._states[sid].update(state="FAULT", deadline=None, reason=reason,
                                 cleanup_pending=True)
        affected = {sid}
        for other in self._order:
            if affected.intersection(self._dependencies[other]):
                affected.add(other)
                state = self._states[other]
                if state["state"] in ("STARTING", "READY"):
                    state.update(state="BLOCKED", deadline=None,
                                 reason="DEPENDENCY_UNAVAILABLE", cleanup_pending=True)

    def confirm_cleanup(self, sid, attempt, *, trusted):
        """Record completed cleanup for this attempt, dependents first."""
        if trusted is not True:
            raise ValueError("untrusted cleanup observation")
        state = self._service(sid)
        if (not is_bounded_integer(attempt) or attempt == 0
                or attempt != state["attempt"] or not state["cleanup_pending"]):
            raise ValueError("inactive or stale cleanup")
        affected = {sid}
        for other in self._order:
            if affected.intersection(self._dependencies[other]):
                affected.add(other)
                if self._states[other]["cleanup_pending"]:
                    raise ValueError("dependent cleanup outstanding")
        state["cleanup_pending"] = False

    def observe(self, sid, attempt, outcome, *, trusted):
        """Consume a local engine observation for the current attempt."""
        if trusted is not True:
            raise ValueError("untrusted observation")
        state = self._service(sid)
        if (not is_bounded_integer(attempt) or attempt == 0
                or attempt != state["attempt"]
                or state["state"] not in ("STARTING", "READY")):
            raise ValueError("inactive or stale attempt")
        if not isinstance(outcome, str):
            raise ValueError("invalid observation")
        if outcome == "READY":
            if state["state"] != "STARTING" or not self._dependencies_ready(sid):
                raise ValueError("readiness not applicable")
            state.update(state="READY", deadline=None, reason=None)
        elif outcome in FAILURES:
            self._fault(sid, outcome)
        else:
            raise ValueError("unsupported observation")

    def advance(self, tick, *, trusted):
        """Advance logical time; expiry at the deadline is fail-closed."""
        if trusted is not True:
            raise ValueError("untrusted clock")
        if not is_bounded_integer(tick) or tick < self._tick:
            raise ValueError("invalid logical tick")
        self._tick = tick
        for sid in self._order:
            state = self._states[sid]
            if state["state"] == "STARTING" and tick >= state["deadline"]:
                self._fault(sid, "TIMEOUT")

    def snapshot(self):
        """Return a detached view, not a system or hardware readiness claim."""
        return {
            "manifest_sha256": self._manifest_sha256,
            "policy_sha256": self._policy_sha256,
            "tick": self._tick,
            "services": {sid: dict(self._states[sid]) for sid in self._order},
            "mandatory_services_ready": all(
                self._states[sid]["state"] == "READY" for sid in self._mandatory
            ),
            "acceptance": "NOT RUN",
        }
