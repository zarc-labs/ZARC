"""Bounded synchronous graph master; one clock, prior-output routing, no reverse authority."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from copy import deepcopy
import math
from typing import Protocol

from engineering.local_exchange.serialization import sha256_object
from ._utilities import require_bounded_integer

SCHEMA = "zarc.cosim-graph/1"
MAX_COMPONENTS = 32
MAX_PORTS = 32
MAX_STEPS = 1000


class Participant(Protocol):
    """Trusted, provisioned participant; outputs represent completed steps."""
    def reset(self) -> dict: ...
    def step(self, time_ms: int, step_ms: int, inputs: dict) -> dict: ...


def _name(value):
    if type(value) is not str or not 1 <= len(value) <= 128:
        raise ValueError("invalid graph identity")
    return value


def _number(value):
    if type(value) not in (int, float) or abs(value) > 10**12 or not math.isfinite(value):
        raise ValueError("invalid finite scalar")
    return value


def _integer(value, low, high):
    return require_bounded_integer(value, low, high, 'invalid bounded integer')



def _ports(value):
    if type(value) is not dict or len(value) > MAX_PORTS:
        raise ValueError("invalid port inventory")
    for name, unit in value.items():
        _name(name)
        _name(unit)
    return value


def validate_graph(graph):
    if type(graph) is not dict or set(graph) != {"schema", "step_ms", "steps", "components", "connections"} or graph["schema"] != SCHEMA:
        raise ValueError("unsupported graph schema")
    _integer(graph["step_ms"], 1, 1000)
    _integer(graph["steps"], 1, MAX_STEPS)
    components = graph["components"]
    if type(components) is not dict or not 1 <= len(components) <= MAX_COMPONENTS:
        raise ValueError("invalid component inventory")
    for name, component in components.items():
        _name(name)
        if type(component) is not dict or set(component) != {"model", "inputs", "outputs"}:
            raise ValueError("invalid component declaration")
        _name(component["model"])
        _ports(component["inputs"])
        if not _ports(component["outputs"]):
            raise ValueError("participant requires an output")
    links = graph["connections"]
    if type(links) is not list or len(links) > MAX_COMPONENTS * MAX_PORTS:
        raise ValueError("invalid connection inventory")
    assigned = set()
    for link in links:
        if type(link) is not list or len(link) != 4 or any(type(v) is not str for v in link):
            raise ValueError("invalid connection")
        a, out, b, inp = link
        if a not in components or b not in components:
            raise ValueError("unresolved component")
        source, target = components[a]["outputs"], components[b]["inputs"]
        if out not in source or inp not in target or source[out] != target[inp] or (b, inp) in assigned:
            raise ValueError("unresolved, unit-incompatible or multiply driven port")
        assigned.add((b, inp))
    return deepcopy(graph)


class GraphMaster:
    """Bounded scalar exchange. Cycles use one-step delay, never implicit iteration."""

    def __init__(self, graph, participants, *, transport=None):
        self._graph = validate_graph(graph)
        if type(participants) is not dict or set(participants) != set(self._graph["components"]):
            raise ValueError("exact participant inventory required")
        if len({id(p) for p in participants.values()}) != len(participants):
            raise ValueError("each component requires its own participant")
        if transport is not None and not callable(transport):
            raise ValueError("transport must be callable")
        self.transport = transport
        self.participants = dict(participants)
        self._identity = sha256_object(self._graph)
        self.epoch = -1
        self.reset()

    @property
    def graph(self):
        """Return a detached view of the admitted, digest-bound configuration."""
        return deepcopy(self._graph)

    @property
    def identity(self):
        return self._identity

    @property
    def prior(self):
        """Detached prior completed outputs; routing uses the retained copy."""
        return deepcopy(self._prior)

    @property
    def frames(self):
        """Detached completed-frame inventory; callers cannot rewrite retained data."""
        return deepcopy(self._frames)

    @property
    def failure(self):
        """Detached last failed-stage observation; not a completed-run record."""
        return deepcopy(self._failure)

    def _record_failure(self, phase, component):
        self._failure = {"phase": phase, "component": component,
                         "epoch": self.epoch, "sequence": self.index,
                         "logical_time_ms": self.index * self._graph["step_ms"]}

    def _outputs(self, name, value):
        if type(value) is not dict or set(value) != set(self._graph["components"][name]["outputs"]):
            raise ValueError("output inventory mismatch")
        return {key: _number(item) for key, item in value.items()}

    def reset(self):
        self.state = "INVALID"
        self.epoch += 1
        self.index = 0
        self._frames = []
        self._prior = {}
        self._failure = None
        for name in sorted(self.participants):
            try:
                self._prior[name] = self._outputs(name, self.participants[name].reset())
            except Exception:
                self._record_failure("PARTICIPANT_RESET", name)
                raise
        self.state = "CONFIGURED"

    def start(self):
        if self.state != "CONFIGURED":
            raise ValueError("reset before start")
        self.state = "RUNNING"

    def external_ports(self):
        connected = {(b, inp) for _, _, b, inp in self._graph["connections"]}
        return {name: sorted(set(component["inputs"]) - {p for n, p in connected if n == name})
                for name, component in self._graph["components"].items()}

    def step(self, external):
        if self.state != "RUNNING":
            raise ValueError("step requires a running graph")
        expected = self.external_ports()
        if type(external) is not dict or set(external) != set(expected):
            raise ValueError("external component inventory mismatch")
        inputs = {}
        for name, ports in expected.items():
            value = external[name]
            if type(value) is not dict or set(value) != set(ports):
                raise ValueError("external port inventory mismatch")
            inputs[name] = {port: _number(v) for port, v in value.items()}
        # A transport may have side effects. Any failed delivery invalidates the run.
        self.state = "INVALID"
        for a, out, b, inp in self._graph["connections"]:
            value = self._prior[a][out]
            if self.transport is not None:
                try:
                    value = _number(self.transport((a, out, b, inp), self.index, value))
                except Exception:
                    self._record_failure("TRANSPORT", b)
                    raise
            inputs[b][inp] = value
        time = self.index * self._graph["step_ms"]
        # A participant may mutate itself before failing. Invalidate the whole
        # run rather than retrying a partially completed grant.
        self.state = "INVALID"
        outputs = {}
        for name in sorted(self.participants):
            try:
                outputs[name] = self._outputs(name, self.participants[name].step(
                    time, self._graph["step_ms"], deepcopy(inputs[name])))
            except Exception:
                self._record_failure("PARTICIPANT_STEP", name)
                raise
        frame = {"sequence": self.index, "epoch": self.epoch, "start_ms": time,
                 "end_ms": time + self._graph["step_ms"], "inputs": inputs,
                 "outputs": outputs, "quality": "FUNCTIONAL_MODEL_OUTPUT",
                 "reverse_authority": False}
        self._prior = deepcopy(outputs)
        self._frames.append(deepcopy(frame))
        self.index += 1
        self.state = "COMPLETED" if self.index == self._graph["steps"] else "RUNNING"
        return deepcopy(frame)

    def report(self):
        if self.state != "COMPLETED":
            raise ValueError("only a completed graph can produce a result")
        record = {"schema": "zarc.cosim-graph-run/1", "graph_sha256": self.identity,
                  "clock": "SINGLE_LOGICAL_AUTHORITY", "routing": "PRIOR_OUTPUT",
                  "frames": deepcopy(self._frames), "scope": "FUNCTIONAL_GRAPH",
                  "external_interoperability": "NOT RUN", "acceptance": "NOT RUN"}
        return {"record": record, "record_sha256": sha256_object(record)}
