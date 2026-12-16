# SPDX-License-Identifier: Apache-2.0
"""Selected read-only UDS service over the actual isolated kernel ISO-TP binding."""
from .communication_isotp import MAX_PAYLOAD, open_pair, payload, virtual_interface
from .diagnostic_uds import ReadOnlyUDS


def exchange():
    """Only fixed synthetic identifiers, catalog and local test authority."""
    record = bytes(range(64))
    endpoint = ReadOnlyUDS({0x1234: record})
    cases = (
        (b'\x22\x12\x34', True, b'\x62\x12\x34' + record),
        (b'\x22\x00\x01', True, b'\x7f\x22\x31'),
        (b'\x22\x12\x34', False, b'\x7f\x22\x33'),
        (b'\x2e', True, b'\x7f\x2e\x11'),
    )
    observations = []
    with open_pair() as (tester, ecu, index):
        for request, authority, expected in cases:
            if virtual_interface() != index:
                raise RuntimeError('virtual interface changed')
            if tester.send(payload(request)) != len(request):
                raise RuntimeError('diagnostic request incomplete')
            actual = payload(ecu.recv(MAX_PAYLOAD + 1))
            if actual != request:
                raise RuntimeError('diagnostic request mismatch')
            # Authority is allocated by the fixture owner, never by wire data.
            response = payload(endpoint.exchange(actual, authorized=authority))
            if ecu.send(response) != len(response):
                raise RuntimeError('diagnostic response incomplete')
            result = payload(tester.recv(MAX_PAYLOAD + 1))
            if result != expected:
                raise RuntimeError('diagnostic response mismatch')
            observations.append({'request_bytes': len(request),
                                 'response_bytes': len(result), 'sid': result[0]})
    return {'transport': 'LINUX_ISOTP_VCAN', 'observations': observations,
            'catalog': 'zarc-uds-readonly/1', 'acceptance': 'NOT RUN'}
