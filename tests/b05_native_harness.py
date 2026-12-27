# SPDX-License-Identifier: Apache-2.0
"""Shared harness for the Programme B track B05 native protocol regressions.

Compiles the admitted automotive-network protocol modules from
src/runtime/core/src directly with the host C compiler and exposes them
through ctypes, following the precedent of tests/simulation/test_native_e2e.py.
Each test cross-checks the native module against an independently written
Python model, so a native regression cannot be masked by a mirrored Python
implementation and vice versa.

The modules under test are transport-agnostic contract state machines: they
own no socket, no timer and no bus. Physical-bus behaviour (frame timing,
electrical level, link loss on real hardware) is NOT exercised here and stays
deferred to the physical evidence governed separately by the requirements.
"""
import ctypes as c
import shutil
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "src" / "runtime" / "core"

# enum zarc_result (zarc/core.h). Order is part of the ABI contract.
ZARC_OK = 0
ZARC_INVALID = 1
ZARC_INCOMPATIBLE = 2
ZARC_DENIED = 3
ZARC_EXPIRED = 4
ZARC_CONFLICT = 5
ZARC_UNAVAILABLE = 6
ZARC_FULL = 7
ZARC_UNKNOWN = 8

# enum zarc_isotp_failure (zarc/isotp.h).
ISOTP_NO_FAILURE = 0
ISOTP_FAIL_PARAMETER = 1
ISOTP_FAIL_LENGTH = 2
ISOTP_FAIL_SEQUENCE = 3
ISOTP_FAIL_OVERFLOW = 4
ISOTP_FAIL_FLOW_CONTROL = 5
ISOTP_FAIL_BUSY = 6
ISOTP_FAIL_TIMEOUT = 7
ISOTP_FAIL_UNEXPECTED = 8


def _compiler():
    for name in ("cc", "gcc", "clang"):
        found = shutil.which(name)
        if found:
            return found
    return None


@lru_cache(maxsize=None)
def load_protocol_module(source_name):
    """Compile one core protocol module into a shared library and load it.

    Compilation is cached per process; the returned CDLL keeps the temporary
    library alive for the whole session.
    """
    compiler = _compiler()
    if compiler is None:
        raise RuntimeError("native C compiler required")
    source = CORE / "src" / source_name
    if not source.is_file():
        raise RuntimeError("missing protocol source " + str(source))
    temporary = tempfile.mkdtemp(prefix="zarc-b05-")
    suffix = ".dll" if sys.platform == "win32" else ".so"
    library = Path(temporary) / (source.stem + suffix)
    command = [compiler, "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic",
               "-shared", "-fPIC", "-I", str(CORE / "include"), str(source),
               "-o", str(library)]
    subprocess.run(command, check=True, timeout=60,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return c.CDLL(str(library))


class IsoTpConfig(c.Structure):
    _fields_ = [("frame_size", c.c_uint8), ("block_size", c.c_uint8),
                ("stmin_ms", c.c_uint8), ("max_wait", c.c_uint8),
                ("n_bs_ms", c.c_uint32), ("n_cr_ms", c.c_uint32)]


class IsoTpSender(c.Structure):
    _fields_ = [("config", IsoTpConfig), ("data", c.POINTER(c.c_uint8)),
                ("length", c.c_size_t), ("offset", c.c_size_t),
                ("deadline_ms", c.c_uint32), ("next_ms", c.c_uint32),
                ("waits", c.c_uint32), ("sequence", c.c_uint8),
                ("block_remaining", c.c_uint8), ("stmin_ms", c.c_uint8),
                ("failure", c.c_int), ("block_limited", c.c_bool),
                ("started", c.c_bool), ("waiting_flow_control", c.c_bool),
                ("complete", c.c_bool)]


class IsoTpReceiver(c.Structure):
    _fields_ = [("config", IsoTpConfig), ("data", c.POINTER(c.c_uint8)),
                ("capacity", c.c_size_t), ("length", c.c_size_t),
                ("expected", c.c_size_t), ("offset", c.c_size_t),
                ("deadline_ms", c.c_uint32), ("block_count", c.c_uint32),
                ("restarts", c.c_uint32), ("sequence", c.c_uint8),
                ("failure", c.c_int), ("active", c.c_bool),
                ("complete", c.c_bool)]


def bind_isotp(api):
    """Declare the ISO-TP signatures and return (api, helpers)."""
    ptr_u8 = c.POINTER(c.c_uint8)
    api.zarc_isotp_config_validate.argtypes = [c.POINTER(IsoTpConfig)]
    api.zarc_isotp_send_begin.argtypes = [c.POINTER(IsoTpSender),
        c.POINTER(IsoTpConfig), ptr_u8, c.c_size_t, c.c_uint32,
        ptr_u8, c.c_size_t, c.POINTER(c.c_size_t)]
    api.zarc_isotp_send_flow_control.argtypes = [c.POINTER(IsoTpSender),
        ptr_u8, c.c_size_t, c.c_uint32]
    api.zarc_isotp_send_next.argtypes = [c.POINTER(IsoTpSender),
        c.c_uint32, ptr_u8, c.c_size_t, c.POINTER(c.c_size_t)]
    api.zarc_isotp_sender_poll.argtypes = [c.POINTER(IsoTpSender), c.c_uint32]
    api.zarc_isotp_sender_complete.argtypes = [c.POINTER(IsoTpSender)]
    api.zarc_isotp_sender_complete.restype = c.c_bool
    api.zarc_isotp_sender_failure.argtypes = [c.POINTER(IsoTpSender)]
    api.zarc_isotp_receiver_open.argtypes = [c.POINTER(IsoTpReceiver),
        c.POINTER(IsoTpConfig), ptr_u8, c.c_size_t]
    api.zarc_isotp_receive.argtypes = [c.POINTER(IsoTpReceiver), ptr_u8,
        c.c_size_t, c.c_uint32, ptr_u8, c.c_size_t, c.POINTER(c.c_size_t)]
    api.zarc_isotp_receiver_poll.argtypes = [c.POINTER(IsoTpReceiver), c.c_uint32]
    api.zarc_isotp_receiver_complete.argtypes = [c.POINTER(IsoTpReceiver)]
    api.zarc_isotp_receiver_complete.restype = c.c_bool
    api.zarc_isotp_receiver_length.argtypes = [c.POINTER(IsoTpReceiver)]
    api.zarc_isotp_receiver_failure.argtypes = [c.POINTER(IsoTpReceiver)]

    def buffer(data):
        return (c.c_uint8 * len(data)).from_buffer_copy(data)

    def frame_array(size):
        return (c.c_uint8 * size)()

    return buffer, frame_array


class CyclicExchange(c.Structure):
    _fields_ = [("period_ms", c.c_uint32), ("deadline_ms", c.c_uint32),
                ("on_miss", c.c_int), ("tx_last_ms", c.c_uint32),
                ("rx_last_ms", c.c_uint32), ("tx_count", c.c_uint32),
                ("rx_count", c.c_uint32), ("missed", c.c_uint32),
                ("late", c.c_uint32), ("outage", c.c_uint32),
                ("tx_started", c.c_bool), ("rx_started", c.c_bool),
                ("configured", c.c_bool), ("rx_baseline_ms", c.c_uint32)]


CYCLIC_HOLD = 0
CYCLIC_UNAVAILABLE = 1
CYCLIC_VALID = 0
CYCLIC_STALE = 1
CYCLIC_ABSENT = 2


def bind_cyclic(api):
    api.zarc_cyclic_init.argtypes = [c.POINTER(CyclicExchange),
        c.c_uint32, c.c_uint32, c.c_int]
    api.zarc_cyclic_transmit.argtypes = [c.POINTER(CyclicExchange),
        c.c_uint32, c.POINTER(c.c_bool)]
    api.zarc_cyclic_receive.argtypes = [c.POINTER(CyclicExchange),
        c.c_uint32, c.POINTER(c.c_bool)]
    api.zarc_cyclic_availability.argtypes = [c.POINTER(CyclicExchange),
        c.c_uint32, c.POINTER(c.c_uint32)]
    api.zarc_cyclic_poll.argtypes = [c.POINTER(CyclicExchange), c.c_uint32]


class SomeIpService(c.Structure):
    _fields_ = [("service", c.c_uint16), ("instance", c.c_uint16),
                ("major", c.c_uint8), ("minor", c.c_uint32),
                ("expiry_ms", c.c_uint32), ("offers", c.c_uint32),
                ("offered", c.c_bool)]


class SomeIpSubscription(c.Structure):
    _fields_ = [("service", c.c_uint16), ("instance", c.c_uint16),
                ("consumer", c.c_uint16), ("major", c.c_uint8),
                ("expiry_ms", c.c_uint32), ("active", c.c_bool)]


class SomeIpNode(c.Structure):
    _fields_ = [("config", c.c_uint32),
                ("services", SomeIpService * 8),
                ("subscriptions", SomeIpSubscription * 8),
                ("offers", c.c_uint32), ("stops", c.c_uint32),
                ("expired_services", c.c_uint32),
                ("subscriptions_made", c.c_uint32),
                ("expired_subscriptions", c.c_uint32),
                ("version_mismatches", c.c_uint32),
                ("configured", c.c_bool)]


def bind_someip(api):
    api.zarc_someip_init.argtypes = [c.POINTER(SomeIpNode), c.POINTER(c.c_uint32)]
    api.zarc_someip_offer.argtypes = [c.POINTER(SomeIpNode), c.c_uint16,
        c.c_uint16, c.c_uint8, c.c_uint32, c.c_uint32, c.c_uint32]
    api.zarc_someip_stop_offer.argtypes = [c.POINTER(SomeIpNode), c.c_uint16,
        c.c_uint16, c.c_uint8, c.c_uint32]
    api.zarc_someip_subscribe.argtypes = [c.POINTER(SomeIpNode), c.c_uint16,
        c.c_uint16, c.c_uint16, c.c_uint8, c.c_uint32, c.c_uint32]
    api.zarc_someip_status.argtypes = [c.POINTER(SomeIpNode), c.c_uint16,
        c.c_uint16, c.c_uint8, c.c_uint32, c.POINTER(c.c_bool)]
    api.zarc_someip_subscription_status.argtypes = [c.POINTER(SomeIpNode),
        c.c_uint16, c.c_uint16, c.c_uint16, c.c_uint32, c.POINTER(c.c_bool)]
    api.zarc_someip_poll.argtypes = [c.POINTER(SomeIpNode), c.c_uint32]


class LinFrame(c.Structure):
    _fields_ = [("id", c.c_uint8), ("length", c.c_uint8),
                ("slot_ms", c.c_uint16), ("diagnostic", c.c_bool),
                ("checksum_enhanced", c.c_bool)]


class LinBinding(c.Structure):
    _fields_ = [("role", c.c_int), ("state", c.c_int), ("baud", c.c_uint32),
                ("table_version", c.c_uint8), ("timebase_us", c.c_uint16),
                ("frames", LinFrame * 8), ("frame_count", c.c_uint8),
                ("last_frame_ms", c.c_uint32), ("timeouts", c.c_uint32),
                ("refusals", c.c_uint32), ("bound", c.c_bool),
                ("peer_adopted", c.c_bool)]


LIN_COMMANDER = 0
LIN_RESPONDER = 1
LIN_SLEEP = 0
LIN_OPERATIONAL = 1


def bind_lin(api):
    frames_ptr = c.POINTER(LinFrame)
    api.zarc_lin_bind.argtypes = [c.POINTER(LinBinding), c.c_int, c.c_uint32,
        c.c_uint8, c.c_uint16]
    api.zarc_lin_frame_add.argtypes = [c.POINTER(LinBinding), frames_ptr]
    api.zarc_lin_adopt.argtypes = [c.POINTER(LinBinding), frames_ptr,
        c.c_size_t, c.c_uint8, c.c_uint16]
    api.zarc_lin_frame_allowed.argtypes = [c.POINTER(LinBinding), c.c_uint8,
        c.c_uint8, c.POINTER(c.c_bool)]
    api.zarc_lin_supervise.argtypes = [c.POINTER(LinBinding), c.c_uint8,
        c.c_uint32, c.c_uint32]
    api.zarc_lin_sleep.argtypes = [c.POINTER(LinBinding)]
    api.zarc_lin_wake.argtypes = [c.POINTER(LinBinding)]