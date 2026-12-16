# SPDX-License-Identifier: Apache-2.0
"""Selected software zonal endpoint boundary with isolated queues and epochs."""
from collections import deque
from dataclasses import dataclass
import re

MAX_ENDPOINTS = 128
MAX_ITEMS = 4096
MAX_BYTES = 16 * 1024 * 1024
MAX_GENERATION = (1 << 63) - 1


def identity(value):
    if type(value) is not str or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}', value) is None:
        raise ValueError('allocated endpoint identity required')
    return value


def bounded(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError('allocation bounds')
    return value


@dataclass(frozen=True)
class Allocation:
    endpoint: str
    domain: str
    items: int
    bytes: int

    def __post_init__(self):
        identity(self.endpoint)
        identity(self.domain)
        bounded(self.items, 1, MAX_ITEMS)
        bounded(self.bytes, 1, MAX_BYTES)


class Endpoints:
    """Single serialized owner; no physical resource or scheduler claim."""
    def __init__(self, allocations, *, total_items, total_bytes):
        bounded(total_items, 1, MAX_ITEMS)
        bounded(total_bytes, 1, MAX_BYTES)
        if type(allocations) is not tuple or not 1 <= len(allocations) <= MAX_ENDPOINTS:
            raise ValueError('bounded endpoint inventory required')
        self._states = {}
        for a in allocations:
            if type(a) is not Allocation or a.endpoint in self._states:
                raise ValueError('invalid or duplicate allocation')
            self._states[a.endpoint] = dict(allocation=a, epoch=0, online=False,
                                            queue=deque(), used=0, high_items=0, high_bytes=0)
        if sum(a.items for a in allocations) > total_items or sum(a.bytes for a in allocations) > total_bytes:
            raise ValueError('exclusive endpoint reservations exceed total budget')

    def _state(self, endpoint):
        identity(endpoint)
        if endpoint not in self._states:
            raise ValueError('unknown endpoint')
        return self._states[endpoint]

    def connect(self, endpoint, domain, *, approved):
        state = self._state(endpoint)
        if approved is not True or identity(domain) != state['allocation'].domain:
            raise ValueError('endpoint recovery authority required')
        if state['online'] or state['epoch'] == MAX_GENERATION:
            raise ValueError('recovery unavailable')
        state['epoch'] += 1
        state['online'] = True
        return state['epoch']

    def lose(self, endpoint, domain, epoch):
        state = self._state(endpoint)
        bounded(epoch, 1, MAX_GENERATION)
        if identity(domain) != state['allocation'].domain or not state['online'] or epoch != state['epoch']:
            return False
        state['online'] = False
        state['queue'].clear()
        state['used'] = 0
        return True

    def offer(self, endpoint, domain, epoch, payload):
        state = self._state(endpoint)
        bounded(epoch, 1, MAX_GENERATION)
        if identity(domain) != state['allocation'].domain:
            return 'DENIED'
        if not state['online'] or epoch != state['epoch']:
            return 'UNAVAILABLE'
        if type(payload) is not bytes or not payload:
            raise ValueError('immutable bounded message required')
        a = state['allocation']
        if len(state['queue']) >= a.items or len(payload) > a.bytes - state['used']:
            return 'FULL'
        state['queue'].append(payload)
        state['used'] += len(payload)
        state['high_items'] = max(state['high_items'], len(state['queue']))
        state['high_bytes'] = max(state['high_bytes'], state['used'])
        return 'OK'

    def take(self, endpoint, domain, epoch):
        state = self._state(endpoint)
        bounded(epoch, 1, MAX_GENERATION)
        if identity(domain) != state['allocation'].domain:
            return 'DENIED', None
        if not state['online'] or state['epoch'] != epoch:
            return 'UNAVAILABLE', None
        if not state['queue']:
            return 'EMPTY', None
        value = state['queue'].popleft()
        state['used'] -= len(value)
        return 'OK', value

    def snapshot(self):
        return {key: dict(domain=s['allocation'].domain, epoch=s['epoch'], online=s['online'],
                          items=len(s['queue']), bytes=s['used'], high_items=s['high_items'],
                          high_bytes=s['high_bytes'], item_limit=s['allocation'].items,
                          byte_limit=s['allocation'].bytes)
                for key, s in sorted(self._states.items())}
