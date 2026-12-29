# SPDX-License-Identifier: Apache-2.0
"""Selected passive CANopen CC heartbeat observation; never sends NMT commands."""
from dataclasses import dataclass
from ._utilities import require_bounded_integer

STATES = {0: 'BOOTUP', 4: 'STOPPED', 5: 'OPERATIONAL', 127: 'PRE_OPERATIONAL'}
MAX_TICK = 2**63 - 1


def integer(value, low, high):
    return require_bounded_integer(value, low, high, 'integer range')


def decode(identifier, payload):
    integer(identifier, 0x701, 0x77f)
    if type(payload) is not bytes or len(payload) != 1 or payload[0] not in STATES:
        raise ValueError('unsupported heartbeat or boot-up')
    return identifier - 0x700, STATES[payload[0]]


@dataclass(frozen=True)
class Observation:
    state: str
    generation: int
    age_ms: int | None


class Monitor:
    def __init__(self, nodes):
        if type(nodes) is not dict or not 1 <= len(nodes) <= 127:
            raise ValueError('node inventory')
        self._limits = {integer(node, 1, 127): integer(period, 1, 60000)
                        for node, period in nodes.items()}
        self._last = {}
        self._generations = dict.fromkeys(self._limits, 0)
        self._tick = 0

    def observe(self, identifier, payload, tick):
        node, state = decode(identifier, payload)
        integer(tick, self._tick, MAX_TICK)
        if node not in self._limits:
            raise ValueError('node not admitted')
        previous = self._last.get(node)
        if previous is not None and tick <= previous[0]:
            raise ValueError('duplicate or stale observation')
        if state == 'BOOTUP':
            self._generations[node] += 1
        self._last[node] = (tick, state)
        self._tick = tick
        return self.status(node, tick)

    def status(self, node, tick):
        integer(node, 1, 127)
        integer(tick, self._tick, MAX_TICK)
        if node not in self._limits:
            raise ValueError('node not admitted')
        self._tick = tick
        previous = self._last.get(node)
        generation = self._generations[node]
        if previous is None:
            return Observation('UNAVAILABLE', generation, None)
        age = tick - previous[0]
        state = previous[1] if age < self._limits[node] else 'UNAVAILABLE'
        return Observation(state, generation, age)


@dataclass(frozen=True)
class PdoSample:
    node: int
    generation: int
    tick: int
    value: int


def observe_tpdo1(monitor, identifier, payload, tick):
    """Selected predefined TPDO1 mapping of an unsigned little-endian 16-bit value."""
    if type(monitor) is not Monitor:
        raise ValueError('monitor: heartbeat monitor required; expected a Monitor instance, because '
                         'its node heartbeat state is what admits this TPDO1 sample')
    integer(identifier, 0x181, 0x1ff)
    if type(payload) is not bytes or len(payload) != 2:
        raise ValueError('payload: unsupported TPDO1 mapping; expected the 2 bytes of the selected '
                         'predefined unsigned 16-bit little-endian object')
    node = identifier - 0x180
    state = monitor.status(node, tick)
    if state.state != 'OPERATIONAL':
        raise ValueError('PDO outside operational heartbeat')
    return PdoSample(node, state.generation, tick, int.from_bytes(payload, 'little'))


def exchange_virtual():
    """Observe synthetic heartbeat and TPDO on two dedicated virtual CAN sockets."""
    import socket
    from struct import Struct
    from .communication_socketcan import CAN_SFF_DATA_MASK, INTERFACE, virtual_interface

    index = virtual_interface()
    layout = Struct('=IB3x8s')
    monitor = Monitor({1: 100})
    observations = []
    with socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as source, \
            socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as sink:
        for peer in (source, sink):
            peer.settimeout(2)
            peer.bind((INTERFACE,))
        # Only the selected node's heartbeat and first transmit PDO.
        sink.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FILTER,
                        Struct('=IIII').pack(0x701, CAN_SFF_DATA_MASK, 0x181, CAN_SFF_DATA_MASK))
        def receive(identifier, data):
            if virtual_interface() != index:
                raise RuntimeError('virtual interface changed')
            frame = layout.pack(identifier, len(data), data)
            if source.send(frame) != len(frame):
                raise RuntimeError('incomplete fixture frame')
            raw = sink.recv(layout.size + 1)
            if len(raw) != layout.size:
                raise ValueError('classical CAN frame required')
            observed_id, length, payload = layout.unpack(raw)
            if observed_id != identifier or length > 8 or payload[:length] != data:
                raise ValueError('unexpected CANopen fixture frame')
            return observed_id, payload[:length]
        for tick, state in ((1, 0), (2, 127), (3, 5)):
            identifier, data = receive(0x701, bytes((state,)))
            observation = monitor.observe(identifier, data, tick)
            observations.append(observation.state)
        identifier, data = receive(0x181, b'\x34\x12')
        value = observe_tpdo1(monitor, identifier, data, 4).value
        observations.append(monitor.status(1, 103).state)
        identifier, data = receive(0x701, b'\x00')
        restart = monitor.observe(identifier, data, 104)
        observations.append(restart.state)
    return {'transport': 'LINUX_CANOPEN_VCAN', 'states': observations,
            'pdo_value': value, 'generation': restart.generation,
            'acceptance': 'NOT RUN'}
