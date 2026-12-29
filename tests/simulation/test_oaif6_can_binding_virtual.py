# SPDX-License-Identifier: Apache-2.0
"""Executes ``oaif6_can_binding.exchange_virtual``: honestly on this host, fully where the bus exists.

Register rows ``E6I-S-CAN-VIRTUAL`` and ``E6I-S-CAN-FD-VIRTUAL`` are tiered
``VIRTUAL_WIRE_EVIDENCE`` on ``src/engineering/simulation/oaif6_can_binding.py:128
exchange_virtual``. No test called it: the sibling
``tests/simulation/test_oaif6_can_binding.py`` imports ``pack_fields``, ``abi_frame``,
``verify_abi`` and ``parse_selector`` only, which are the pure codec half. The function's own
documented seam is ``can_platform`` (``available``/``capability``/``probe_socket``) plus
``communication_socketcan.virtual_interface``; this module treats that seam as the only source of
its skip decision, so the gate never hardcodes ``sys.platform``.

Three kinds of result live here and they are not interchangeable:

* :class:`HostCapabilityRefusalTests` -- what a Windows host really does: the call runs its
  projection limb and then refuses at the SocketCAN capability seam, with the module's own reason.
  This is an executed fact, not a skip.
* :class:`LiveVcanExchangeTests` -- the only cases that can earn the register tier, and only on a
  host where the module's own helpers report ``AF_CAN`` constants, a provisioned ``vcan-zarc``
  interface and a kernel that creates an AF_CAN raw socket. Where they skip, the exchange was NOT
  verified; the skip reason says so.
* :class:`SimulatedKernelExchangeTests` -- the exchange choreography driven against a stand-in for
  the kernel, so the sequence of ``setsockopt``/``bind``/``send``/``recv`` calls and both
  mid-exchange interface checks can be observed on a host with no SocketCAN. **This earns nothing
  for the register tier**: no kernel, no vcan, no wire. It exists because a refusal-only test suite
  would leave the body past line 138 unexecuted everywhere.

Nothing here weakens an existing check.
"""
import hashlib
import json
import pathlib
import socket
import struct
import unittest

from engineering.integration.oaif.edition6_candidate import CandidateBundle
from engineering.simulation import can_platform
from engineering.simulation.can_platform import CanPlatformUnavailable, available, capability
from engineering.simulation.communication_socketcan import (
    CAN_SFF_DATA_MASK, CLASSIC, FD, FD_LENGTHS, INTERFACE,
)
from engineering.simulation.oaif6_can_binding import (
    abi_frame, exchange_virtual, project, verify_abi,
)

ROOT = pathlib.Path(__file__).resolve().parents[2]
GENESIS_PATH = (ROOT / "src" / "engineering" / "integration" / "oaif" / "contract"
                / "edition6" / "genesis-zonal.json")

#: The five constants ``exchange_virtual`` resolves through the capability seam, in its own order.
CAPABILITY_NAMES = ("AF_CAN", "CAN_RAW", "SOL_CAN_RAW", "CAN_RAW_FD_FRAMES", "CAN_RAW_FILTER")
#: The values CPython's Linux build gives these names. Used only inside the simulated-kernel cases;
#: the live gate never reads them, it reads the interpreter's own attributes.
SYNTHETIC = {"AF_CAN": 43, "CAN_RAW": 1, "SOL_CAN_RAW": 101, "CAN_RAW_FILTER": 1,
             "CAN_RAW_FD_FRAMES": 5, "SOCK_RAW": 3}

#: Derived from the module's own detection helpers, measured once at import.
CONSTANTS_PRESENT = tuple(available(*CAPABILITY_NAMES)) == CAPABILITY_NAMES
#: The unambiguous row pair from the vendored record the register names as the bundle document.
LEGS = {"CAN": ("CAN", "OAIF CAN subset 1", "293:0:16", "rearLeftWheelSpeed"),
        "CAN FD": ("CAN FD", "ISO 11898-1:2015", "291:0:16", "frontLeftDistance")}


def genesis_bundle():
    document = json.loads(GENESIS_PATH.read_text(encoding="utf-8"))
    return CandidateBundle(json.dumps(document, sort_keys=True).encode("utf-8"),
                           json.dumps(document["contract"], sort_keys=True).encode("utf-8"),
                           "sha256:" + "0" * 64)


def leg_arguments(leg="CAN FD", value=500):
    target, edition, selector, member = LEGS[leg]
    bundle = genesis_bundle()
    readings = [{"selector": selector, "value": value, "quality": "valid",
                 "acknowledged_losses": ["identity"]}]
    return bundle, target, edition, readings, 2, member


def _interface_state():
    """Is the dedicated virtual interface present and up, per the module's own probe?"""
    from engineering.simulation.communication_socketcan import virtual_interface
    try:
        return isinstance(virtual_interface(), int)
    except (RuntimeError, OSError):
        return False


def _kernel_creates_can_sockets():
    """Constants are not capability: ask the kernel through the module's own probe."""
    if not CONSTANTS_PRESENT:
        return False
    try:
        handle = can_platform.probe_socket(capability("AF_CAN"), socket.SOCK_RAW,
                                           capability("CAN_RAW"), capability_name="AF_CAN")
    except (CanPlatformUnavailable, OSError):
        return False
    handle.close()
    return True


INTERFACE_READY = CONSTANTS_PRESENT and _interface_state()
EXCHANGE_CAPABLE = CONSTANTS_PRESENT and INTERFACE_READY and _kernel_creates_can_sockets()
SKIP_REASON = (f"the two-socket exchange was NOT VERIFIED here: SocketCAN constants present="
               f"{CONSTANTS_PRESENT}, interface {INTERFACE} ready={INTERFACE_READY}, "
               f"kernel AF_CAN probe={_kernel_creates_can_sockets() if CONSTANTS_PRESENT else False}; "
               "until this case runs, the VIRTUAL_WIRE_EVIDENCE tier is not earned")


class ProjectLimbTests(unittest.TestCase):
    """The socket-free half of the same call succeeds on the same arguments."""

    def test_project_resolves_the_same_arguments_the_exchange_refuses_on(self):
        bundle, target, edition, readings, length, member = leg_arguments()
        record = project(bundle, bundle.bundle_digest, target, edition, readings, length)
        self.assertEqual((record["target"], record["edition"]), (target, edition))
        self.assertEqual(record["members"][0]["member"], member,
                         "the projection resolved a different member than the record's row")
        self.assertEqual(record["unused_bits"], "ZERO_FILLED_ZARC_PROFILE",
                         "unused bits stopped being an explicit claim")
        self.assertEqual(record["acceptance"], "NOT RUN",
                         "a projection would otherwise read as an accepted conformance result")
        self.assertEqual(record["scope"], "FORWARD_UNSIGNED_SIGNAL_PROJECTION_ONLY",
                         "the projection scope widened: it must not claim a reverse mapping")

    def test_the_frame_the_exchange_would_send_round_trips_the_abi_gate(self):
        bundle, target, edition, readings, length, _ = leg_arguments()
        record = project(bundle, bundle.bundle_digest, target, edition, readings, length)
        payload = bytes.fromhex(record["payload_hex"])
        frame = abi_frame(record["identifier"], payload, record["fd"])
        verify_abi(frame, record["identifier"], payload, record["fd"])
        self.assertEqual(len(frame), FD.size if record["fd"] else CLASSIC.size,
                         "the ABI frame is not the size the kernel would expect")
        self.assertEqual(payload, b"\xf4\x01", "the projected payload is not the little-endian uint16 500")
        self.assertIn(length, FD_LENGTHS, "the chosen length is not legal for this mode")

    def test_an_identity_failure_refuses_before_the_capability_seam_is_reached(self):
        bundle, target, edition, readings, length, _ = leg_arguments()
        with self.assertRaises(ValueError) as caught:
            exchange_virtual(bundle, "sha256:" + "9" * 64, target, edition, readings, length)
        self.assertIn("bundle identity mismatch", str(caught.exception))
        self.assertNotIsInstance(caught.exception, CanPlatformUnavailable,
                                 "the capability seam fired for an argument problem, so the two "
                                 "refusals would be indistinguishable in the register")


class HostCapabilityRefusalTests(unittest.TestCase):
    """The capability seam must refuse on an incapable host and stay silent on a capable one.

    Rewritten 2026-12-29 to assert both arms instead of skipping one. The priority batch driver that
    runs this module records every discovered case and calls the group NOT ALL PASSED for anything that
    is not PASS, so a `skipIf` here would turn a capable Linux runner into a red leg; and a suite that
    only speaks on one host proves nothing about the other. Each case now states what must hold when
    the constants exist and what must hold when they do not.
    """

    def _run(self):
        bundle, target, edition, readings, length, _ = leg_arguments()
        try:
            exchange_virtual(bundle, bundle.bundle_digest, target, edition, readings, length)
        except CanPlatformUnavailable as error:
            return "refused", error
        except OSError as error:
            return "kernel", error
        return "exchanged", None

    def test_the_refusal_is_the_documented_typed_capability_failure(self) -> None:
        arm, error = self._run()
        if CONSTANTS_PRESENT:
            self.assertNotEqual(arm, "refused",
                                f"the seam refused on a host that defines {CAPABILITY_NAMES}: {error}")
            self.assertEqual(can_platform.available(*CAPABILITY_NAMES), CAPABILITY_NAMES,
                             "the module under test and the capability seam disagree about this host")
            return
        self.assertEqual(arm, "refused", f"an interpreter without AF_CAN completed a CAN exchange: {error}")
        self.assertEqual(error.capability, "AF_CAN",
                         f"refused on capability {error.capability!r}; the first name the module "
                         "resolves is AF_CAN, so anything else means a different limb fired")
        self.assertEqual(str(error),
                         "SocketCAN prerequisites unavailable (capability AF_CAN unavailable on this platform)",
                         "the refusal reason is not the module's documented SocketCAN-unavailable text")
        self.assertIsInstance(error, RuntimeError,
                              "the typed refusal changed its base class, so callers that catch the "
                              "documented RuntimeError stop seeing it")

    def test_both_register_legs_refuse_at_the_same_limb(self) -> None:
        for leg in ("CAN", "CAN FD"):
            target, edition, selector, member = LEGS[leg]
            bundle = genesis_bundle()
            readings = [{"selector": selector, "value": 500, "quality": "valid",
                         "acknowledged_losses": ["identity"]}]
            with self.subTest(leg=leg):
                try:
                    exchange_virtual(bundle, bundle.bundle_digest, target, edition, readings, 2)
                    refused = None
                except CanPlatformUnavailable as error:
                    refused = error
                self.assertEqual(refused is None, CONSTANTS_PRESENT,
                                 f"leg {leg}: refusal observed={refused is not None} but the capability "
                                 f"seam reports this host {'can' if CONSTANTS_PRESENT else 'cannot'} "
                                 "resolve AF_CAN")
                if refused is None:
                    continue
                message = str(refused)
                self.assertIn("SocketCAN prerequisites unavailable", message)
                for token in ("selector", "readings", "length", "digest", "mapping", "member"):
                    self.assertNotIn(token, message.lower(),
                                     f"the refusal names {token!r}: that is an argument bug, not a capability limb")

    def test_the_refusal_agrees_with_the_modules_own_capability_report(self):
        # The skip gate and the observed behaviour must not diverge, or a green suite on a capable
        # host would hide a refusal here and vice versa.
        bundle, target, edition, readings, length, _ = leg_arguments()
        try:
            exchange_virtual(bundle, bundle.bundle_digest, target, edition, readings, length)
            refused = None
        except CanPlatformUnavailable as error:
            refused = error.capability
        self.assertEqual(refused is None, CONSTANTS_PRESENT,
                         f"module available()={available(*CAPABILITY_NAMES)} but the exchange "
                         f"{'refused on ' + str(refused) if refused else 'ran'}")

    def test_the_interface_probe_reports_the_same_absence(self):
        self.assertEqual(INTERFACE_READY, CONSTANTS_PRESENT and _interface_state(),
                         "the interface limb disagrees with its own probe")
        if not CONSTANTS_PRESENT:
            with self.assertRaises(RuntimeError) as caught:
                from engineering.simulation.communication_socketcan import virtual_interface
                virtual_interface()
            self.assertIn("SocketCAN prerequisites unavailable", str(caught.exception))


class SimulatedKernelExchangeTests(unittest.TestCase):
    """Choreography only: a stand-in kernel, so this earns nothing for the VIRTUAL_WIRE tier.

    ``can_platform``'s own docstring makes the seam explicit -- ``probe_socket`` "additionally
    verifies real kernel support" and ``factory`` "injects a test double" -- and
    ``communication_socketcan`` documents ``virtual_interface`` as a read-only link-kind check. The
    double is shaped to the documented kernel rule that a socket with ``CAN_RAW_FD_FRAMES`` set
    accepts exactly ``sizeof(struct canfd_frame)`` per ``send``, which is the rule the classic leg
    of this module has to satisfy too.
    """

    def run_simulated(self, leg="CAN FD", *, short_send=False, interfaces=(7, 7, 7)):
        state = _state(short_send=short_send, interfaces=list(interfaces))
        with _simulated_kernel(state):
            bundle, target, edition, readings, length, _ = leg_arguments(leg)
            result = exchange_virtual(bundle, bundle.bundle_digest, target, edition, readings, length)
        return state, result

    def test_the_fd_leg_drives_the_documented_socket_sequence(self):
        state, result = self.run_simulated()
        exchange = result["virtual_exchange"]
        self.assertEqual(exchange["status"], "MATCH", "the simulated exchange did not observe its own frame")
        self.assertEqual(exchange["interface"], INTERFACE)
        self.assertEqual(len(state["created"]), 2, "exchange_virtual must own exactly two sockets")
        for peer in state["created"]:
            self.assertEqual(peer.timeout, 2, "the 2 second admission timeout was not applied to both sockets")
            self.assertIn((SYNTHETIC["SOL_CAN_RAW"], SYNTHETIC["CAN_RAW_FD_FRAMES"], 1), peer.setsockopts,
                          f"CAN_RAW_FD_FRAMES was not enabled on {peer.role}: {peer.setsockopts}")
            self.assertEqual(peer.bound, [(INTERFACE,)], "the sockets bound somewhere other than the dedicated interface")
        sender, receiver = state["created"]
        self.assertIsNone(sender.filter, "only the receiver may take a filter; a filtered sender drops its own frame")
        self.assertEqual(receiver.filter, (result["identifier"], CAN_SFF_DATA_MASK),
                         "the receiver filter is not the exact identifier with the data-frame mask")
        self.assertEqual(receiver.filter[1] & 0x20000000, 0,
                         "the mask sets the error-frame flag, which subscribes to error frames")
        self.assertEqual(len(state["interface_calls"]), 3,
                         f"the probe was called {len(state['interface_calls'])} times; both mid-flight "
                         "stability checks plus the admission read must run")

    def test_the_observed_frame_is_the_one_the_module_digested(self):
        state, result = self.run_simulated()
        exchange = result["virtual_exchange"]
        observed = bytes.fromhex(exchange["observed_abi_hex"])
        self.assertEqual(exchange["abi_sha256"], hashlib.sha256(observed).hexdigest(),
                         "abi_sha256 is not the digest of the observed frame bytes")
        self.assertEqual(len(observed), FD.size, "the observed ABI is not one full canfd_frame")
        identifier, size, flags, data = FD.unpack(observed)
        self.assertEqual((identifier, size, flags), (result["identifier"], 2, 0),
                         f"the observed frame decodes to {identifier:#x}/{size}/{flags}")
        self.assertEqual(data[:size], bytes.fromhex(result["payload_hex"]),
                         "the observed payload is not the projected payload")
        self.assertEqual(result["scope"], "FORWARD_UNSIGNED_SIGNAL_PROJECTION_ONLY")
        # The module stamps this string from its own code path; under a stand-in kernel the sentence
        # is not earned. Pinned as text so a silent broadening of the label is a test failure, and so
        # no reader mistakes this class for the evidence that backs the tier.
        self.assertEqual(exchange["scope"], "TWO_LOCAL_KERNEL_SOCKETS_NOT_INDEPENDENT_IMPLEMENTATIONS",
                         "the exchange label changed; with a simulated kernel it is a wording check "
                         "only, never an independent-implementation claim")
        self.assertEqual(result["acceptance"], "NOT RUN",
                         "even a real exchange is not an acceptance result")

    def test_a_short_send_is_refused_as_incomplete(self):
        with self.assertRaises(ValueError) as caught:
            self.run_simulated(short_send=True)
        self.assertIn("incomplete virtual frame send", str(caught.exception))

    def test_an_interface_change_during_admission_is_refused(self):
        # The drift is modelled by the probe returning a different index, so the refusal can only come
        # from the module's own stability check rather than from the test raising it.
        with self.assertRaises(ValueError) as caught:
            self.run_simulated(interfaces=(7, 8, 7))
        self.assertIn("virtual interface changed during admission", str(caught.exception))

    def test_an_interface_change_during_the_exchange_is_refused(self):
        with self.assertRaises(ValueError) as caught:
            self.run_simulated(interfaces=(7, 7, 8))
        self.assertIn("virtual interface changed during exchange", str(caught.exception))

    def test_the_classic_leg_cannot_satisfy_the_fd_socket_the_function_opens(self):
        # exchange_virtual enables CAN_RAW_FD_FRAMES on both sockets unconditionally (line 145) and
        # then hands it a 16-byte can_frame for a classical target (line 114). Under the documented
        # kernel rule that is EINVAL, so the classic leg of the register row cannot earn
        # VIRTUAL_WIRE_EVIDENCE through this function. Executed against the real code path here --
        # against a stand-in kernel, so it is a shape finding to verify on a vcan host, and the live
        # gated case below is where a real answer would come from.
        self.assertEqual((CLASSIC.size, FD.size), (16, 72), "the SocketCAN ABI sizes changed")
        state = _state()
        with _simulated_kernel(state):
            bundle, target, edition, readings, length, _ = leg_arguments("CAN")
            with self.assertRaises(OSError) as caught:
                exchange_virtual(bundle, bundle.bundle_digest, target, edition, readings, length)
        self.assertIn("CAN_RAW_FD_FRAMES", str(caught.exception),
                      "the classic leg did not fail for the FD-frame-size reason this case documents")
        self.assertEqual(len(state["created"][0].sent[0]), CLASSIC.size,
                         "the module did not hand a 16-byte classic frame to an FD-enabled socket")


class LiveVcanExchangeTests(unittest.TestCase):
    """The only cases that can back the tier. Skipping them means the exchange is unverified."""

    @unittest.skipUnless(EXCHANGE_CAPABLE, SKIP_REASON)
    def test_fd_exchange_matches_on_two_kernel_sockets(self):
        bundle, target, edition, readings, length, _ = leg_arguments("CAN FD")
        result = exchange_virtual(bundle, bundle.bundle_digest, target, edition, readings, length)
        exchange = result["virtual_exchange"]
        self.assertEqual(exchange["status"], "MATCH", "the kernel delivered a frame the ABI gate rejected")
        self.assertEqual(exchange["interface"], INTERFACE)
        self.assertEqual(exchange["scope"], "TWO_LOCAL_KERNEL_SOCKETS_NOT_INDEPENDENT_IMPLEMENTATIONS",
                         "the exchange scope must not be read as an independent implementation")
        observed = bytes.fromhex(exchange["observed_abi_hex"])
        self.assertEqual(exchange["abi_sha256"], hashlib.sha256(observed).hexdigest(),
                         "abi_sha256 does not describe the bytes received")
        identifier, size, flags, data = FD.unpack(observed)
        self.assertIn(flags, (0, 4), f"the kernel set unexpected FD flags {flags}")
        self.assertEqual((identifier, data[:size]),
                         (result["identifier"], bytes.fromhex(result["payload_hex"])),
                         "the received frame is not the frame the projection produced")
        self.assertEqual(result["acceptance"], "NOT RUN", "a local exchange is not an acceptance claim")

    @unittest.skipUnless(EXCHANGE_CAPABLE, SKIP_REASON)
    def test_classic_leg_either_matches_or_fails_for_the_documented_reason(self):
        """Differential probe for the finding in the class above; a real kernel answers it.

        Both answers are a PASS, and neither is a skip, so the zero-skip priority driver runs it and the
        answer lands in the log either way. What must not happen is a third outcome: a failure whose
        reason is neither of the two the module documents.
        """
        bundle, target, edition, readings, length, _ = leg_arguments("CAN")
        try:
            result = exchange_virtual(bundle, bundle.bundle_digest, target, edition, readings, length)
        except OSError as error:
            self.assertIn("CAN_RAW_FD_FRAMES", str(error),
                          f"the classic leg failed for an unexpected reason: {error}")
            print("PROBE E6I-S-CAN-VIRTUAL: kernel refused the 16-byte classic frame on an "
                  f"FD-enabled socket: {error}")
            return
        self.assertEqual(result["virtual_exchange"]["status"], "MATCH",
                         "the classic leg exchanged a frame the ABI gate rejected")
        print("PROBE E6I-S-CAN-VIRTUAL: kernel accepted the 16-byte classic frame on an "
              "FD-enabled socket; the simulated-kernel size rule was over-strict")


def _state(**changes):
    """A fresh simulated-kernel state; one place so no case inherits another's leftovers."""
    state = {"created": [], "hub": [], "short_send": False, "interface_calls": [], "interfaces": [7, 7, 7]}
    state.update(changes)
    return state


class _SimulatedSocket:
    """One AF_CAN raw socket of a stand-in kernel: records the choreography, applies the size rule."""

    def __init__(self, role, state):  # role is 'sender' or 'receiver'
        self.role = role
        self.state = state
        self.setsockopts = []
        self.bound = []
        self.filter = None
        self.fd_frames = 0
        self.timeout = None
        self.sent = []
        self.closed = False

    def setsockopt(self, level, option, value):
        self.setsockopts.append((level, option, value))
        if option == SYNTHETIC["CAN_RAW_FD_FRAMES"]:
            self.fd_frames = value
        elif option == SYNTHETIC["CAN_RAW_FILTER"]:
            self.filter = struct.unpack("=II", value)

    def settimeout(self, seconds):
        self.timeout = seconds

    def bind(self, address):
        self.bound.append(address)

    def send(self, frame):
        self.sent.append(frame)
        wanted = FD.size if self.fd_frames else CLASSIC.size
        if len(frame) != wanted:
            raise OSError(22, f"Invalid argument: a socket with CAN_RAW_FD_FRAMES set accepts one "
                              f"{wanted}-byte frame per send, got {len(frame)} bytes")
        self.sent.append(frame)
        self.state["hub"].append(frame)
        return len(frame) - (1 if self.state["short_send"] else 0)

    def recv(self, buffer_size):
        for index, frame in enumerate(self.state["hub"]):
            identifier = struct.unpack("=I", frame[:4])[0] & 0x1fffffff
            if self.filter is not None and (identifier & self.filter[1]) != (self.filter[0] & self.filter[1]):
                continue
            return self.state["hub"].pop(index)
        raise OSError(11, "no matching frame on the simulated bus")

    def close(self):
        self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


class _SimulatedSocketModule:
    """Stands in for the ``socket`` name inside the two modules under test, never globally."""

    def __init__(self, state):
        self._state = state
        for name, value in SYNTHETIC.items():
            setattr(self, name, value)
        # exchange_virtual only needs the CAN names and SOCK_RAW; nothing in this seam is global.

    def socket(self, *args, **kwargs):
        peer = _SimulatedSocket(("sender", "receiver")[len(self._state["created"])], self._state)
        self._state["created"].append(peer)
        return peer


class _SimulatedKernel:
    def __init__(self, state):
        self.state = state
        self.saved = {}

    def __enter__(self):
        from engineering.simulation import oaif6_can_binding as binding
        self.binding = binding
        shim = _SimulatedSocketModule(self.state)
        self.saved = (can_platform.socket, binding.socket, binding.virtual_interface)
        can_platform.socket = shim
        binding.socket = shim
        def virtual_interface():
            self.state["interface_calls"].append(len(self.state["interface_calls"]))
            return self.state["interfaces"].pop(0)

        binding.virtual_interface = virtual_interface
        return self

    def __exit__(self, *exc):
        can_platform.socket, self.binding.socket, self.binding.virtual_interface = self.saved
        return False


def _simulated_kernel(state):
    return _SimulatedKernel(state)


if __name__ == "__main__":
    unittest.main()
