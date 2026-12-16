# SPDX-License-Identifier: Apache-2.0
"""Deterministic software traffic shaper for a selected logical zonal workload."""
from collections import deque
from dataclasses import dataclass
import re

MAX_CLASSES = 128
MAX_ITEMS = 4096
MAX_BYTES = 16 * 1024 * 1024
MAX_TICK = (1 << 63) - 1


def bound(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError('numeric allocation bounds')
    return value


def name(value):
    if type(value) is not str or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}', value) is None:
        raise ValueError('allocated identity required')
    return value


@dataclass(frozen=True)
class TrafficClass:
    interface: str
    application: str
    profile: str
    direction: str
    traffic_class: str
    bytes_per_tick: int
    queue_items: int
    queue_bytes: int
    deadline_ticks: int

    def __post_init__(self):
        for v in (self.interface, self.application, self.profile, self.traffic_class):
            name(v)
        if self.direction not in ('rx', 'tx'):
            raise ValueError('direction required')
        bound(self.bytes_per_tick, 1, MAX_BYTES)
        bound(self.queue_items, 1, MAX_ITEMS)
        bound(self.queue_bytes, 1, MAX_BYTES)
        bound(self.deadline_ticks, 1, MAX_TICK)

    @property
    def key(self):
        return (self.interface, self.application, self.profile, self.direction, self.traffic_class)


class Scheduler:
    """No borrowing between reservations. Drop-new on congestion, drop expired head.
    Each advance is one logical service tick; wire bytes include owner-allocated overhead.
    """
    def __init__(self, classes, capacities, *, tick_ns, workload):
        bound(tick_ns, 1, MAX_TICK)
        name(workload)
        if type(classes) is not tuple or not 1 <= len(classes) <= MAX_CLASSES or type(capacities) is not dict:
            raise ValueError('bounded traffic inventory')
        self._states = {}
        reserved = {}
        self.tick_ns, self.workload, self.tick = tick_ns, workload, 0
        for c in classes:
            if type(c) is not TrafficClass or c.key in self._states:
                raise ValueError('duplicate or invalid traffic class')
            link = c.interface, c.direction
            reserved[link] = reserved.get(link, 0) + c.bytes_per_tick
            self._states[c.key] = dict(config=c, queue=deque(), used=0, high_items=0, high_bytes=0,
                                      full=0, expired=0, oversize=0, sent=0, sent_bytes=0, max_delay=0)
        if set(reserved) != set(capacities) or any(v > bound(capacities[k], 1, MAX_BYTES) for k,v in reserved.items()):
            raise ValueError('link allocation oversubscribed')
        if sum(c.queue_items for c in classes) > MAX_ITEMS or sum(c.queue_bytes for c in classes) > MAX_BYTES:
            raise ValueError('aggregate queue bounds exceeded')

    def offer(self, key, payload, wire_bytes):
        if key not in self._states:
            raise ValueError('unallocated traffic class')
        if type(payload) is not bytes or not payload:
            raise ValueError('immutable frame payload required')
        bound(wire_bytes, len(payload), MAX_BYTES)
        s = self._states[key]
        c = s['config']
        if wire_bytes > c.bytes_per_tick or wire_bytes > c.queue_bytes:
            s['oversize'] += 1
            return 'OVERSIZE'
        if len(s['queue']) >= c.queue_items or wire_bytes > c.queue_bytes - s['used']:
            s['full'] += 1
            return 'FULL'
        s['queue'].append((self.tick, payload, wire_bytes))
        s['used'] += wire_bytes
        s['high_items'] = max(s['high_items'], len(s['queue']))
        s['high_bytes'] = max(s['high_bytes'], s['used'])
        return 'OK'

    def advance(self, tick):
        bound(tick, 1, MAX_TICK)
        if tick != self.tick + 1:
            raise ValueError('advance exactly one service tick')
        self.tick = tick
        deliveries = []
        for key, s in sorted(self._states.items()):
            c = s['config']
            left = c.bytes_per_tick
            while s['queue']:
                offered, payload, wire_bytes = s['queue'][0]
                age = tick - offered
                if age > c.deadline_ticks:
                    s['expired'] += 1
                elif wire_bytes <= left:
                    left -= wire_bytes
                    s['sent'] += 1
                    s['sent_bytes'] += wire_bytes
                    s['max_delay'] = max(s['max_delay'], age)
                    deliveries.append((key, payload, age))
                else:
                    break
                s['queue'].popleft()
                s['used'] -= wire_bytes
        return tuple(deliveries)

    def report(self):
        return dict(workload=self.workload, tick_ns=self.tick_ns, ticks=self.tick,
                    clock='LOGICAL_TICK', measurement_uncertainty_ns=None,
                    acceptance='NOT RUN', classes=[
                        dict(key=key, budget_bytes_per_tick=s['config'].bytes_per_tick,
                             deadline_ticks=s['config'].deadline_ticks,
                             queue_item_limit=s['config'].queue_items, queue_byte_limit=s['config'].queue_bytes,
                             items=len(s['queue']), bytes=s['used'],
                             **{k:s[k] for k in ('high_items','high_bytes','full','expired','oversize',
                                                  'sent','sent_bytes','max_delay')})
                        for key,s in sorted(self._states.items())])
