# SPDX-License-Identifier: Apache-2.0
"""Read-only local LinuxPTP management provider for a selected follower."""
from dataclasses import dataclass
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from .gptp_quality import ClockQuality, integer, LIMIT


@dataclass(frozen=True)
class Sample:
    grandmaster: str
    offset_ns: int
    ingress_time: int
    follower: bool


def parse(output):
    if type(output) is not str or len(output) > 16384:
        raise ValueError('management response bounds')
    blocks = {}
    active = None
    wanted = {'PORT_DATA_SET': {'portState'},
              'TIME_STATUS_NP': {'master_offset', 'ingress_time', 'gmPresent', 'gmIdentity'}}
    for line in output.splitlines():
        if 'RESPONSE MANAGEMENT ' in line:
            active = line.rsplit('RESPONSE MANAGEMENT ', 1)[1].strip()
            if active not in wanted or active in blocks:
                raise ValueError('unexpected or duplicate management response')
            blocks[active] = {}
            continue
        parts = line.split()
        if active is not None and len(parts) == 2 and parts[0] in wanted[active]:
            if parts[0] in blocks[active]:
                raise ValueError('duplicate management field')
            blocks[active][parts[0]] = parts[1]
    if set(blocks) != set(wanted) or any(set(blocks[k]) != fields for k, fields in wanted.items()):
        raise ValueError('incomplete management response')
    p, t = blocks['PORT_DATA_SET'], blocks['TIME_STATUS_NP']
    gm = t['gmIdentity'].lower()
    if re.fullmatch(r'[0-9a-f]{6}\.[0-9a-f]{4}\.[0-9a-f]{6}', gm) is None:
        raise ValueError('invalid grandmaster identity')
    if t['gmPresent'] not in ('true', 'false'):
        raise ValueError('unknown grandmaster presence')
    for field in ('master_offset', 'ingress_time'):
        if re.fullmatch(r'-?[0-9]{1,19}', t[field]) is None:
            raise ValueError('invalid time field')
    offset = integer(int(t['master_offset']), -LIMIT)
    ingress = integer(int(t['ingress_time']))
    return Sample(gm.replace('.', ''), offset, ingress,
                  p['portState'] in ('SLAVE', 'CLIENT') and t['gmPresent'] == 'true' and ingress > 0)


def read_status(socket_path, *, domain, transport_specific):
    """Fixed GET requests via explicitly allocated local Unix management socket."""
    integer(domain, 0, 127)
    integer(transport_specific, 0, 1)
    if type(socket_path) is not str or not Path(socket_path).is_absolute():
        raise ValueError('absolute management socket required')
    destination = Path(socket_path).resolve(strict=True)
    if not destination.is_socket():
        raise ValueError('local management socket required')
    pmc = shutil.which('pmc')
    if not pmc:
        raise RuntimeError('LinuxPTP management client unavailable')
    with TemporaryDirectory(prefix='zarc-pmc-') as directory:
        command = [pmc, '-u', '-b', '0', '-d', str(domain), '-t', str(transport_specific),
                   '-s', str(destination), '-i', str(Path(directory) / 'client'),
                   'GET PORT_DATA_SET', 'GET TIME_STATUS_NP']
        result = subprocess.run(command, capture_output=True, text=True, timeout=3, check=True)
    return parse(result.stdout)


def poll(clock, *, tick, socket_path, domain, transport_specific,
         uncertainty_ns, measurement_age_ns):
    """Uncertainty and measurement age must be provided by trusted external evidence."""
    if type(clock) is not ClockQuality:
        raise ValueError('clock-quality instance required')
    if uncertainty_ns is None or measurement_age_ns is None:
        return clock.invalidate(tick)
    integer(uncertainty_ns)
    integer(measurement_age_ns)
    try:
        sample = read_status(socket_path, domain=domain, transport_specific=transport_specific)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        return clock.invalidate(tick)
    return clock.observe(tick, sample.grandmaster, sample.offset_ns, uncertainty_ns,
                         locked=sample.follower, measurement_age_ns=measurement_age_ns)
