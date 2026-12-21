"""Independent logical lifecycle transition ownership (ZARC-SYS-005)."""
# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass

DOMAINS = frozenset({"vehicle", "resource", "vm", "service"})
MAX_OBJECTS = 1024
MAX_EDGES = 64
MAX_GENERATION = (1 << 32) - 1


def _id(value):
    if not isinstance(value, str) or not value or len(value) > 128:
        raise ValueError("invalid lifecycle identity")
    return value


@dataclass(frozen=True)
class Snapshot:
    domain: str
    object_id: str
    state: str
    generation: int


class DomainLifecycle:
    """Selected serialized logical owner, no implied physical transition.

    Authenticated caller identity is supplied by the selected trusted local
    boundary. State changes never cascade into another object's lifecycle.
    """
    def __init__(self, allocations):
        if not isinstance(allocations, list) or not 1 <= len(allocations) <= MAX_OBJECTS:
            raise ValueError("invalid allocation inventory")
        self._states, self._edges, self._restarts = {}, {}, {}
        for item in allocations:
            if not isinstance(item, dict) or set(item) != {"domain", "id", "initial", "transitions"}:
                raise ValueError("invalid lifecycle allocation")
            domain, identity = _id(item["domain"]), _id(item["id"])
            if domain not in DOMAINS or (domain, identity) in self._states:
                raise ValueError("unknown or duplicate lifecycle object")
            initial = _id(item["initial"])
            edges = item["transitions"]
            if not isinstance(edges, list) or not 1 <= len(edges) <= MAX_EDGES:
                raise ValueError("invalid transition allocation")
            by_edge, states = {}, set()
            for edge in edges:
                if not isinstance(edge, dict) or set(edge) != {"from", "to", "owner", "decision_ref"}:
                    raise ValueError("invalid transition")
                a,b,owner = _id(edge["from"]), _id(edge["to"]), _id(edge["owner"])
                _id(edge["decision_ref"])
                if a == b or (a,b) in by_edge:
                    raise ValueError("ambiguous transition owner")
                by_edge[a,b] = owner
                states.update((a,b))
            if initial not in states:
                raise ValueError("initial state unallocated")
            key = domain, identity
            self._states[key] = Snapshot(domain, identity, initial, 1)
            self._edges[key] = by_edge

    def snapshot(self, domain, object_id):
        return self._states.get((_id(domain), _id(object_id)))

    def guest_restart(self, domain, object_id, *, principal, expected_generation, restart_ref):
        """Record a guest restart observation without causing any transition.

        ZARC-HOST-007: a guest restart is admitted only against the guest (vm)
        lifecycle and never moves state by itself. Any transition it enables
        must still be allocated and owner-approved (transition with
        restart_caused); non-guest lifecycles are never touched.
        """
        key = _id(domain), _id(object_id)
        actor, ref = _id(principal), _id(restart_ref)
        if type(expected_generation) is not int or not 1 <= expected_generation <= MAX_GENERATION:
            raise ValueError("invalid generation")
        current = self._states.get(key)
        if current is None:
            return "UNAVAILABLE", None
        if current.generation != expected_generation:
            return "CONFLICT", current
        if key[0] != "vm":
            return "UNAPPROVED_DOMAIN", current
        self._restarts[key] = (current.generation, actor, ref)
        return "RECORDED", current

    def transition(self, domain, object_id, *, principal, expected_generation, target,
                   restart_caused=False):
        key = _id(domain), _id(object_id)
        actor, target = _id(principal), _id(target)
        if type(expected_generation) is not int or not 1 <= expected_generation <= MAX_GENERATION:
            raise ValueError("invalid generation")
        if type(restart_caused) is not bool:
            raise ValueError("invalid restart-caused flag")
        current = self._states.get(key)
        if current is None:
            return "UNAVAILABLE", None
        if current.generation != expected_generation:
            return "CONFLICT", current
        if restart_caused:
            # A restart never causes a transition by itself: a restart
            # observation must have been recorded at this exact generation,
            # and the target edge must still be allocated and owner-approved.
            marker = self._restarts.get(key)
            if marker is None or marker[0] != current.generation:
                return "UNAPPROVED_TRANSITION", current
        owner = self._edges[key].get((current.state, target))
        if owner is None:
            return "INVALID_TRANSITION", current
        if actor != owner:
            return "DENIED", current
        if current.generation == MAX_GENERATION:
            return "EXHAUSTED", current
        updated = Snapshot(current.domain, current.object_id, target, current.generation + 1)
        self._states[key] = updated
        return "OK", updated
