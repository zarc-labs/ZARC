# SPDX-License-Identifier: Apache-2.0
"""ZARC Edition 6 UDS service layer over ZARC's own OAIF 6 CAN binding subset.

What this module does: it implements a request/response subset of the Unified
Diagnostic Services message model -- services 0x10, 0x11, 0x22, 0x2e, 0x3e, 0x85
and 0x19 -- against a ZARC-owned session model, plus a segmented transport that
fragments and reassembles diagnostic payloads through the frame API of
``oaif6_can_binding`` (:func:`abi_frame` / :func:`verify_abi`). It builds
positive responses (``SID + 0x40``) and negative responses
(``0x7f, requested SID, NRC``) byte-for-byte, and it enforces an
addressing law (physical versus functional), a session admission law, a
response-suppression law (the sub-function ``0x80`` bit) and a
flow-control/sequence-number law for multi-frame messages up to and beyond the
0x1000-byte boundary.

Boundary, stated plainly: **no ECU exists here.** Both peers of every exchange
are ZARC code -- the :class:`UdsEndpoint` session model and the tester-side
readers in this module -- so the negative-response codes below are ZARC's own
reading of a standard ZARC cannot execute. Nothing in this module has been
observed on hardware, no real diagnostic tool has been connected, and no claim
is made that a third-party UDS server would agree with a single byte of the
tables. ``LANGUAGE.md:46`` states that mapping acceptance confers no native
protocol support; ``LANGUAGE.md:48`` declares UDS a read-only target, which is
why :func:`edition6_write_leg` refuses the write leg for an Edition 6 row. The
Edition 6 tuple is never hardcoded here: the caller passes the ledger row it
read, and :func:`edition6_did_binding` derives the identifier, datatype, unit
and meaning from it (or refuses naming what the row does not carry).

Timing law: ``p2_max`` and ``p2_star_max`` travel as *data* in the
:class:`P2Pair`, and every transport decision compares caller-supplied logical
ticks. This module imports no clock, never sleeps, and asserts no wall-clock
quantity, so it cannot flake on a loaded runner.
"""
from __future__ import annotations

import re

#: ``UdsRefusal`` is re-exported so callers have one import surface for the
#: service layer and its refusals.
from .oaif6_uds_transport import (MAX_MESSAGE, IsoTpReceiver,
                                   IsoTpSender, UdsRefusal, require)

NEGATIVE_RESPONSE_SID = 0x7F
POSITIVE_RESPONSE_OFFSET = 0x40
SUPPRESS_POSITIVE_BIT = 0x80
DIGITS = re.compile(r"[0-9]{1,5}")


#: Every negative-response code this module can actually emit, with the rule that
#: emits it. ``status`` separates the codes ZARC reads straight off the
#: ISO 14229-1 enumeration from the ones it places in a band the standard leaves
#: to the vehicle manufacturer -- ZARC cannot execute the standard, so that
#: distinction is recorded rather than smoothed over.
NRC_TABLE = {
    0x10: {"label": "generalReject", "status": "enumerated",
           "emitted_by": "a sub-function inside the reserved band of a known service"},
    0x11: {"label": "serviceNotSupported", "status": "enumerated",
           "emitted_by": "a service identifier outside the supported subset"},
    0x12: {"label": "subFunctionNotSupported", "status": "enumerated",
           "emitted_by": "a sub-function the service does not know in any session, and the"
                         " 0x80 suppression bit set on a service that is not suppressible"},
    0x13: {"label": "incorrectMessageLengthOrInvalidFormat", "status": "enumerated",
           "emitted_by": "a request whose length is not the length the service declares"},
    0x14: {"label": "responseTooLong", "status": "enumerated",
           "emitted_by": "a positive response larger than the negotiated P2 payload budget"},
    0x21: {"label": "busyRepeatRequest", "status": "enumerated",
           "emitted_by": "any request accepted while a 0x78 response-pending is unresolved"},
    0x22: {"label": "conditionsNotCorrect", "status": "enumerated",
           "emitted_by": "a known sub-function whose ZARC-side precondition is not met"},
    0x23: {"label": "requestSequenceError", "status": "enumerated",
           "emitted_by": "a session change or repeat request that breaks the pending order"},
    0x24: {"label": "noResponseFromSubnetComponent", "status": "enumerated",
           "emitted_by": "the DTC record component marked unreachable by the caller"},
    0x25: {"label": "failurePreventsExecutionOfRequestedAction", "status": "enumerated",
           "emitted_by": "a reset or a store write the model flags as physically prevented"},
    0x27: {"label": "insufficientSecurityAccess", "status": "zarc_reading",
           "emitted_by": "a record whose minimum security level is above the granted level"},
    0x31: {"label": "requestOutOfRange", "status": "enumerated",
           "emitted_by": "an identifier the store does not define, and an unknown record number"},
    0x33: {"label": "securityAccessDenied", "status": "enumerated",
           "emitted_by": "a protected record read with security level zero"},
    0x34: {"label": "authenticationRequired", "status": "enumerated",
           "emitted_by": "a write leg marked authenticated on an unauthenticated endpoint"},
    0x70: {"label": "uploadDownloadNotAccepted", "status": "enumerated",
           "emitted_by": "a transfer the receiver declines before the first consecutive frame"},
    0x71: {"label": "transferDataSuspended", "status": "enumerated",
           "emitted_by": "flow-control WAIT repeated past the negotiated wait budget"},
    0x72: {"label": "generalProgrammingFailure", "status": "enumerated",
           "emitted_by": "flow-control OVERFLOW, i.e. the peer cannot take the block"},
    0x73: {"label": "wrongBlockSequenceCounter", "status": "enumerated",
           "emitted_by": "a consecutive frame whose sequence number is not the expected one"},
    0x78: {"label": "responsePending", "status": "enumerated",
           "emitted_by": "an accepted request whose result is not ready at the current tick"},
    0x7E: {"label": "subFunctionNotSupportedInActiveSession", "status": "enumerated",
           "emitted_by": "a known sub-function that the active session does not admit"},
    0x7F: {"label": "serviceNotSupportedInActiveSession", "status": "enumerated",
           "emitted_by": "a supported service that the active session does not admit"},
    0xF0: {"label": "canNotAnswerRequest", "status": "manufacturer_specific_band",
           "emitted_by": "an endpoint deliberately silenced by the caller; 0xF0 is inside the"
                         " band ISO 14229-1 leaves to the vehicle manufacturer, so the label is"
                         " ZARC's own and carries no normative weight"},
}
#: Codes the model is allowed to put on the wire. Every entry here is driven by
#: at least one test in ``tests/simulation/test_oaif6_uds_service.py``; a code
#: with no reachable path is a defect, not a declaration.
EMITTABLE = frozenset(NRC_TABLE)

#: The read-only session identities ZARC's service table admits, with the
#: sub-function values that select them. 0x50 is the reserved "ECU has a
#: non-default base diagnostic session" variant and is deliberately absent.
SESSIONS = {"default": 0x01, "programming": 0x02, "extended": 0x03}
SESSION_CODES = {code: name for name, code in SESSIONS.items()}

#: Service admission. ``sessions`` is where the service is answerable at all;
#: ``session_subfunctions`` narrows the sub-function set per session;
#: ``suppressible`` services honour the 0x80 bit; ``always_suppressed`` SIDs get
#: no positive response even physically addressed unless the bit is clear.
SERVICE_TABLE = {
    0x10: {"name": "diagnosticSessionControl", "subfunction": True,
           "lengths": range(2, 3), "hint": "2", "sessions": frozenset(SESSIONS),
           "session_subfunctions": None, "reserved": (0x51, 0x7E),
           "suppressible": True, "functional_ok": True},
    0x11: {"name": "ecuReset", "subfunction": True, "lengths": range(2, 3), "hint": "2",
           "sessions": frozenset({"default", "extended"}),
           "session_subfunctions": {"default": frozenset({0x01, 0x02, 0x03}),
                                    "extended": frozenset({0x01, 0x02, 0x03})},
           "reserved": (0x51, 0x7E), "suppressible": True, "functional_ok": True},
    0x22: {"name": "readDataByIdentifier", "subfunction": False, "lengths": range(3, 4),
           "hint": "3", "sessions": frozenset(SESSIONS), "session_subfunctions": None,
           "reserved": None, "suppressible": False, "functional_ok": False},
    0x2E: {"name": "writeDataByIdentifier", "subfunction": False,
           "lengths": range(4, MAX_MESSAGE + 1), "hint": f"4..{MAX_MESSAGE}",
           "sessions": frozenset({"programming", "extended"}),
           "session_subfunctions": None, "reserved": None,
           "suppressible": False, "functional_ok": False},
    0x3E: {"name": "testerPresent", "subfunction": True, "lengths": range(2, 3), "hint": "2",
           "sessions": frozenset(SESSIONS),
           "session_subfunctions": {"default": frozenset({0x00}),
                                    "programming": frozenset({0x00}),
                                    "extended": frozenset({0x00})},
           "reserved": (0x01, 0x7E), "suppressible": True, "functional_ok": True},
    0x85: {"name": "controlDTCSetting", "subfunction": True, "lengths": range(2, 4), "hint": "2..3",
           "sessions": frozenset({"programming", "extended"}),
           "session_subfunctions": {"programming": frozenset({0x01, 0x02}),
                                    "extended": frozenset({0x01, 0x02})},
           "reserved": (0x51, 0x7E), "suppressible": True, "functional_ok": True},
    0x19: {"name": "readDTCInformation", "subfunction": True, "lengths": frozenset({3, 6}),
           "hint": "3 (sub-functions 0x01, 0x02) or 6 (sub-function 0x04)",
           "sessions": frozenset({"default", "extended"}),
           "session_subfunctions": {"default": frozenset({0x01, 0x02}),
                                    "extended": frozenset({0x01, 0x02, 0x04})},
           "reserved": (0x51, 0x7E), "suppressible": False, "functional_ok": False},
}
#: Record numbers the 0x19 snapshot sub-function will answer for; 0x00 is the
#: standard's "no record available" value and is therefore refused.
DTC_RECORD_NUMBERS = frozenset(range(0x01, 0x08))


def nrc_label(nrc):
    """The ZARC label for a negative-response code, or a refusal naming the gap."""
    row = NRC_TABLE.get(nrc)
    require(row is not None, "NRC_UNDECLARED",
            f"0x{nrc:02X} is not in ZARC's enforced negative-response table, so it carries no label")
    return row["label"]


def negative_response(sid, nrc):
    """``0x7f, requested SID, NRC`` -- the only shape a refusal may take on the wire."""
    require(type(sid) is int and 0 <= sid <= 0xFF, "SID_OUT_OF_DOMAIN",
            f"requested SID {sid!r} is not one byte")
    require(type(nrc) is int and nrc in EMITTABLE, "NRC_UNDECLARED",
            f"negative response code {nrc!r} is not one ZARC's model may emit")
    return bytes((NEGATIVE_RESPONSE_SID, sid, nrc))


def positive_response(sid, body=b""):
    """``SID + 0x40`` followed by the service-specific payload, MSB-first."""
    require(type(sid) is int and 0 <= sid <= 0xFF, "SID_OUT_OF_DOMAIN",
            f"service identifier {sid!r} is not one byte")
    require(type(body) is bytes, "BODY_TYPE", f"response body is {type(body).__name__}, not bytes")
    require(sid + POSITIVE_RESPONSE_OFFSET <= 0xFF, "SID_OUT_OF_DOMAIN",
            f"service identifier 0x{sid:02X} has no positive-response identifier below 0x100")
    require(len(body) <= MAX_MESSAGE, "RESPONSE_TOO_LONG",
            f"positive response body is {len(body)} bytes above the {MAX_MESSAGE}-byte bound")
    return bytes((sid + POSITIVE_RESPONSE_OFFSET,)) + body


def build_request(sid, subfunction=None, body=b"", *, suppress_positive=False):
    """Compose one UDS request. A typed refusal beats a malformed frame on the bus."""
    require(type(sid) is int and 0 <= sid <= 0xFF, "SID_OUT_OF_DOMAIN",
            f"service identifier {sid!r} is not one byte")
    service = SERVICE_TABLE.get(sid)
    require(service is not None, "SERVICE_UNSUPPORTED",
            f"service 0x{sid:02X} is outside the subset ZARC implements", nrc=0x11)
    parts = bytearray((sid,))
    if service["subfunction"]:
        require(type(subfunction) is int and 0 <= subfunction <= 0xFF, "SUBFUNCTION_TYPE",
                f"service 0x{sid:02X} needs an integer sub-function, got {subfunction!r}", nrc=0x12)
        if suppress_positive:
            require(service["suppressible"], "SUPPRESSION_UNSUPPORTED",
                    f"service 0x{sid:02X} is not suppressible, so the 0x80 bit is invalid",
                    nrc=0x12)
            subfunction |= SUPPRESS_POSITIVE_BIT
        else:
            subfunction &= ~SUPPRESS_POSITIVE_BIT
        parts.append(subfunction)
    else:
        require(subfunction is None and not suppress_positive, "SUBFUNCTION_TYPE",
                f"service 0x{sid:02X} carries no sub-function", nrc=0x13)
    require(type(body) is bytes, "BODY_TYPE", f"request body is {type(body).__name__}, not bytes")
    require(len(body) <= MAX_MESSAGE, "REQUEST_TOO_LONG",
            f"request body is {len(body)} bytes above the {MAX_MESSAGE}-byte bound")
    parts += body
    require(len(parts) in service["lengths"], "REQUEST_LENGTH",
            f"service 0x{sid:02X} takes a request of length in "
            f"{service['hint']}, built {len(parts)} bytes", nrc=0x13)
    return bytes(parts)


def service_hint(lengths):
    """Short spelling of a length domain, cheap enough to build on every refusal."""
    low, high = min(lengths), max(lengths)
    return str(low) if low == high else f"{low}..{high}"


def decode_request(raw):
    """Split a request into ``sid``/``subfunction``/``body`` with the service law applied."""
    require(type(raw) is bytes and 1 <= len(raw) <= MAX_MESSAGE, "REQUEST_TYPE",
            f"request is {type(raw).__name__} of "
            f"{len(raw) if type(raw) is bytes else '?'} bytes; expected 1..{MAX_MESSAGE} bytes")
    sid = raw[0]
    service = SERVICE_TABLE.get(sid)
    require(service is not None, "SERVICE_UNSUPPORTED",
            f"service 0x{sid:02X} is outside the subset ZARC implements", nrc=0x11)
    require(len(raw) in service["lengths"], "REQUEST_LENGTH",
            f"service 0x{sid:02X} takes a request of length in "
            f"{service['hint']}, got {len(raw)} bytes", nrc=0x13)
    if not service["subfunction"]:
        return {"sid": sid, "subfunction": None, "suppress": False, "body": raw[1:]}
    subfunction = raw[1]
    return {"sid": sid, "subfunction": subfunction & ~SUPPRESS_POSITIVE_BIT,
            "suppress": bool(subfunction & SUPPRESS_POSITIVE_BIT), "raw_subfunction": subfunction,
            "body": raw[2:]}

#: ---------------------------------------------------------------------------
#: Service subset, addressing law and the enforced negative-response table
#: ---------------------------------------------------------------------------


class P2Pair:
    """P2/P2* as data. The values are logical ticks; nothing is timed here."""

    def __init__(self, p2_max, p2_star_max):
        for name, value in (("p2_max", p2_max), ("p2_star_max", p2_star_max)):
            require(type(value) is int and 1 <= value <= 0xFFFF, "TIMING_DOMAIN",
                    f"{name}={value!r} is not an int in 1..65535")
        require(p2_star_max >= p2_max, "TIMING_ORDER",
                f"p2_star_max {p2_star_max} must not be below p2_max {p2_max}")
        self.p2_max = p2_max
        self.p2_star_max = p2_star_max

    def as_bytes(self):
        return self.p2_max.to_bytes(2, "big") + self.p2_star_max.to_bytes(2, "big")

    def within_p2_star(self, elapsed):
        require(type(elapsed) is int and elapsed >= 0, "TIMING_DOMAIN",
                f"elapsed {elapsed!r} is not a non-negative int")
        return elapsed <= self.p2_star_max


def parse_session_timing(payload):
    """Read the P2/P2* quad off a 0x50 positive response."""
    require(type(payload) is bytes and len(payload) == 6, "TIMING_SHAPE",
            f"session control response is {len(payload) if type(payload) is bytes else '?'}"
            " bytes; expected 0x50, the session, and two 16-bit timing values")
    require(payload[0] == 0x10 + POSITIVE_RESPONSE_OFFSET, "PCI_MISMATCH",
            f"response identifier is {payload[0]:#x}, not the session-control positive SID")
    require(payload[1] in SESSION_CODES, "SESSION_UNKNOWN",
            f"response names session {payload[1]:#x}, which ZARC does not define")
    return {"session": SESSION_CODES[payload[1]],
            "timing": P2Pair(int.from_bytes(payload[2:4], "big"),
                             int.from_bytes(payload[4:6], "big"))}


def _require_record_value(did, value, where=""):
    """The ``RECORD_BOUNDS`` law, stated once so the store keeps it after a write.

    A record holds between one byte and the transport bound. The guard used to live only
    in :meth:`Record.__init__`, which asserted the store's invariant when a record was
    created and never again -- :meth:`UdsEndpoint._write` replaced ``record.value``
    outright. Naming the law here gives construction and mutation one check, and ``where``
    lets the write route say what broke it instead of minting a second token.
    """
    require(type(value) is bytes and 1 <= len(value) <= MAX_MESSAGE, "RECORD_BOUNDS",
            f"record {did:#06x} carries {len(value) if type(value) is bytes else '?'} bytes;"
            f" expected 1..{MAX_MESSAGE}{where}")


class Record:
    """One identifier in the ZARC-owned data store."""

    __slots__ = ("did", "value", "writable", "min_security", "authenticated", "condition")

    def __init__(self, did, value, *, writable=False, min_security=0, authenticated=False,
                 condition=None):
        require(type(did) is int and 0 <= did <= 0xFFFF, "DID_DOMAIN",
                f"identifier {did!r} is not a 16-bit value")
        _require_record_value(did, value)
        require(type(min_security) is int and 0 <= min_security <= 3, "SECURITY_DOMAIN",
                f"minimum security level {min_security!r} is outside 0..3")
        self.did, self.value = did, value
        self.writable, self.min_security = writable, min_security
        self.authenticated, self.condition = bool(authenticated), condition

    def size(self):
        return len(self.value)


class Answer:
    """What the endpoint decided, in a form the caller can assert on."""

    __slots__ = ("kind", "payload", "nrc", "sid", "session", "addressing", "pending_ticks")

    def __init__(self, kind, payload, *, nrc=None, sid=None, session=None, addressing=None,
                 pending_ticks=None):
        self.kind = kind
        self.payload = payload
        self.nrc = nrc
        self.sid = sid
        self.session = session
        self.addressing = addressing
        self.pending_ticks = pending_ticks

    def __repr__(self):
        return (f"Answer(kind={self.kind!r}, payload={self.payload.hex()!r}, "
                f"nrc={self.nrc and hex(self.nrc)}, session={self.session!r})")


def _validate_dtc(dtc):
    require(type(dtc) is int and 0 <= dtc <= 0xFFFFFF, "DTC_DOMAIN",
            f"diagnostic trouble code {dtc!r} is not a 24-bit value")


def _validate_status(status):
    require(type(status) is int and 0 <= status <= 0xFF, "DTC_DOMAIN",
            f"DTC status byte {status!r} is not one byte")


class UdsEndpoint:
    """ZARC's own diagnostic session model: the only server this code can talk to.

    Every precondition below is caller-allocated -- security level, DTC store,
    conditions, silence, faults -- because there is no ECU to allocate them and
    no key exchange to accept them from. That is the whole point of the class:
    the NRC law is exercised against a model ZARC owns, not against a target.
    """

    def __init__(self, records=(), dtc_records=(), *, timing=P2Pair(50, 500),
                 max_response_bytes=4095):
        require(type(timing) is P2Pair, "TIMING_TYPE",
                f"timing is {type(timing).__name__}, expected P2Pair")
        require(type(max_response_bytes) is int and 1 <= max_response_bytes <= MAX_MESSAGE,
                "P2_PAYLOAD_DOMAIN",
                f"negotiated response budget {max_response_bytes!r} is not in 1..{MAX_MESSAGE}")
        table = {}
        for record in records:
            require(type(record) is Record, "RECORD_TYPE",
                    f"store entry is {type(record).__name__}, expected Record")
            require(record.did not in table, "DID_DUPLICATE",
                    f"identifier {record.did:#06x} is defined twice in the store")
            table[record.did] = record
        self.store = table
        self.dtc = []
        for dtc, status in dtc_records:
            _validate_dtc(dtc)
            _validate_status(status)
            self.dtc.append((dtc, status))
        self.timing = timing
        self.max_response_bytes = max_response_bytes
        self.session = "default"
        self.security_level = 0
        self.authenticated = False
        self.dtc_setting = "on"
        self.dtc_store_available = True
        self.reset_prevented = False
        self.write_prevented = False
        self.silent = False
        self.conditions_met = True
        self.pending = None
        self.busy_operation = False
        self.log = []

    # -- caller-allocated authority -----------------------------------------
    def grant_security(self, level, *, authenticated=False):
        require(type(level) is int and 0 <= level <= 3, "SECURITY_DOMAIN",
                f"security level {level!r} is outside 0..3")
        self.security_level = level
        self.authenticated = bool(authenticated)

    def queue_pending(self, sid, ready_at, *, final=b""):
        """Ask the model to answer ``sid`` with 0x78 until logical tick ``ready_at``."""
        require(type(sid) is int and sid in SERVICE_TABLE, "SERVICE_UNSUPPORTED",
                f"0x{sid:02X} is not a service ZARC's model can hold pending", nrc=0x11)
        require(type(ready_at) is int and ready_at >= 0, "TIMING_DOMAIN",
                f"ready_at {ready_at!r} is not a non-negative int")
        require(type(final) is bytes, "PENDING_FINAL",
                f"the final response body is {type(final).__name__}, not bytes")
        # The budget bounds the whole frame: the released answer carries the positive SID
        # as well as this body, and ZARC's transport refuses any message above MAX_MESSAGE.
        require(len(final) + 1 <= self.max_response_bytes, "P2_PAYLOAD_TOO_LONG",
                f"a pending final response of {len(final)} bytes needs {len(final) + 1} bytes"
                f" on the wire, above the negotiated budget of {self.max_response_bytes} bytes"
                f" and at risk of the {MAX_MESSAGE}-byte transport bound", nrc=0x14)
        self.pending = {"sid": sid, "ready_at": ready_at, "final": final}

    # -- the exchange ------------------------------------------------------
    def handle(self, raw, *, addressing="physical", tick=0):
        """One request in, one :class:`Answer` out. The NRC law lives here."""
        require(addressing in ("physical", "functional"), "ADDRESSING_MODE",
                f"addressing mode {addressing!r} is neither physical nor functional")
        require(type(raw) is bytes and 1 <= len(raw) <= MAX_MESSAGE, "REQUEST_TYPE",
                f"request is {type(raw).__name__} of "
                f"{len(raw) if type(raw) is bytes else '?'} bytes")
        require(type(tick) is int and tick >= 0, "TIMING_DOMAIN",
                f"logical tick {tick!r} is not a non-negative int")
        sid = raw[0]
        service = SERVICE_TABLE.get(sid)
        if service is None:
            return self._refuse(sid, 0x11, "the service table has no entry", addressing, raw)
        if self.silent:
            return self._refuse(sid, 0xF0, "the endpoint is silenced", addressing, raw)
        if service["subfunction"]:
            require(len(raw) >= 2, "REQUEST_LENGTH",
                    f"service 0x{sid:02X} needs a sub-function byte", nrc=0x13)
            code = raw[1]
            low = code & ~SUPPRESS_POSITIVE_BIT
            reserved = service["reserved"]
            if reserved is not None and reserved[0] <= low <= reserved[1]:
                return self._refuse(sid, 0x10,
                                    f"sub-function {low:#04x} sits in the band the service"
                                    " reserves", addressing, raw)
            if low not in self._known_subfunctions(sid):
                return self._refuse(sid, 0x12,
                                    f"service 0x{sid:02X} does not know sub-function {low:#04x}",
                                    addressing, raw)
            if code & SUPPRESS_POSITIVE_BIT and not service["suppressible"]:
                return self._refuse(sid, 0x12, f"service 0x{sid:02X} is not suppressible",
                                    addressing, raw)
        if len(raw) not in service["lengths"]:
            return self._refuse(sid, 0x13, f"service 0x{sid:02X} takes a request of length "
                                           f"{service['hint']}, got {len(raw)} bytes",
                                addressing, raw)
        if self.pending is not None:
            if self.pending["sid"] == sid:
                if tick < self.pending["ready_at"]:
                    return self._pending_answer(sid, addressing)
                return self._release_pending(sid, addressing)
            if sid == 0x10:
                return self._refuse(sid, 0x23, "a session change was asked for while an"
                                               " operation is pending", addressing, raw)
            return self._refuse(sid, 0x21, "another request arrived while a pending operation"
                                           " is unresolved", addressing, raw)
        if self.busy_operation:
            return self._refuse(sid, 0x21, "the endpoint holds a busy flag", addressing, raw)
        if self.session not in service["sessions"]:
            return self._refuse(sid, 0x7F, f"service 0x{sid:02X} is not answerable in the"
                                           f" {self.session} session", addressing, raw)
        if addressing == "functional" and not service["functional_ok"]:
            # ZARC's addressing law: a service the profile does not answer under
            # functional addressing stays silent, so the tester must not expect a
            # frame and must not be able to read one back.
            self.log.append({"sid": sid, "kind": "functional_unsupported", "nrc": 0x11,
                             "detail": "the service is not functionally addressable"})
            return Answer("suppressed", b"", sid=sid, session=self.session, addressing=addressing)
        if service["subfunction"]:
            admitted = service["session_subfunctions"] or {}
            allowed = admitted.get(self.session)
            if allowed is not None and (raw[1] & ~SUPPRESS_POSITIVE_BIT) not in allowed:
                return self._refuse(sid, 0x7E, f"sub-function {raw[1] & 0x7F:#04x} is known but"
                                               f" not admitted in the {self.session} session",
                                    addressing, raw)
        suppress = service["subfunction"] and bool(raw[1] & SUPPRESS_POSITIVE_BIT)
        body = self._dispatch(raw, addressing, suppress)
        if isinstance(body, Answer):
            return body
        if suppress:
            self.log.append({"sid": sid, "kind": "suppressed", "addressing": addressing})
            return Answer("suppressed", b"", sid=sid, session=self.session, addressing=addressing)
        # The negotiated budget bounds the frame the endpoint sends, not just the body it
        # was handed: the answer carries ``SID + 0x40`` ahead of the body. Bounding only the
        # body let an endpoint configured at the transport ceiling build a frame one byte
        # longer than any message the transport will carry, and refuse it downstream.
        if len(body) + 1 > self.max_response_bytes:
            return self._refuse(sid, 0x14, f"the positive response frame is {len(body) + 1}"
                                           f" bytes against a negotiated budget of"
                                           f" {self.max_response_bytes} bytes",
                                addressing, raw)
        if addressing == "functional":
            # ZARC's addressing law: a functional request never produces a
            # positive response frame, only suppressions and negative responses.
            self.log.append({"sid": sid, "kind": "functional_muted", "addressing": addressing})
            return Answer("suppressed", b"", sid=sid, session=self.session, addressing=addressing)
        payload = positive_response(sid, body)
        self.log.append({"sid": sid, "kind": "positive", "addressing": addressing})
        return Answer("positive", payload, sid=sid, session=self.session, addressing=addressing)

    def _known_subfunctions(self, sid):
        service = SERVICE_TABLE[sid]
        admitted = service["session_subfunctions"] or {}
        known = set()
        for values in admitted.values():
            known |= set(values)
        if sid == 0x10:
            known |= set(SESSIONS.values())
        if not known:
            known = {0x00, 0x01, 0x02, 0x03, 0x04}
        return frozenset(known)

    def _pending_answer(self, sid, addressing):
        """0x78 responsePending: a real frame, carried by a logical tick, never a sleep."""
        self.log.append({"sid": sid, "kind": "pending", "addressing": addressing,
                         "ready_at": self.pending["ready_at"]})
        payload = negative_response(sid, 0x78)
        return Answer("pending", payload, nrc=0x78, sid=sid, session=self.session,
                      addressing=addressing, pending_ticks=self.pending["ready_at"])

    def _release_pending(self, sid, addressing):
        pending = self.pending
        self.pending = None
        if addressing == "functional":
            return Answer("suppressed", b"", sid=sid, session=self.session, addressing=addressing)
        return Answer("positive", positive_response(sid, pending["final"]), sid=sid,
                      session=self.session, addressing=addressing)

    def _dispatch(self, raw, addressing, suppress):
        sid = raw[0]
        if sid == 0x10:
            return self._session_control(raw, suppress)
        if sid == 0x11:
            return self._reset(raw)
        if sid == 0x22:
            return self._read(raw)
        if sid == 0x2E:
            return self._write(raw, addressing)
        if sid == 0x3E:
            return b""
        if sid == 0x85:
            self.dtc_setting = "off" if (raw[1] & 0x7F) == 0x01 else "on"
            return b"\x00"
        if sid == 0x19:
            return self._dtc(raw)
        return self._refuse(sid, 0x11, "unreachable dispatch", addressing, raw)

    def _session_control(self, raw, suppress):
        code = raw[1] & 0x7F
        if code == SESSIONS["programming"] and self.security_level < 1:
            return self._refuse(raw[0], 0x27, "entering the programming session needs a granted"
                                              " security level", "physical", raw)
        self.session = SESSION_CODES[code]
        self.pending = None
        if suppress:
            return b""
        return bytes((code,)) + self.timing.as_bytes()

    def _reset(self, raw):
        if self.reset_prevented:
            return self._refuse(0x11, 0x25, "the model flags that a reset cannot be executed",
                                "physical", raw)
        self.dtc_setting = "on"
        self.security_level = 0
        self.session = "default"
        return b""

    def _read(self, raw):
        did = int.from_bytes(raw[1:3], "big")
        record = self.store.get(did)
        if record is None:
            return self._refuse(0x22, 0x31, f"identifier {did:#06x} is not defined in the store",
                               "physical", raw)
        if self.security_level < record.min_security:
            nrc = 0x33 if self.security_level == 0 else 0x27
            return self._refuse(0x22, nrc,
                                f"identifier {did:#06x} needs security level {record.min_security},"
                                f" the endpoint holds {self.security_level}", "physical", raw)
        return raw[1:3] + record.value

    def _write(self, raw, addressing):
        did = int.from_bytes(raw[1:3], "big")
        record = self.store.get(did)
        if record is None:
            return self._refuse(0x2E, 0x31, f"identifier {did:#06x} is not defined in the store",
                                addressing, raw)
        if not record.writable:
            return self._refuse(0x2E, 0x31, f"identifier {did:#06x} is not writable",
                                addressing, raw)
        if record.min_security and self.security_level < record.min_security:
            return self._refuse(0x2E, 0x33, f"identifier {did:#06x} needs security level"
                                            f" {record.min_security}", addressing, raw)
        if record.authenticated and not self.authenticated:
            return self._refuse(0x2E, 0x34, f"identifier {did:#06x} needs an authenticated"
                                            " endpoint", addressing, raw)
        if self.write_prevented:
            return self._refuse(0x2E, 0x25, "the store refuses writes while a fault is flagged",
                                addressing, raw)
        if record.condition and not self.conditions_met:
            return self._refuse(0x2E, 0x22, f"identifier {did:#06x} requires the"
                                            f" {record.condition!r} condition", addressing, raw)
        _require_record_value(record.did, raw[3:], " after the 0x2e write")
        record.value = raw[3:]
        return raw[1:3]

    def _dtc(self, raw):
        """Answer a 0x19 request, refusing a trouble code that cannot be read.

        Two laws meet on the sub-function 0x04 route, and they differ in kind. The *value*
        half of :func:`_validate_dtc` is an invariant here rather than a live refusal: the
        code is read from three wire bytes, and three bytes are always ``<= 0xFFFFFF``, which
        is that guard's own upper bound, so no request this method accepts can falsify it. It
        is kept because it states the domain the answer is built in, and because the same
        guard does refuse on the routes where the caller supplies the code -- the store built
        from ``dtc_records`` and the status byte in :meth:`UdsEndpoint.__init__`. What *is*
        live for bytes off the wire is the field's width: the service table admits both a
        3-byte and a 6-byte 0x19 request, so a short request reaches this point with fewer
        than three bytes to read, and it is now refused as a malformed trouble code instead
        of walking on to the record-number byte and raising an untyped ``IndexError``.
        """
        subfunction = raw[1] & 0x7F
        if not self.dtc_store_available:
            return self._refuse(0x19, 0x24, "the DTC record component does not answer",
                                "physical", raw)
        if subfunction == 0x04 and self.dtc_setting == "off":
            return self._refuse(0x19, 0x22, "the fault detection counter is only meaningful while"
                                            " DTC setting is on", "physical", raw)
        availability = 0x09
        head = bytes((subfunction, availability))
        if subfunction == 0x01:
            mask = raw[2]
            count = sum(1 for _dtc, status in self.dtc if status & mask)
            return head + count.to_bytes(2, "big")
        if subfunction == 0x02:
            mask = raw[2]
            rows = [item for item in self.dtc if item[1] & mask]
            return head + b"".join(
                dtc.to_bytes(3, "big") + bytes((status,)) for dtc, status in rows)
        field = raw[2:5]
        require(len(field) == 3, "DTC_DOMAIN",
                f"the snapshot request carries {len(field)} of the 3 bytes a 24-bit diagnostic"
                " trouble code is read from")
        dtc = int.from_bytes(field, "big")
        _validate_dtc(dtc)
        record_number = raw[5]
        if record_number not in DTC_RECORD_NUMBERS:
            return self._refuse(0x19, 0x31, f"snapshot record number {record_number} is outside"
                                            " ZARC's declared record set", "physical", raw)
        if not any(item[0] == dtc for item in self.dtc):
            return self._refuse(0x19, 0x31, f"diagnostic trouble code {dtc:#08x} is not recorded",
                                "physical", raw)
        return head + raw[2:6] + bytes((0x01, record_number))

    def _refuse(self, sid, nrc, detail, addressing, raw):
        self.log.append({"sid": sid, "kind": "negative", "nrc": nrc, "addressing": addressing,
                         "detail": detail})
        payload = negative_response(sid, nrc)
        if addressing == "functional" and nrc not in (0x11, 0x12, 0x7F):
            # ZARC's law: a functional request only ever hears back about a
            # service or sub-function it must reject outright.
            return Answer("suppressed", b"", sid=sid, session=self.session, addressing=addressing)
        return Answer("negative", payload, nrc=nrc, sid=sid, session=self.session,
                      addressing=addressing)


#: ---------------------------------------------------------------------------
#: Tester-side interpretation
#: ---------------------------------------------------------------------------


def interpret_answer(answer, *, addressing="physical", expected_sid=None, timing=None,
                     elapsed=None, max_response_bytes=None):
    """Turn an :class:`Answer` into a typed result, refusing what must not be read."""
    require(type(answer) is Answer, "ANSWER_TYPE",
            f"observed object is {type(answer).__name__}, expected Answer")
    require(addressing in ("physical", "functional"), "ADDRESSING_MODE",
            f"addressing mode {addressing!r} is neither physical nor functional")
    require(answer.addressing == addressing, "ANSWER_ADDRESSING",
            f"answer was produced under {answer.addressing!r} addressing but is being read as"
            f" {addressing!r}")
    if answer.kind == "suppressed":
        return {"kind": "no_frame", "payload": b""}
    if addressing == "functional":
        require(answer.kind != "positive", "FUNCTIONAL_RESPONSE_INTERPRETATION",
                "a positive response frame is being read from a functional request; ZARC's"
                " addressing law says a functional request never yields one", nrc=0x10)
    if expected_sid is not None and answer.sid is not None:
        require(answer.sid == expected_sid, "SID_MISMATCH",
                f"answer belongs to service {answer.sid:#04x}, not the awaited {expected_sid:#04x}")
    if answer.kind == "pending":
        require(answer.payload == negative_response(answer.sid, 0x78), "RESPONSE_SHAPE",
                "the response-pending frame is not 0x7f, the requested SID and NRC 0x78")
        require(answer.pending_ticks is not None, "PENDING_TICKS",
                "a pending answer carries no logical tick at which the result is due")
        return {"kind": "pending", "nrc": 0x78, "label": nrc_label(0x78),
                "payload": answer.payload, "ready_at": answer.pending_ticks}
    if answer.kind == "negative":
        require(answer.payload == negative_response(answer.sid, answer.nrc), "RESPONSE_SHAPE",
                "the negative response does not carry 0x7f, the requested SID and one NRC")
        return {"kind": "negative", "nrc": answer.nrc, "label": nrc_label(answer.nrc),
                "payload": answer.payload}
    # Two guards, not one conjunct plus a detail that presumes it: an answer with no bytes at
    # all has no identifier to print, and reading payload[0] to build the message raised
    # IndexError out of the guard written precisely to report that case.
    require(answer.payload[:1], "RESPONSE_SHAPE",
            f"the positive answer carries {len(answer.payload)} bytes, so it names"
            " no response identifier at all")
    require(answer.payload[0] == answer.sid + POSITIVE_RESPONSE_OFFSET, "RESPONSE_SHAPE",
            f"positive response identifier {answer.payload[0]:#04x} is not SID"
            f" {answer.sid:#04x} + 0x40")
    if timing is not None:
        require(type(timing) is P2Pair, "TIMING_TYPE", f"timing is {type(timing).__name__}")
        require(type(elapsed) is int and elapsed >= 0, "TIMING_DOMAIN",
                f"elapsed {elapsed!r} is not a non-negative int")
        require(timing.within_p2_star(elapsed), "P2_WINDOW_EXCEEDED",
                f"the answer arrived {elapsed} ticks after the request, past p2_star_max"
                f" {timing.p2_star_max}")
    budget = MAX_MESSAGE if max_response_bytes is None else max_response_bytes
    require(type(budget) is int and budget > 0, "P2_PAYLOAD_DOMAIN",
            f"negotiated response budget {budget!r} is not a positive int")
    require(len(answer.payload) <= budget, "P2_PAYLOAD_TOO_LONG",
            f"a {len(answer.payload)}-byte response does not fit the negotiated budget of"
            f" {budget} bytes", nrc=0x14)
    return {"kind": "positive", "payload": answer.payload, "body": answer.payload[1:]}


#: ---------------------------------------------------------------------------
#: Edition 6 tuple keying
#: ---------------------------------------------------------------------------


def _row_field(row, name, where):
    value = row.get(name)
    require(value is not None, "EDITION6_ROW_INCOMPLETE",
            f"the {where} ledger row carries no {name!r} field, so nothing can be keyed from it")
    return value


def edition6_did_binding(row):
    """Key one Edition 6 ledger row onto a diagnostic identifier.

    The selector is read as the *decimal* text Edition 6 spells it in, so a row
    whose selector is ``"1234"`` binds to identifier 1234 (``0x04D2``), not to
    ``0x1234``. That reading is recorded here rather than assumed silently: a
    caller who means the hexadecimal spelling must say so in its own row.
    """
    require(type(row) is dict, "EDITION6_ROW_TYPE", f"ledger row is {type(row).__name__}, not a dict")
    selector = _row_field(row, "selector", "Edition 6")
    require(type(selector) is str and DIGITS.fullmatch(selector), "EDITION6_SELECTOR_MALFORMED",
            f"selector {selector!r} is not decimal digit text an identifier can be read from")
    did = int(selector)
    require(did <= 0xFFFF, "EDITION6_SELECTOR_OUT_OF_DOMAIN",
            f"selector {selector} names {did}, outside the 16-bit identifier domain")
    datatype = _row_field(row, "datatype", "Edition 6")
    require(datatype == "uint16", "EDITION6_DATATYPE_UNSUPPORTED",
            f"row datatype {datatype!r} is not uint16, so this module's two-byte big-endian"
            " record layout does not describe it")
    member = row.get("member")
    require(member in (None, "property"), "EDITION6_MEMBER_UNSUPPORTED",
            f"row member kind {member!r} is not the property kind a read can carry")
    unit = row.get("unit")
    meaning = row.get("meaning")
    require(meaning is not None or member is None, "EDITION6_ROW_INCOMPLETE",
            "a keyed Edition 6 member must state its meaning, which is a mandatory preservation")
    return {"did": did, "selector": selector, "datatype": datatype, "width_bytes": 2,
            "unit": unit, "meaning": meaning,
            "dimensionless_unit": unit == "1",
            "byte_order": "big",
            "required_preservation": tuple(row.get("required_preservation") or ())}


def edition6_read_projection(binding, value):
    """The store record for an Edition 6 property row: a uint16, MSB-first, 2 bytes."""
    require(type(binding) is dict, "EDITION6_ROW_TYPE",
            f"keyed binding is {type(binding).__name__}, not the dict edition6_did_binding made")
    require(type(value) is int and not isinstance(value, bool), "EDITION6_VALUE_TYPE",
            f"value {value!r} is {type(value).__name__}; the row's datatype uint16 takes an int")
    require(0 <= value <= 0xFFFF, "EDITION6_VALUE_OUT_OF_DOMAIN",
            f"value {value} is outside the unsigned 16-bit domain the row declares")
    return Record(binding["did"], value.to_bytes(2, "big"), writable=False)


def edition6_read_result(binding, record_value):
    """Re-derive the Edition 6 tuple from the bytes a read returned.

    Where the row carries the dimensionless placeholder unit ``"1"``, the result
    says so and refuses to name a physical unit: ``unit_convention`` in that row
    states that no conversion is admissible from it, so inventing one would be a
    claim the ledger does not support.
    """
    require(type(record_value) is bytes and len(record_value) == binding["width_bytes"],
            "EDITION6_RECORD_LENGTH",
            f"the read returned {len(record_value) if type(record_value) is bytes else '?'}"
            f" bytes for a {binding['width_bytes']}-byte {binding['datatype']} record")
    value = int.from_bytes(record_value, binding["byte_order"])
    preservation = {"datatype": binding["datatype"], "unit": binding["unit"],
                    "meaning": binding["meaning"]}
    for field in binding["required_preservation"]:
        require(preservation.get(field) is not None, "EDITION6_MANDATORY_LOSS",
                f"the row makes {field!r} mandatory but the tuple carries no value for it")
    return {"did": binding["did"], "value": value, "raw_hex": record_value.hex(),
            "preservation": preservation,
            "unit_conversion": "NOT_ADMISSIBLE" if binding["dimensionless_unit"] else "NOT_EXERCISED",
            "conversion_note": ("the row's unit is the dimensionless placeholder '1', which its own"
                                " unit_convention says admits no conversion; ZARC states that rather"
                                " than inventing a unit" if binding["dimensionless_unit"] else
                                "a non-placeholder unit would be converted with the ledger's"
                                " conversion_factor helper, which this row does not exercise")}


def edition6_write_leg(binding):
    """Refuse the write leg for an Edition 6 row: ``LANGUAGE.md:48`` makes UDS read-only."""
    return {"refused": True,
            "reason": "TARGET_READ_ONLY",
            "detail": (f"identifier {binding['did']:#06x} comes from Edition 6 row selector"
                       f" {binding['selector']!r}; the ledger declares this target read-only, so an"
                       " in-direction (write) leg for the keyed tuple cannot be admitted. The"
                       " write service 0x2e exists in ZARC's model for ZARC-defined identifiers"
                       " only, and it is exercised against those."),
            "missing_authority": "an Edition 6 rule permitting writes to UDS, which does not exist"}


#: ---------------------------------------------------------------------------
#: End-to-end stack: transport plus session model
#: ---------------------------------------------------------------------------


class DiagnosticStack:
    """One tester-side channel: fragments requests, reassembles answers, answers back."""

    def __init__(self, endpoint, *, request_id=0x601, response_id=0x602, fd=False,
                 addressing="physical"):
        require(type(endpoint) is UdsEndpoint, "ENDPOINT_TYPE",
                f"endpoint is {type(endpoint).__name__}, expected UdsEndpoint")
        require(request_id != response_id, "ADDRESS_COLLISION",
                "the request and response identifiers must differ")
        require(addressing in ("physical", "functional"), "ADDRESSING_MODE",
                f"addressing mode {addressing!r} is neither physical nor functional")
        self.endpoint = endpoint
        self.addressing = addressing
        self.receiver = IsoTpReceiver(request_id, fd=fd)
        self.sender = IsoTpSender(response_id, fd=fd)
        self.answer = None
        self.open = False

    def submit_frames(self, frames, *, tick=0):
        """Feed bus frames; return the frames the endpoint wants sent back."""
        out = []
        for frame in frames:
            result = self.receiver.feed(frame, tick=tick)
            if result["state"] == "complete":
                self.answer = self.endpoint.handle(result["payload"], addressing=self.addressing,
                                                   tick=tick)
                return self._respond(tick=tick)
            if result["state"] == "flow_control_needed":
                out.append(result["flow_frame"])
        return out

    def _respond(self, *, tick):
        if self.answer is None or self.answer.kind == "suppressed" or not self.answer.payload:
            return ()
        require(len(self.answer.payload) <= MAX_MESSAGE, "RESPONSE_TOO_LONG",
                f"the answer is {len(self.answer.payload)} bytes, above the transport bound")
        frames = self.sender.begin(self.answer.payload, tick=tick)
        self.open = not self.sender.finished()
        return frames

    def release(self, flow_frame, *, tick=None):
        require(self.open, "NO_TRANSFER", "no response transfer is open", nrc=0x23)
        frames = self.sender.continue_with(flow_frame, tick=tick)
        if not self.sender.finished():
            self.open = True
        else:
            self.open = False
        return frames


def exchange_request(endpoint, request, *, addressing="physical", tick=0):
    """Direct one-shot exchange with the model, no transport in the way."""
    require(addressing in ("physical", "functional"), "ADDRESSING_MODE",
            f"addressing mode {addressing!r} is neither physical nor functional")
    return endpoint.handle(request, addressing=addressing, tick=tick)
