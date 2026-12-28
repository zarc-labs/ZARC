# SPDX-License-Identifier: Apache-2.0
"""Read-only Linux TAPRIO schedule verification for an allocated interface."""
import json
import re
import shutil
import subprocess

from .tsn_gate import GateSchedule, integer


def number(value):
    if type(value) is int:
        return integer(value, 0, 0xffffffff)
    if type(value) is str and re.fullmatch(r'0x[0-9a-fA-F]{1,8}', value):
        return int(value, 16)
    raise ValueError('unsupported numeric representation')


def verify(raw, schedule, priority_map, queues):
    """Exact selected software-gate profile; no pending or offloaded schedule."""
    if type(raw) is not str or len(raw) > 65536 or type(schedule) is not GateSchedule:
        raise ValueError('qdisc observation bounds')
    if (type(priority_map) is not tuple or len(priority_map) != 16
            or any(type(x) is not int or not 0 <= x < schedule.classes for x in priority_map)
            or type(queues) is not tuple or len(queues) != schedule.classes):
        raise ValueError('allocated queue mapping required')
    queue_ids = set()
    for pair in queues:
        if type(pair) is not tuple or len(pair) != 2:
            raise ValueError('invalid queue range')
        offset, count = pair
        integer(offset, 0, 255)
        integer(count, 1, 256 - offset)
        ids = set(range(offset, offset + count))
        if ids & queue_ids:
            raise ValueError('overlapping queue ranges')
        queue_ids |= ids
    def unique(pairs):
        record = {}
        for key, value in pairs:
            if key in record:
                raise ValueError('duplicate TAPRIO JSON field')
            record[key] = value
        return record
    records = json.loads(raw, object_pairs_hook=unique)
    if type(records) is not list or len(records) > 256 or any(type(x) is not dict for x in records):
        raise ValueError('qdisc inventory')
    roots = [x for x in records if x.get('root') is True]
    if len(roots) != 1 or roots[0].get('kind') != 'taprio':
        return False
    options = roots[0].get('options')
    if type(options) is not dict or 'admin' in options:
        return False
    expected_queues = [{'offset': offset, 'count': count} for offset, count in queues]
    if (type(options.get('tc')) is not int or options.get('tc') != schedule.classes or options.get('map') != list(priority_map)
            or options.get('queues') != expected_queues
            or options.get('clockid') not in ('TAI', 'CLOCK_TAI')
            or number(options.get('flags', 0)) != 0
            or options.get('base_time') != schedule.base_ns
            or options.get('cycle_time') != schedule.cycle
            or options.get('cycle_time_extension', 0) != 0):
        return False
    entries = options.get('schedule')
    if type(entries) is not list or len(entries) != len(schedule.entries):
        return False
    for i, (actual, expected) in enumerate(zip(entries, schedule.entries)):
        if (type(actual) is not dict or actual.get('index', i) != i
                or actual.get('cmd') != 'S'
                or number(actual.get('gatemask')) != expected.mask
                or actual.get('interval') != expected.duration_ns):
            return False
    return True


def observe(interface, schedule, priority_map, queues):
    """Run only the read-only tc show command; never change a qdisc."""
    if (type(interface) is not str
            or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,14}', interface) is None):
        raise ValueError('allocated interface required')
    tc = shutil.which('tc')
    if not tc:
        return False
    try:
        result = subprocess.run([tc, '-j', '-d', 'qdisc', 'show', 'dev', interface],
                                capture_output=True, text=True, timeout=3, check=True)
        return verify(result.stdout, schedule, priority_map, queues)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
