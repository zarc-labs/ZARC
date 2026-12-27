# SPDX-License-Identifier: Apache-2.0
"""Draft OAIF lifecycle behaviour: clock quality, record sequencing, and the
service lifecycle state machine.

These adapters model the OAIF review profiles ``draft.oaif.clock-quality/1``,
``draft.oaif.record-sequence/1`` and ``draft.oaif.service-lifecycle/1`` as pure
in-process Python state. They are DRAFT and NON-NORMATIVE review models, not a
vehicle execution policy, not durable replay protection, and not authentication.
No clock I/O and no vehicle effects occur here. State is immutable; a refused
transition or observation never mutates the prior state.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import re

from engineering.integration.oaif_consumer.observation import admit_observation

MAX_INTEGER = 2**53 - 1
_IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9._-]{0,63}")


def _identifier(value) -> bool:
    return isinstance(value, str) and _IDENTIFIER.fullmatch(value) is not None


def _uint(value, maximum: int = MAX_INTEGER) -> bool:
    return type(value) is int and 0 <= value <= maximum


def _ceil_div(numerator: int, denominator: int) -> int:
    return -(-numerator // denominator)


@dataclass(frozen=True)
class ClockAnchor:
    """An externally authorized clock anchor with review-only projection state."""
    domain: str
    epoch: str
    local_anchor: int
    reference_anchor: int
    base_uncertainty: int
    source_uncertainty: int
    drift_ppm: int
    accuracy_limit: int
    holdover_ms: int
    last_local: int
    source_lost: bool = False
    lost: bool = False


def new_anchor(domain, epoch, local, reference, base, source, drift, accuracy,
               holdover) -> ClockAnchor:
    """Validate and create a clock anchor; refuse an invalid declaration."""
    if (not _identifier(domain) or not _identifier(epoch)
            or not all(_uint(v) for v in (local, reference, base, source, accuracy, holdover))
            or not _uint(drift, 1_000_000) or base < source
            or accuracy == 0 or holdover == 0):
        raise ValueError("invalid clock anchor")
    return ClockAnchor(domain, epoch, local, reference, base, source, drift,
                       accuracy, holdover, local)


def project_reading(clock: ClockAnchor, local, source_lost: bool = False):
    """Project a reading using elapsed local milliseconds, never a host clock.

    Returns ``(next_clock, quality, reference_ms, uncertainty_us)``. Uncertainty
    growth is ``ceil(elapsed_ms * drift_ppm / 1000)`` microseconds. Quality is
    SYNCHRONIZED when the source is not lost and uncertainty is within the
    accuracy limit; otherwise HOLDOVER while elapsed is within the holdover
    duration. Regression, loss of usable time, overflow, or exceeding the
    holdover duration in a degraded state latches LOST with no usable time.
    Invalid samples return INVALID with unchanged state. A label is not proof
    of clock trust.
    """
    if not _uint(local) or type(source_lost) is not bool:
        return clock, ("INVALID", None, None)
    if clock.lost or local < clock.last_local:
        return replace(clock, lost=True), ("LOST", None, None)
    elapsed = local - clock.local_anchor
    uncertainty = clock.base_uncertainty + _ceil_div(elapsed * clock.drift_ppm, 1000)
    reference = clock.reference_anchor + elapsed
    degraded = clock.source_lost or source_lost or uncertainty > clock.accuracy_limit
    next_clock = replace(clock, last_local=local,
                         source_lost=clock.source_lost or source_lost)
    if reference > MAX_INTEGER or uncertainty > MAX_INTEGER or (degraded and elapsed > clock.holdover_ms):
        return replace(next_clock, lost=True), ("LOST", None, None)
    return next_clock, ("HOLDOVER" if degraded else "SYNCHRONIZED", reference, uncertainty)


@dataclass(frozen=True)
class SequenceScope:
    """Record-sequencing state scoped to one producer, epoch and clock domain."""
    producer: str
    epoch: str
    domain: str
    sequence: int | None = None
    timestamp: int | None = None


def begin_scope(producer, epoch, domain) -> SequenceScope:
    if not all(_identifier(v) for v in (producer, epoch, domain)):
        raise ValueError("invalid sequence scope identity")
    return SequenceScope(producer, epoch, domain)


def observe_sequence(state: SequenceScope, record):
    """Observe an admitted record within its scope; never mutate on refusal.

    Sequence must increase strictly and the timestamp must not regress within
    the selected clock domain. A gap is allowed but proves no delivery
    completeness. Wrong producer, epoch or domain is INCOMPATIBLE; a duplicate
    or regressing record is OUT_OF_ORDER; an unadmitted record is INVALID. A new
    epoch is an external explicit lifecycle action, not inferred from a record.
    """
    if not admit_observation(record):
        return state, "INVALID"
    if (record["producer"], record["epoch"], record["clock_domain"]) != (
            state.producer, state.epoch, state.domain):
        return state, "INCOMPATIBLE"
    sequence, timestamp = record["sequence"], record["timestamp_ms"]
    if state.sequence is not None and (sequence <= state.sequence
                                       or timestamp < state.timestamp):
        return state, "OUT_OF_ORDER"
    return replace(state, sequence=int(sequence), timestamp=int(timestamp)), "OK"


TRANSITIONS = {
    "STOPPED": {"STARTING"},
    "STARTING": {"READY", "FAILED"},
    "READY": {"DEGRADED", "STOPPED", "FAILED"},
    "DEGRADED": {"READY", "STOPPED", "FAILED"},
    "FAILED": {"STOPPED"},
}


def service_registry(dependencies) -> dict:
    """Validate a dependency declaration and return the initial STOPPED states.

    Missing dependencies, duplicate entries, self-dependency and dependency
    cycles are invalid. Initial state is STOPPED for every service.
    """
    if not isinstance(dependencies, dict) or not dependencies:
        raise ValueError("invalid service registry")
    for service, deps in dependencies.items():
        if (not _identifier(service) or not isinstance(deps, list)
                or not all(_identifier(d) and d in dependencies and d != service for d in deps)
                or len(set(deps)) != len(deps)):
            raise ValueError("invalid service dependency")
    resolved = set()
    while len(resolved) < len(dependencies):
        ready = {s for s, d in dependencies.items()
                 if s not in resolved and set(d) <= resolved}
        if not ready:
            stuck = sorted(set(dependencies) - resolved)
            raise ValueError(
                f"dependency cycle: no service is ready to resolve among "
                f"{stuck[:5]}{'...' if len(stuck) > 5 else ''} of "
                f"{len(dependencies) - len(resolved)} unresolved entries; expected an acyclic "
                f"`dependencies` map where every listed dependency resolves before its service")
        resolved |= ready
    return {s: "STOPPED" for s in dependencies}


def transition(dependencies, states, service, target, preconditions, elapsed, deadline):
    """Apply a review-only lifecycle transition; refuse without side effects.

    Preconditions must be true and elapsed must not exceed the declared positive
    deadline, otherwise the transition is REFUSED with unchanged state. READY
    requires every direct dependency READY; a transition away from READY
    degrades dependent READY services transitively. Timeout does not implicitly
    initiate hardware actions.
    """
    initial = service_registry(dependencies)
    if (set(states) != set(initial) or any(v not in TRANSITIONS for v in states.values())
            or service not in states or target not in TRANSITIONS[states[service]]
            or preconditions is not True or not _uint(elapsed) or not _uint(deadline)
            or deadline == 0 or elapsed > deadline):
        return states, "REFUSED"
    if target == "READY" and any(states[d] != "READY" for d in dependencies[service]):
        return states, "REFUSED"
    result = dict(states)
    result[service] = target
    while True:
        invalid = [s for s, d in dependencies.items()
                   if result[s] == "READY" and any(result[x] != "READY" for x in d)]
        if not invalid:
            return result, "OK"
        for s in invalid:
            result[s] = "DEGRADED"


__all__ = [
    "MAX_INTEGER", "ClockAnchor", "new_anchor", "project_reading",
    "SequenceScope", "begin_scope", "observe_sequence",
    "TRANSITIONS", "service_registry", "transition",
]