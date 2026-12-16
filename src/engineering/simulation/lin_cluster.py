# SPDX-License-Identifier: Apache-2.0
"""In-process LIN cluster reference with explicit node and lifecycle ownership."""
from dataclasses import dataclass

from .lin import (
    FrameProfile, ScheduleSlot, SlotResponse, SlotResult, SlotStatus,
    _bounded_tuple, encode_frame, execute_schedule,
)


MAX_CLUSTER_NODES = 64
MAX_CLUSTER_BINDINGS = 62
MAX_NODE_NAME = 64


def _node_name(value):
    return (isinstance(value, str) and 1 <= len(value) <= MAX_NODE_NAME
            and bool(value.strip()) and value == value.strip())


@dataclass(frozen=True)
class ClusterBinding:
    profile: FrameProfile
    publisher: str
    subscribers: tuple[str, ...]

    def __post_init__(self):
        if not isinstance(self.profile, FrameProfile):
            raise ValueError("invalid frame profile")
        if not _node_name(self.publisher):
            raise ValueError("invalid publisher")
        if (type(self.subscribers) is not tuple
                or len(self.subscribers) >= MAX_CLUSTER_NODES
                or not all(_node_name(node) for node in self.subscribers)
                or len(set(self.subscribers)) != len(self.subscribers)
                or self.publisher in self.subscribers):
            raise ValueError("invalid subscribers")


@dataclass(frozen=True)
class ClusterDelivery:
    result: SlotResult
    subscribers: tuple[str, ...]


class LinCluster:
    """Abstract cluster policy, without native bus or electrical timing claims."""

    def __init__(self, controller, nodes, bindings):
        nodes = _bounded_tuple(nodes, MAX_CLUSTER_NODES, "cluster nodes")
        bindings = _bounded_tuple(bindings, MAX_CLUSTER_BINDINGS, "cluster bindings")
        if (not _node_name(controller) or not all(_node_name(node) for node in nodes)
                or len(set(nodes)) != len(nodes) or controller not in nodes):
            raise ValueError("invalid cluster nodes")
        if not bindings or not all(isinstance(item, ClusterBinding) for item in bindings):
            raise ValueError("invalid cluster bindings")
        self._nodes = frozenset(nodes)
        self._controller = controller
        self._bindings = {item.profile.frame_id: item for item in bindings}
        if len(self._bindings) != len(bindings):
            raise ValueError("duplicate frame publisher")
        for item in bindings:
            if not {item.publisher, *item.subscribers} <= self._nodes:
                raise ValueError("unknown cluster node")
        self._pending = {}
        self._awake = True
        self._time_ns = 0

    @property
    def awake(self):
        return self._awake

    @property
    def time_ns(self):
        return self._time_ns

    def _require_controller(self, node):
        if node != self._controller:
            raise ValueError("controller role required")

    def _require_awake(self):
        if not self._awake:
            raise ValueError("cluster asleep")

    def _binding(self, frame_id):
        if type(frame_id) is not int or frame_id not in self._bindings:
            raise ValueError("unconfigured frame")
        return self._bindings[frame_id]

    def publish(self, node, frame_id, payload):
        """Queue one fresh response; do not silently replace unconsumed data."""
        self._require_awake()
        item = self._binding(frame_id)
        if node != item.publisher:
            raise ValueError("publisher role required")
        if frame_id in self._pending:
            raise ValueError("response already pending")
        self._pending[frame_id] = encode_frame(item.profile, payload)

    def run_slot(self, node, frame_id, duration_ns, arrival_ns=0):
        self._require_controller(node)
        self._require_awake()
        item = self._binding(frame_id)
        slot = ScheduleSlot(item.profile, duration_ns)
        if type(arrival_ns) is not int or not 0 <= arrival_ns < 2**63:
            raise ValueError("invalid arrival offset")
        frame = self._pending.get(frame_id)
        response = None if frame is None else SlotResponse(arrival_ns, frame)
        result, = execute_schedule((slot,), (response,), self._time_ns)
        self._pending.pop(frame_id, None)
        self._time_ns += duration_ns
        recipients = item.subscribers if result.status is SlotStatus.RECEIVED else ()
        return ClusterDelivery(result, recipients)

    def sleep(self, node):
        """Controller-requested abstract sleep; invalidate pending responses."""
        self._require_controller(node)
        self._pending.clear()
        self._awake = False

    def wake(self, node):
        """A configured node can request abstract wake, not a physical pulse."""
        if not _node_name(node) or node not in self._nodes:
            raise ValueError("unknown cluster node")
        self._awake = True
