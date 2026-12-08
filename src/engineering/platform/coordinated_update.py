"""Bounded multi-controller update planning and virtual activation only."""
from dataclasses import dataclass


@dataclass(frozen=True)
class UpdateNode:
    identity: str
    current: int
    target: int
    dependencies: tuple[str, ...] = ()


class CoordinatedUpdate:
    def __init__(self, nodes, order, compatibility):
        if not isinstance(nodes, tuple) or not 1 <= len(nodes) <= 64:
            raise ValueError("invalid node count")
        self.nodes = {}
        for node in nodes:
            if (not isinstance(node, UpdateNode) or not isinstance(node.identity, str)
                    or not 1 <= len(node.identity) <= 64 or node.identity in self.nodes
                    or type(node.current) is not int or type(node.target) is not int
                    or not 0 <= node.current < node.target < 2**31
                    or not isinstance(node.dependencies, tuple)
                    or len(node.dependencies) > 64
                    or any(not isinstance(dep, str) for dep in node.dependencies)
                    or len(set(node.dependencies)) != len(node.dependencies)):
                raise ValueError("invalid update node")
            self.nodes[node.identity] = node
        if (not isinstance(order, tuple) or any(not isinstance(item, str) for item in order)
                or len(order) != len(nodes) or set(order) != set(self.nodes)):
            raise ValueError("invalid activation order")
        indices = {identity: index for index, identity in enumerate(order)}
        edges = set()
        for node in nodes:
            for dep in node.dependencies:
                if dep not in indices or indices[dep] >= indices[node.identity]:
                    raise ValueError("dependency must precede dependent node")
                edges.add((dep, node.identity))
        if not isinstance(compatibility, dict) or set(compatibility) != edges:
            raise ValueError("missing or unexpected compatibility declaration")
        self.compatibility = {}
        for edge, pairs in compatibility.items():
            if not isinstance(pairs, frozenset) or not 1 <= len(pairs) <= 16:
                raise ValueError("invalid compatibility set")
            for pair in pairs:
                if (not isinstance(pair, tuple) or len(pair) != 2
                        or any(type(value) is not int or not 0 <= value < 2**31 for value in pair)):
                    raise ValueError("invalid compatible revision pair")
            self.compatibility[edge] = pairs
        self.order = order
        self.versions = {node.identity: node.current for node in nodes}
        proposed = dict(self.versions)
        self._check(proposed)
        for identity in order:
            proposed[identity] = self.nodes[identity].target
            self._check(proposed)
        self.index = 0
        self.is_held = False
        self.events = []

    def _check(self, versions):
        for (dep, node), pairs in self.compatibility.items():
            if (versions[dep], versions[node]) not in pairs:
                raise ValueError("unapproved intermediate compatibility window")

    def advance(self, identity, *, available, healthy, interrupted=False):
        if self.is_held or self.index == len(self.order) or identity != self.order[self.index]:
            raise ValueError("activation not permitted in current state")
        if any(type(value) is not bool for value in (available, healthy, interrupted)):
            raise ValueError("invalid virtual outcome")
        if len(self.events) >= 256:
            raise ValueError("event budget exhausted")
        outcome = "offline" if not available else "interrupted" if interrupted else "rolled back" if not healthy else "installed"
        if outcome == "installed":
            proposed = dict(self.versions)
            proposed[identity] = self.nodes[identity].target
            self._check(proposed)
            self.versions = proposed
            self.index += 1
        else:
            self.is_held = True
        self.events.append({"node": identity, "outcome": outcome, "active_revision": self.versions[identity]})
        return self.observe()

    def rollback_last(self, identity, *, recovery_authorized):
        """Virtual recovery of an already accepted node, in reverse order.

        No artifact execution or production anti-rollback override is provided.
        The caller's authorization is a fixture declaration only.
        """
        if recovery_authorized is not True:
            raise ValueError("virtual recovery not authorized")
        if not (self.is_held or self.index == len(self.order)):
            raise ValueError("rollback requires a held or completed campaign")
        if self.index == 0 or identity != self.order[self.index - 1]:
            raise ValueError("rollback must follow reverse activation order")
        if len(self.events) >= 256:
            raise ValueError("event budget exhausted")
        proposed = dict(self.versions)
        proposed[identity] = self.nodes[identity].current
        self._check(proposed)
        self.versions = proposed
        self.index -= 1
        self.is_held = True
        self.events.append({"node": identity, "outcome": "virtual recovery",
                            "active_revision": proposed[identity]})
        return self.observe()

    def resume(self):
        if not self.is_held:
            raise ValueError("no held activation")
        self.is_held = False

    def observe(self):
        return {"versions": dict(self.versions), "events": [dict(event) for event in self.events],
                "next_node": self.order[self.index] if self.index < len(self.order) else None,
                "state": "held" if self.is_held else "complete" if self.index == len(self.order) else "ready",
                "scope": "in-memory virtual activation", "durable_recovery": "NOT RUN",
                "production_authority": False, "acceptance": "NOT RUN"}
