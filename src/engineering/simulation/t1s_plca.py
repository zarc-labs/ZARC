# SPDX-License-Identifier: Apache-2.0
"""Read-only admission of a selected contiguous PLCA node profile."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Node:
    id: int
    count: int
    enabled: bool
    beacon_detected: bool


def admit(nodes):
    if type(nodes) is not tuple or not 2 <= len(nodes) <= 8:
        raise ValueError('selected segment supports 2 to 8 nodes')
    n = len(nodes)
    seen = set()
    for node in nodes:
        if (type(node) is not Node or type(node.id) is not int
                or not 0 <= node.id < n or node.id in seen
                or type(node.count) is not int or node.count != n
                or node.enabled is not True or type(node.beacon_detected) is not bool):
            raise ValueError('incompatible PLCA profile')
        seen.add(node.id)
    return tuple(sorted(nodes, key=lambda node: node.id))


def quality(configured, observed):
    config = admit(configured)
    if type(observed) is not tuple or len(observed) > len(config):
        raise ValueError('invalid observation inventory')
    by_id = {}
    for node in observed:
        if (type(node) is not Node or type(node.id) is not int
                or not 0 <= node.id < len(config) or node.id in by_id
                or type(node.enabled) is not bool or type(node.beacon_detected) is not bool
                or type(node.count) is not int or node.count != len(config)):
            raise ValueError('observed configuration mismatch')
        by_id[node.id] = node
    return {node.id: ('AVAILABLE' if node.id in by_id and by_id[node.id].enabled
                       and by_id[node.id].beacon_detected else 'UNAVAILABLE')
            for node in config}
