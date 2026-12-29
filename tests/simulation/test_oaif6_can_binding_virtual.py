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

Four kinds of result live here and they are not interchangeable:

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
* :class:`SimulatedKernelFrameSizeRuleTests` -- the frame-size rule of that stand-in kernel graded
  directly, both arms, so a future edit to the model cannot silently reintroduce a rule Linux does
  not have. **This also earns nothing**: it describes the double, not the module and not a kernel.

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
#: The two ``errno`` values the simulated kernel returns, as Linux x86 numbers. Only the double
#: raises them and only these cases read them, so a Windows host is unaffected by their value.
LINUX_EINVAL, LINUX_EMSGSIZE = 22, 90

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
    double is shaped to the kernel rule that ``raw_sendmsg`` takes the frame class from the length
    of the write: a socket with ``CAN_RAW_FD_FRAMES`` set accepts ``sizeof(struct can_frame)`` or
    ``sizeof(struct canfd_frame)`` per ``send``, and a socket without that option accepts the
    classic size only. The 16-byte limb is measured, not assumed: the hosted ``vcan-zarc`` leg of
    verify-priority-batch.yml run 52605490462 (job 162782021423) accepted a classic frame on an
    FD-enabled socket and the classic leg came back ``MATCH``, which is the answer the earlier
    refusal-shaped model got wrong. :class:`SimulatedKernelFrameSizeRuleTests` grades that model.
    """

    def run_simulated(self, leg="CAN FD", *, short_send=False, interfaces=(7, 7, 7),
                      no_fd_option=False):
        state = _state(short_send=short_send, interfaces=list(interfaces),
                       fd_option_ignored=no_fd_option)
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

    def test_the_classic_leg_completes_on_the_fd_socket_the_function_opens(self):
        # The kernel answered this one. exchange_virtual enables CAN_RAW_FD_FRAMES on both sockets
        # unconditionally (line 145) and hands the classic leg a 16-byte can_frame (line 114), and a
        # real AF_CAN socket on a provisioned vcan takes that write and echoes it back: hosted run
        # 52605490462, job 162782021423, whose probe printed "kernel accepted the 16-byte classic
        # frame on an FD-enabled socket" and returned virtual_exchange.status == MATCH. The case that
        # used to live here asserted the opposite -- an OSError -- from a size rule the double had
        # invented, so it is retargeted at what the kernel does instead of being deleted. This is
        # still a stand-in kernel: it earns nothing for VIRTUAL_WIRE_EVIDENCE, which stays with
        # LiveVcanExchangeTests, and a pass here must never be read as interoperability evidence.
        self.assertEqual((CLASSIC.size, FD.size), (16, 72), "the SocketCAN ABI sizes changed")
        state, result = self.run_simulated(leg="CAN")
        sender, receiver = state["created"]
        self.assertIn((SYNTHETIC["SOL_CAN_RAW"], SYNTHETIC["CAN_RAW_FD_FRAMES"], 1),
                      sender.setsockopts, "the classic leg no longer runs on an FD-enabled socket, "
                                          "so it stops testing the pairing this case is about")
        self.assertEqual(sender.fd_frames, 1, "the sender did not end up with CAN_RAW_FD_FRAMES set")
        self.assertEqual([len(frame) for frame in sender.sent], [CLASSIC.size],
                         "the module did not hand exactly one 16-byte classic frame to the kernel")
        self.assertEqual(result["virtual_exchange"]["status"], "MATCH",
                         "the classic leg did not complete on an FD-enabled socket")
        observed = bytes.fromhex(result["virtual_exchange"]["observed_abi_hex"])
        self.assertEqual(len(observed), CLASSIC.size,
                         f"the double delivered a {len(observed)}-byte answer to a "
                         f"{CLASSIC.size}-byte classic write instead of the same size class")
        self.assertEqual(observed, sender.sent[0], "the observed frame is not the frame that was sent")
        self.assertEqual(CLASSIC.unpack(observed)[:2], (result["identifier"], 2),
                         "the observed classic frame does not carry the projected identifier/length")
        self.assertEqual(receiver.recv_buffers, [FD.size + 1],
                         "the module's read must stay large enough for either size class the kernel "
                         "can hand back on an FD-enabled socket")
        self.assertEqual(result["acceptance"], "NOT RUN",
                         "a completed exchange is not an acceptance result")
        self.assertEqual(result["virtual_exchange"]["scope"],
                         "TWO_LOCAL_KERNEL_SOCKETS_NOT_INDEPENDENT_IMPLEMENTATIONS",
                         "the exchange scope must not be read as an independent implementation")

    def test_the_fd_leg_refuses_when_the_kernel_did_not_enable_fd_frames(self):
        """The genuine refusal is kept: an FD write on a socket without the option is EMSGSIZE.

        ``fd_option_ignored`` makes the stand-in kernel drop the setsockopt, which is the only way
        this repository can exercise the arm Linux really enforces, because ``exchange_virtual``
        always requests the option. Without it the fixed double would accept 72 bytes anywhere and
        the size rule would be untested in its refusal direction.
        """
        state = _state(fd_option_ignored=True)
        with self.assertRaises(OSError) as caught, _simulated_kernel(state):
            bundle, target, edition, readings, length, _ = leg_arguments("CAN FD")
            exchange_virtual(bundle, bundle.bundle_digest, target, edition, readings, length)
        self.assertEqual(caught.exception.errno, LINUX_EMSGSIZE,
                         f"an FD frame on a non-FD socket failed with errno {caught.exception.errno}; "
                         f"expected the Linux EMSGSIZE arm ({LINUX_EMSGSIZE})")
        self.assertIn("CAN_RAW_FD_FRAMES", str(caught.exception),
                      "the refusal does not name the option whose absence it is about")
        sender, _receiver = state["created"][:2]
        self.assertEqual(sender.attempts, [FD.size], "the module never asked the kernel to send the frame")
        self.assertEqual(sender.sent, [], "a write the kernel refused was recorded as sent")
        self.assertEqual(state["hub"], [], "a refused write was published on the simulated bus")
        # The same socket still takes the classic ABI, so the refusal is about the size class and not
        # about the socket being unable to send at all.
        classic, _ = self.run_simulated(leg="CAN", no_fd_option=True)
        self.assertEqual(len(classic["created"][0].sent[0]), CLASSIC.size)

    def test_a_successful_send_is_recorded_once(self):
        """Regression guard for the double's own bookkeeping, which used to double-append.

        A doubled ``sent`` list is invisible to an assertion on ``sent[0]`` but would silently corrupt
        any later count of transmissions, so the ledger itself is pinned here.
        """
        state, result = self.run_simulated()
        sender, receiver = state["created"]
        self.assertEqual([len(frame) for frame in sender.sent], [FD.size],
                         "one accepted write must appear exactly once in the send ledger")
        self.assertEqual(sender.attempts, [FD.size],
                         "the attempt ledger must record the write the kernel was asked to make")
        self.assertEqual(receiver.sent, [], "the receiver never sends; a send appeared on it")
        self.assertEqual(state["hub"], [], "the frame the receiver took is still on the simulated bus")


class SimulatedKernelFrameSizeRuleTests(unittest.TestCase):
    """The stand-in kernel's own write rule, both directions, at the ABI boundary.

    These cases grade the double, not ``exchange_virtual`` and not a kernel: they exist because the
    last time this model was written down it acquired a rule Linux does not have (a 72-byte-only
    socket) and a case was built on top of it. Each frame here is produced by the module's own
    ``abi_frame`` packer, so a drift in either the packer or the model shows up as a failure.
    """

    def _socket(self, *, fd_option=True):
        state = _state()
        peer = _SimulatedSocket("sender", state)
        if fd_option:
            peer.setsockopt(SYNTHETIC["SOL_CAN_RAW"], SYNTHETIC["CAN_RAW_FD_FRAMES"], 1)
        return state, peer

    def test_an_fd_enabled_socket_accepts_both_frame_abi_sizes(self):
        # This is the positive control the hosted run supplied: 16 bytes on an FD-enabled socket is a
        # legal write, not an EINVAL. Refusing it is what made the old model over-strict.
        state, peer = self._socket()
        classic = abi_frame(0x123, b"\xf4\x01", False)
        fd = abi_frame(0x123, b"\xf4\x01", True)
        self.assertEqual((len(classic), len(fd)), (CLASSIC.size, FD.size))
        self.assertEqual(peer.fd_frames, 1, "the option under test did not reach the double")
        self.assertEqual(peer.send(classic), CLASSIC.size)
        self.assertEqual(peer.send(fd), FD.size)
        self.assertEqual([len(frame) for frame in peer.sent], [CLASSIC.size, FD.size],
                         "an FD-enabled socket refused, duplicated or reordered one of the two "
                         "frame sizes Linux accepts")
        self.assertEqual([len(frame) for frame in state["hub"]], [CLASSIC.size, FD.size],
                         "the accepted writes did not reach the simulated bus in order")

    def test_a_plain_socket_refuses_the_fd_write_and_takes_the_classic_one(self):
        state, peer = self._socket(fd_option=False)
        self.assertEqual(peer.fd_frames, 0, "a socket that was never given the option reports FD mode")
        with self.assertRaises(OSError) as caught:
            peer.send(abi_frame(0x123, b"\xf4\x01", True))
        self.assertEqual(caught.exception.errno, LINUX_EMSGSIZE,
                         "an FD-sized write on a non-FD socket is the one refusal this double must keep")
        self.assertIn("CAN_RAW_FD_FRAMES", str(caught.exception))
        self.assertEqual(peer.sent, [], "the refused write was recorded as transmitted")
        self.assertEqual(peer.attempts, [FD.size], "the refused write is not visible in the attempt ledger")
        self.assertEqual(state["hub"], [], "the refused write was published on the simulated bus")
        self.assertEqual(peer.send(abi_frame(0x123, b"\xf4\x01", False)), CLASSIC.size,
                         "a socket without CAN_RAW_FD_FRAMES must still take a classic frame")

    def test_any_other_write_length_is_refused_on_both_socket_kinds(self):
        for fd_option in (True, False):
            state, peer = self._socket(fd_option=fd_option)
            for size in (0, 8, CLASSIC.size - 1, CLASSIC.size + 1, 48, FD.size - 1, FD.size + 1):
                with self.subTest(fd_option=fd_option, size=size):
                    with self.assertRaises(OSError) as caught:
                        peer.send(b"\x00" * size)
                    self.assertEqual(caught.exception.errno, LINUX_EINVAL,
                                     f"a {size}-byte write failed with errno {caught.exception.errno}")
                    self.assertIn("bytes", str(caught.exception))
            self.assertEqual(peer.sent, [], "a rejected write was recorded as transmitted")
            self.assertEqual(state["hub"], [], "a rejected write was published on the simulated bus")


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
        """Differential probe of the frame-size rule the simulated kernel above now models.

        Both answers are a PASS, and neither is a skip, so the zero-skip priority driver runs it and the
        answer lands in the log either way. What must not happen is a third outcome: a failure whose
        reason is neither of the two the module documents. The printed sentences are kept byte-stable
        because ``wire_evidence_hosted_2026-12-29`` in the interop ledger cites the acceptance arm as it
        appeared in run 52605490462; the refusal arm would be new information, and would mean the model
        in :class:`SimulatedKernelFrameSizeRuleTests` has to be revisited rather than this print changed.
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
    state = {"created": [], "hub": [], "short_send": False, "interface_calls": [],
             "interfaces": [7, 7, 7],
             # Models a kernel that did not honour CAN_RAW_FD_FRAMES, so the FD leg still has a
             # reachable refusal path. Never set by the choreography cases.
             "fd_option_ignored": False}
    state.update(changes)
    return state


class _SimulatedSocket:
    """One AF_CAN raw socket of a stand-in kernel: records the choreography, applies the size rule.

    The accepted frame sizes are the kernel's, not an invention of this file: ``raw_sendmsg``
    distinguishes the two ABIs by the length of the write, so an FD-enabled ``CAN_RAW`` socket takes
    one ``struct can_frame`` (16 bytes) or one ``struct canfd_frame`` (72 bytes), while a socket
    without ``CAN_RAW_FD_FRAMES`` takes the classic one only. That is also why ``sent`` records what
    was accepted while ``attempts`` records what was asked: a write the kernel rejects never reaches
    the bus and is not a transmitted frame.
    """

    def __init__(self, role, state):  # role is 'sender' or 'receiver'
        self.role = role
        self.state = state
        self.setsockopts = []
        self.bound = []
        self.filter = None
        self.fd_frames = 0
        self.timeout = None
        self.sent = []
        self.attempts = []
        self.recv_buffers = []
        self.closed = False

    def setsockopt(self, level, option, value):
        self.setsockopts.append((level, option, value))
        if option == SYNTHETIC["CAN_RAW_FD_FRAMES"]:
            # ``fd_option_ignored`` models a kernel on which the option did not take, which is the
            # only way this double can still be asked for the refusal Linux really returns.
            self.fd_frames = 0 if self.state["fd_option_ignored"] else value
        elif option == SYNTHETIC["CAN_RAW_FILTER"]:
            self.filter = struct.unpack("=II", value)

    def settimeout(self, seconds):
        self.timeout = seconds

    def bind(self, address):
        self.bound.append(address)

    def send(self, frame):
        self.attempts.append(len(frame))
        if len(frame) == FD.size and not self.fd_frames:
            raise OSError(LINUX_EMSGSIZE,
                          f"Message too long: a socket without CAN_RAW_FD_FRAMES accepts at most "
                          f"{CLASSIC.size} bytes per send, got {len(frame)} bytes")
        if len(frame) not in (CLASSIC.size, FD.size):
            raise OSError(LINUX_EINVAL,
                          f"Invalid argument: a CAN_RAW socket accepts {CLASSIC.size} bytes "
                          f"(struct can_frame) or, with CAN_RAW_FD_FRAMES set, {FD.size} bytes "
                          f"(struct canfd_frame); got {len(frame)} bytes")
        self.sent.append(frame)
        self.state["hub"].append(frame)
        return len(frame) - (1 if self.state["short_send"] else 0)

    def recv(self, buffer_size):
        self.recv_buffers.append(buffer_size)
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
