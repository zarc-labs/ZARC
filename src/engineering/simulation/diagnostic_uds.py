# SPDX-License-Identifier: Apache-2.0
"""Offline, single-DID synthetic UDS service candidate; no vehicle I/O."""
from types import MappingProxyType

MAX_RECORD = 64
CATALOG_VERSION = 'zarc-uds-readonly/1'


class ReadOnlyUDS:
    """Immutable catalog, explicit caller authority and fail-closed service scope."""

    def __init__(self, records):
        if type(records) is not dict or not 1 <= len(records) <= 32:
            raise ValueError('catalog size')
        for did, data in records.items():
            if (type(did) is not int or not 0 <= did <= 65535
                    or type(data) is not bytes or not 1 <= len(data) <= MAX_RECORD):
                raise ValueError('catalog record')
        self.records = MappingProxyType(dict(records))

    def exchange(self, request, *, authorized):
        if type(request) is not bytes or not 1 <= len(request) <= 65:
            raise ValueError('request size')
        sid = request[0]
        if authorized is not True:
            return bytes((0x7f, sid, 0x33))
        if sid != 0x22:
            return bytes((0x7f, sid, 0x11))
        if len(request) != 3:
            return bytes((0x7f, sid, 0x13))
        data = self.records.get(int.from_bytes(request[1:], 'big'))
        if data is None:
            return bytes((0x7f, sid, 0x31))
        return b'\x62' + request[1:] + data
