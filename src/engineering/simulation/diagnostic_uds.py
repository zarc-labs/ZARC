# SPDX-License-Identifier: Apache-2.0
"""Offline, single-DID synthetic UDS service candidate; no vehicle I/O."""
import hashlib
import json
from types import MappingProxyType

MAX_RECORD = 64
CATALOG_VERSION = 'zarc-uds-readonly/1'
DESCRIPTOR_SCHEMA = 'zarc.uds-catalog-descriptor/1'
MAX_DTC_MAPPINGS = 32
MAX_DTC = 0xffffff
# Response semantics declared by this candidate; descriptive keys only, no
# specification text reproduced.
NEGATIVE_RESPONSES = {
    0x11: 'unsupported_service',
    0x13: 'invalid_request_length',
    0x31: 'request_out_of_range',
    0x33: 'security_access_denied',
}


class ReadOnlyUDS:
    """Immutable catalog, explicit caller authority and fail-closed service scope."""

    def __init__(self, records, dtc_map=None):
        if type(records) is not dict or not 1 <= len(records) <= 32:
            raise ValueError('catalog size')
        for did, data in records.items():
            if (type(did) is not int or not 0 <= did <= 65535
                    or type(data) is not bytes or not 1 <= len(data) <= MAX_RECORD):
                raise ValueError('catalog record')
        self.records = MappingProxyType(dict(records))
        if dtc_map is None:
            dtc_map = {}
        if type(dtc_map) is not dict or len(dtc_map) > MAX_DTC_MAPPINGS:
            raise ValueError('dtc mapping size')
        for dtc, did in dtc_map.items():
            if (type(dtc) is not int or not 0 <= dtc <= MAX_DTC
                    or type(did) is not int or did not in self.records):
                raise ValueError('dtc mapping')
        self.dtc_mappings = MappingProxyType(dict(dtc_map))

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

    def dtc_mapping(self, dtc):
        """Return the identifier bound to a diagnostic code, or None."""
        if type(dtc) is not int or not 0 <= dtc <= MAX_DTC:
            raise ValueError('invalid diagnostic code')
        return self.dtc_mappings.get(dtc)

    def catalog_descriptor(self):
        """Machine-readable, versioned and digest-bound catalog export.

        The descriptor binds every identifier and diagnostic-code mapping to
        the recorded data digest so an external tester input can verify that
        it matches the catalog. Approval of the descriptor and independent
        tester execution remain outside this candidate.
        """
        descriptor = {
            'schema': DESCRIPTOR_SCHEMA,
            'catalog_version': CATALOG_VERSION,
            'scope': 'offline_single_endpoint_readonly',
            'services': ({
                'service': 0x22,
                'request_length': 3,
                'response_prefix': 0x62,
                'identifiers': sorted(self.records),
            },),
            'negative_responses': dict(NEGATIVE_RESPONSES),
            'identifiers': {
                did: {'length': len(data),
                      'sha256': hashlib.sha256(data).hexdigest()}
                for did, data in sorted(self.records.items())
            },
            'dtc_mappings': {
                dtc: {'did': did,
                      'sha256': hashlib.sha256(self.records[did]).hexdigest()}
                for dtc, did in sorted(self.dtc_mappings.items())
            },
            'acceptance': 'NOT RUN',
            'independent_tester': 'NOT RUN',
        }
        canonical = json.dumps(descriptor, sort_keys=True,
                               separators=(',', ':')).encode('utf-8')
        descriptor['descriptor_sha256'] = hashlib.sha256(canonical).hexdigest()
        return descriptor
