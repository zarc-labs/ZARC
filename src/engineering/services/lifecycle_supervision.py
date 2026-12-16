# SPDX-License-Identifier: Apache-2.0
"""Logical readiness supervision above the engine, for virtual fixtures only.

Single serialized owner; time and observations are supplied by a trusted
local caller. Tickets identify attempts within this instance only.
No callback dispatch, process termination, resource release or physical effect.
Cleanup confirmation records a trusted engine observation, not cleanup itself.

The supervised state machine covers start, stop, suspend (quiescence),
resume and session reset for synthetic virtual configurations:

- start: NOT_STARTED/FAULT/BLOCKED/STOPPED -> STARTING -> READY (fresh
  initialization; counts against the restart budget).
- stop: READY/QUIESCENT -> STOPPING -> STOPPED.
- suspend: READY -> QUIESCING -> QUIESCENT; quiescent services reject new
  work outside their explicitly declared permitted scope.
- resume: QUIESCENT -> RESUMING -> READY; dependencies and feedback are
  revalidated at admission and again at completion, without reinitialization.
- reset: a trusted session reset invalidates prior tickets, logical time and
  retained-state assumptions; retained state is assessed by epoch before any
  reuse and every service still requires fresh initialization.

Every in-flight transition carries the bounded startup window as its
deadline; expiry is a defined TIMEOUT fault with pending cleanup. Refusals
never mutate state.
"""
from engineering.local_exchange.serialization import sha256_object

from .composition import (
    MAX_BUDGET,
    has_unique_identifiers,
    is_bounded_integer,
    is_valid_identifier,
    resolve_service_configuration,
    validate_exact_fields,
)

FAILURES = ("FAILED", "TIMEOUT", "RESOURCE_EXHAUSTED")
IN_FLIGHT = ("STARTING", "STOPPING", "QUIESCING", "RESUMING")
BLOCKABLE = IN_FLIGHT + ("READY", "QUIESCENT")
# Approved transition table: transition -> (admitted source states, target).
# Failure disposition for every entry is a TIMEOUT/observed fault with
# pending cleanup; deadline expiry uses the same bounded window.
TRANSITION_TABLE = {
    "start": (("NOT_STARTED", "FAULT", "BLOCKED", "STOPPED"), "STARTING"),
    "stop": (("READY", "QUIESCENT"), "STOPPING"),
    "suspend": (("READY",), "QUIESCING"),
    "resume": (("QUIESCENT",), "RESUMING"),
}
# Observed completion outcome for each in-flight state.
COMPLETION_OUTCOME = {"STARTING": "READY", "STOPPING": "STOPPED",
                      "QUIESCING": "QUIESCENT", "RESUMING": "RESUMED"}
POLICY_KEYS = ("startup_ticks", "max_restarts")
EXTENDED_POLICY_KEYS = POLICY_KEYS + ("permitted_work",)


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
        self._permitted = {}
        for sid in self._order:
            policy = policies[sid]
            if isinstance(policy, dict) and set(policy) == set(EXTENDED_POLICY_KEYS):
                permitted = policy["permitted_work"]
                if not isinstance(permitted, list) or not has_unique_identifiers(permitted):
                    raise ValueError("invalid permitted work scope")
                self._permitted[sid] = tuple(permitted)
            else:
                validate_exact_fields(policy, POLICY_KEYS)
                self._permitted[sid] = ()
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
        self._epoch = 1
        self._retained = {}
        # Never reuse a transition identity within this supervisor, even after reset.
        self._ticket_high_water = dict.fromkeys(self._order, 0)
        self._states = {
            sid: dict(state="NOT_STARTED", attempt=0, ticket=0, deadline=None,
                      reason=None, cleanup_pending=False, work_submitted=0)
            for sid in self._order
        }

    def _service(self, sid):
        if not isinstance(sid, str) or sid not in self._states:
            raise ValueError("unknown selected service")
        return self._states[sid]

    def _dependencies_ready(self, sid):
        return all(self._states[d]["state"] == "READY"
                   for d in self._dependencies[sid])

    def _begin(self, sid, transition, *, authorized):
        """Admit one transition from the approved table; admission is not
        observed completion. Every in-flight transition shares the bounded
        startup window as its deadline. Refusals never mutate state."""
        if authorized is not True:
            raise ValueError("transition not authorized")
        sources, target = TRANSITION_TABLE[transition]
        state = self._service(sid)
        if state["state"] not in sources:
            raise ValueError("transition not allowed in current state")
        if state["cleanup_pending"]:
            raise ValueError("cleanup confirmation required")
        window, restarts = self._policy[sid]
        if transition in ("start", "resume"):
            if transition == "start" and state["attempt"] >= 1 + restarts:
                raise ValueError("restart budget exhausted")
            if not self._dependencies_ready(sid):
                raise ValueError("dependencies unavailable")
        if self._tick > MAX_BUDGET - window:
            raise ValueError("deadline outside logical clock range")
        if self._ticket_high_water[sid] >= MAX_BUDGET:
            raise ValueError("ticket range exhausted")
        self._ticket_high_water[sid] += 1
        state["ticket"] = self._ticket_high_water[sid]
        state.update(state=target, deadline=self._tick + window, reason=None)
        if transition == "start":
            state["attempt"] += 1
        return state["ticket"]

    def begin_start(self, sid, *, authorized):
        """Admit a start attempt; admission is not observed readiness."""
        return self._begin(sid, "start", authorized=authorized)

    def begin_stop(self, sid, *, authorized):
        """Admit a stop from READY or QUIESCENT; completion requires an
        observed STOPPED outcome, otherwise the bounded window faults."""
        return self._begin(sid, "stop", authorized=authorized)

    def begin_suspend(self, sid, *, authorized):
        """Admit quiescence from READY; new work is scope-limited on
        completion."""
        return self._begin(sid, "suspend", authorized=authorized)

    def begin_resume(self, sid, *, authorized):
        """Admit resume from QUIESCENT. Dependencies and feedback are
        revalidated here and again at completion; no reinitialization."""
        return self._begin(sid, "resume", authorized=authorized)

    def submit_work(self, sid, work_class, *, authorized):
        """Accept new work only inside the declared scope. READY services
        accept any valid work class; QUIESCENT services accept only work in
        their explicitly permitted scope and refuse everything else without
        mutation."""
        if authorized is not True:
            raise ValueError("work not authorized")
        if not is_valid_identifier(work_class):
            raise ValueError("invalid work class")
        state = self._service(sid)
        if state["state"] == "READY":
            state["work_submitted"] += 1
            return state["work_submitted"]
        if state["state"] == "QUIESCENT":
            if work_class not in self._permitted[sid]:
                raise ValueError("work outside quiescent scope")
            state["work_submitted"] += 1
            return state["work_submitted"]
        raise ValueError("service not running")

    def reset_session(self, cause, *, trusted, retained=None):
        """Invalidate prior session assumptions: tickets, logical time and
        work counters. Retained state is assessed by epoch against the
        session being exited before it may be reused; a stale epoch is
        refused. Reset requires a quiescent, fully cleaned session."""
        if trusted is not True:
            raise ValueError("untrusted reset")
        if not is_valid_identifier(cause):
            raise ValueError("reset cause required")
        for state in self._states.values():
            if state["state"] in IN_FLIGHT or state["cleanup_pending"]:
                raise ValueError("reset requires a cleaned quiescent session")
        if self._epoch >= MAX_BUDGET:
            raise ValueError("session epoch range exhausted")
        if retained is not None:
            if not isinstance(retained, dict):
                raise ValueError("invalid retained-state inventory")
            for sid, epoch in retained.items():
                if sid not in self._states:
                    raise ValueError("unknown retained service")
                if not is_bounded_integer(epoch, MAX_BUDGET) or epoch != self._epoch:
                    raise ValueError("stale retained epoch")
            self._retained = {sid: retained[sid] for sid in sorted(retained)}
        else:
            self._retained = {}
        self._epoch += 1
        self._tick = 0
        for state in self._states.values():
            state.update(state="NOT_STARTED", attempt=0, ticket=0,
                         deadline=None, reason=None, cleanup_pending=False,
                         work_submitted=0)
        return self._epoch

    def _fault(self, sid, reason):
        self._states[sid].update(state="FAULT", deadline=None, reason=reason,
                                 cleanup_pending=True)
        affected = {sid}
        for other in self._order:
            if affected.intersection(self._dependencies[other]):
                affected.add(other)
                state = self._states[other]
                if state["state"] in BLOCKABLE:
                    state.update(state="BLOCKED", deadline=None,
                                 reason="DEPENDENCY_UNAVAILABLE", cleanup_pending=True)

    def confirm_cleanup(self, sid, ticket, *, trusted):
        """Record completed cleanup for this transition, dependents first."""
        if trusted is not True:
            raise ValueError("untrusted cleanup observation")
        state = self._service(sid)
        if (not is_bounded_integer(ticket) or ticket == 0
                or ticket != state["ticket"] or not state["cleanup_pending"]):
            raise ValueError("inactive or stale cleanup")
        affected = {sid}
        for other in self._order:
            if affected.intersection(self._dependencies[other]):
                affected.add(other)
                if self._states[other]["cleanup_pending"]:
                    raise ValueError("dependent cleanup outstanding")
        state["cleanup_pending"] = False

    def observe(self, sid, ticket, outcome, *, trusted):
        """Consume a local engine observation for the current transition.

        The completion outcome is fixed per in-flight state by the approved
        transition table; failures are admissible in any in-flight state and
        in READY, with the defined fault disposition."""
        if trusted is not True:
            raise ValueError("untrusted observation")
        state = self._service(sid)
        if (not is_bounded_integer(ticket) or ticket == 0
                or ticket != state["ticket"]
                or state["state"] not in IN_FLIGHT + ("READY",)):
            raise ValueError("inactive or stale attempt")
        if not isinstance(outcome, str):
            raise ValueError("invalid observation")
        if outcome == COMPLETION_OUTCOME.get(state["state"]):
            if state["state"] == "STARTING":
                if not self._dependencies_ready(sid):
                    raise ValueError("readiness not applicable")
                state.update(state="READY", deadline=None, reason=None)
            elif state["state"] == "RESUMING":
                # Feedback revalidation at completion: resume never reports
                # readiness over unavailable dependencies.
                if not self._dependencies_ready(sid):
                    raise ValueError("resume revalidation failed")
                state.update(state="READY", deadline=None, reason=None)
            else:
                state.update(state=COMPLETION_OUTCOME[state["state"]],
                             deadline=None, reason=None)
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
            if state["state"] in IN_FLIGHT and tick >= state["deadline"]:
                self._fault(sid, "TIMEOUT")

    def snapshot(self):
        """Return a detached view, not a system or hardware readiness claim."""
        return {
            "manifest_sha256": self._manifest_sha256,
            "policy_sha256": self._policy_sha256,
            "tick": self._tick,
            "session_epoch": self._epoch,
            "retained_state": dict(self._retained),
            "services": {sid: dict(self._states[sid]) for sid in self._order},
            "mandatory_services_ready": all(
                self._states[sid]["state"] == "READY" for sid in self._mandatory
            ),
            "acceptance": "NOT RUN",
        }
