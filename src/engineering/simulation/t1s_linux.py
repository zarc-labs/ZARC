# SPDX-License-Identifier: Apache-2.0
"""Read-only Linux ethtool PLCA management for allocated local PHYs."""
from dataclasses import dataclass
import os
import re
import shutil
import subprocess

from .t1s_plca import Node, quality


@dataclass(frozen=True)
class Allocation:
    interface: str
    node_id: int


@dataclass(frozen=True)
class Config:
    node_id: int
    enabled: bool
    count: int | None
    to_timer: int
    burst_count: int


def interface_name(interface):
    if (type(interface) is not str
            or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,14}', interface) is None):
        raise ValueError('allocated interface name required')
    return interface


def fields(text, heading):
    if type(text) is not str or len(text) > 4096:
        raise ValueError('PLCA output bounds')
    lines = text.strip().splitlines()
    if not lines or lines[0].strip() != heading:
        raise ValueError('interface response mismatch')
    values = {}
    for line in lines[1:]:
        key, sep, value = line.strip().partition(':')
        if not sep or key in values:
            raise ValueError('duplicate or malformed PLCA field')
        values[key] = value.strip()
    return values


def parse_config(text, interface):
    value = fields(text, f'PLCA settings for {interface_name(interface)}:')
    enabled = value.get('Enabled')
    node = re.fullmatch(r'([0-9]{1,3}) \((coordinator|follower)\)', value.get('local node ID', ''))
    timer = re.fullmatch(r'([0-9]{1,3}) BT', value.get('TO timer', ''))
    burst = re.fullmatch(r'([0-9]{1,3}) \((enabled|disabled)\)', value.get('Burst count', ''))
    if enabled not in ('Yes', 'No') or not node or not timer or not burst:
        raise ValueError('unsupported PLCA configuration fields')
    identifier = int(node[1])
    if not 0 <= identifier <= 254 or (node[2] == 'coordinator') != (identifier == 0):
        raise ValueError('node role mismatch')
    count = None
    if identifier == 0:
        count_text = value.get('Node count', '')
        if re.fullmatch(r'[0-9]{1,3}', count_text) is None:
            raise ValueError('missing coordinator count')
        count = int(count_text)
        if not 1 <= count <= 255:
            raise ValueError('coordinator count range')
    # The follower count is ignored by its PHY; do not infer segment size from it.
    if not 1 <= int(timer[1]) <= 255 or not 0 <= int(burst[1]) <= 255:
        raise ValueError('timer or burst bounds')
    if (burst[2] == 'disabled') != (int(burst[1]) == 0):
        raise ValueError('burst status mismatch')
    return Config(identifier, enabled == 'Yes', count, int(timer[1]), int(burst[1]))


def parse_status(text, interface):
    value = fields(text, f'PLCA status of {interface_name(interface)}:').get('Status')
    if value not in ('on', 'off'):
        raise ValueError('PLCA beacon status unavailable')
    return value == 'on'


def read(interface):
    """Fixed management GET operations; no SET, shell, or interface mutation."""
    interface_name(interface)
    binary = shutil.which('ethtool')
    if not binary:
        raise RuntimeError('ethtool unavailable')
    def get(command):
        return subprocess.run([binary, command, interface], capture_output=True,
                              text=True, timeout=2, check=True,
                              env={**os.environ, 'LC_ALL': 'C'}).stdout
    before = parse_config(get('--get-plca-cfg'), interface)
    beacon = parse_status(get('--get-plca-status'), interface)
    after = parse_config(get('--get-plca-cfg'), interface)
    if before != after:
        raise ValueError('PLCA configuration changed during sample')
    return before, beacon


def poll(allocations, *, to_timer):
    """Selected contiguous 2–8 local node segment, no burst mode.

    Availability is local PHY beacon status, not proof of every remote peer.
    """
    if (type(allocations) is not tuple or not 2 <= len(allocations) <= 8
            or type(to_timer) is not int or not 1 <= to_timer <= 255):
        raise ValueError('unsupported selected segment')
    for allocation in allocations:
        if type(allocation) is not Allocation or type(allocation.node_id) is not int:
            raise ValueError('allocated node required')
        interface_name(allocation.interface)
    n = len(allocations)
    if ({a.node_id for a in allocations} != set(range(n))
            or len({a.interface for a in allocations}) != n):
        raise ValueError('duplicate interface or node allocation mismatch')
    expected = tuple(Node(i, n, True, True) for i in range(n))
    actual = []
    for allocation in allocations:
        try:
            cfg, beacon = read(allocation.interface)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            continue
        if (cfg.node_id != allocation.node_id or cfg.to_timer != to_timer
                or cfg.burst_count != 0 or (cfg.node_id == 0 and cfg.count != n)):
            continue
        actual.append(Node(cfg.node_id, n, cfg.enabled, beacon))
    # A missing/mismatched coordinator invalidates the segment allocation.
    if not any(a.id == 0 and a.enabled and a.beacon_detected for a in actual):
        return {i: 'UNAVAILABLE' for i in range(n)}
    # Bracket the multi-PHY observation with a second coordinator sample.
    # This still proves local readback only, not simultaneous physical timing.
    coordinator = next(a for a in allocations if a.node_id == 0)
    try:
        cfg, beacon = read(coordinator.interface)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        return {i: 'UNAVAILABLE' for i in range(n)}
    if cfg != Config(0, True, n, to_timer, 0) or not beacon:
        return {i: 'UNAVAILABLE' for i in range(n)}
    return quality(expected, tuple(actual))
