# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import re
import socket
import unittest

from engineering.simulation.diagnostic_doip import encode, receive

REPO_ROOT = Path(__file__).resolve().parents[2]
HEADER = REPO_ROOT / "src" / "runtime" / "core" / "include" / "zarc" / "doip.h"
RUNTIME = REPO_ROOT / "src" / "runtime" / "core" / "src" / "doip.c"


class DoIPRepresentationTests(unittest.TestCase):
    """Cross-representation pins: the C declaration and the fixture candidate agree."""

    def declared_types(self):
        text = HEADER.read_text(encoding="utf-8")
        self.assertIn("enum zarc_doip_type {", text)
        block = text.split("enum zarc_doip_type {", 1)[1].split("}", 1)[0]
        return {int(value, 16) for value in re.findall(r"=\s*(0x[0-9a-fA-F]{4})", block)}

    def test_fixture_types_diverge_from_the_runtime_by_documentation_only(self):
        from engineering.simulation.diagnostic_doip import SIZES
        declared, fixture = self.declared_types(), set(SIZES)
        self.assertTrue(declared, "the runtime declares no DoIP payload types")
        # 0x0000 and 0x8003 are stream-shaped fixture candidates the runtime does not
        # declare, so zarc_doip_frame_read rejects them; 0x0007 and 0x0008 (alive check)
        # are declared and handled natively but have no fixture path. Both directions are
        # recorded, not resolved: any new divergence fails here until it is chosen.
        self.assertEqual({0x0000, 0x8003}, fixture - declared)
        self.assertEqual({0x0007, 0x0008}, declared - fixture)

    def test_fixture_and_runtime_generic_header_versions_are_disjoint(self):
        fixture = 2
        text = HEADER.read_text(encoding="utf-8")
        runtime = int(re.search(r"#define\s+ZARC_DOIP_VERSION\s+0x([0-9a-fA-F]{2})u",
                                text).group(1), 16)
        self.assertEqual((fixture, runtime), (2, 3))
        # The candidate's fixture frames a version-2 generic header and the runtime frames
        # 0x03, and each side rejects the other's inverse-byte pair: encode() emits 02FD
        # while zarc_doip_frame_read accepts only 03FC. So the fixture cannot drive the
        # runtime and the runtime cannot drive the fixture, which is why the loopback
        # exchange below runs tester-to-tester in Python. Choosing one declared version is
        # a design decision; this pin only makes the split impossible to lose silently.
        self.assertEqual(encode(1, b"")[:2], b"\x02\xfd")
        self.assertNotEqual(encode(1, b"")[:2],
                            bytes([runtime, (~runtime) & 0xFF]))

    def test_declared_negative_acks_are_emitted_or_recorded_as_unreachable(self):
        declared = set(re.findall(r"#define\s+(ZARC_DOIP_ACK_\w+)",
                                  HEADER.read_text(encoding="utf-8")))
        self.assertTrue(declared, "the header declares no diagnostic negative ack codes")
        emitted = {name for name in declared
                   if re.search(r"\b" + name + r"\b", RUNTIME.read_text(encoding="utf-8"))}
        # TOO_LARGE is declared for the ISO 13400 table but the candidate bounds the frame
        # before a NACK can be formed: an oversized length returns ZARC_INVALID from
        # zarc_doip_frame_write, zarc_doip_frame_read and zarc_doip_send_diagnostic. A
        # reader that takes the four defines for four reachable outcomes is wrong, and if
        # the code ever emits it this pin has to be retired deliberately.
        self.assertEqual({"ZARC_DOIP_ACK_OK", "ZARC_DOIP_ACK_INVALID_SOURCE",
                          "ZARC_DOIP_ACK_UNREACHABLE"}, emitted)


class DoIPFramingTests(unittest.TestCase):
    def test_golden_and_two_messages(self):
        self.assertEqual(encode(1, b''), bytes.fromhex('02fd000100000000'))
        left, right = socket.socketpair()
        with left, right:
            right.settimeout(1)
            left.sendall(encode(1, b'') + encode(0, b'\x00'))
            self.assertEqual(receive(right), (1, b''))
            self.assertEqual(receive(right), (0, b'\x00'))
            self.assertEqual(right.gettimeout(), 1)

    def test_reject_header_before_body(self):
        for header in ('03fc000100000000', '02fd999900000000',
                       '02fd8001ffffffff', '02fd000100000001'):
            left, right = socket.socketpair()
            with left, right:
                right.settimeout(1)
                left.sendall(bytes.fromhex(header))
                with self.assertRaises(ValueError):
                    receive(right)

    def test_eof_and_timeout(self):
        left, right = socket.socketpair()
        with left, right:
            right.settimeout(.05)
            with self.assertRaises(TimeoutError):
                receive(right)
            left.sendall(b'\x02')
            left.shutdown(socket.SHUT_WR)
            with self.assertRaises(EOFError):
                receive(right)
        for kind, body in ((1, b'x'), (0x8001, b'x' * 257), (False, b'x')):
            with self.assertRaises(ValueError):
                encode(kind, body)


    def test_selected_private_route_exchange(self):
        from engineering.simulation.diagnostic_doip import Session

        def handler(request):
            self.assertEqual(request, b'\x22\x12\x34')
            return b'\x62\x12\x34ZARC'

        s = Session(0x0e00, 0x1000, handler)
        left, right = socket.socketpair()
        with left, right:
            for peer in (left, right):
                peer.settimeout(1)
            left.sendall(encode(0x0005, bytes.fromhex('0e000000000000')))
            s.step(right, authorized=True)
            self.assertEqual(receive(left), (0x0006, bytes.fromhex('0e0010001000000000')))
            left.sendall(encode(0x8001, bytes.fromhex('0e001000221234')))
            s.step(right, authorized=True)
            self.assertEqual(receive(left), (0x8002, bytes.fromhex('10000e0000')))
            self.assertEqual(receive(left), (0x8001, bytes.fromhex('10000e00621234') + b'ZARC'))
            s.close()
            self.assertFalse(s.active)

    def test_route_authority_and_inactive_refusal(self):
        from engineering.simulation.diagnostic_doip import Session
        activation = bytes.fromhex('0e000000000000')
        message = bytes.fromhex('0e001000221234')
        for kind, body, authorized in ((0x8001, message, True),
                                        (0x0005, activation, False),
                                        (0x0005, bytes.fromhex('0e010000000000'), True)):
            s = Session(0x0e00, 0x1000, lambda _: self.fail('unexpected handler'))
            with self.assertRaises(ValueError):
                s.handle(kind, body, authorized=authorized)
            self.assertTrue(s.closed)
            self.assertFalse(s.active)


    def test_actual_loopback_udp_discovery_and_tcp_uds(self):
        import multiprocessing as mp
        import struct
        from engineering.simulation.diagnostic_doip import serve_fixture

        # Independently authored peer framing, no provider constructors or parser.
        def wire(kind, payload=b''):
            return struct.pack('>BBHI', 2, 253, kind, len(payload)) + payload

        def read(stream, length):
            result = bytearray()
            while len(result) < length:
                part = stream.recv(length - len(result))
                if not part:
                    raise EOFError('fixture stream closed')
                result.extend(part)
            return bytes(result)

        def reply(stream):
            version, inverse, kind, length = struct.unpack('>BBHI', read(stream, 8))
            self.assertEqual((version, inverse), (2, 253))
            self.assertLessEqual(length, 256)
            return kind, read(stream, length)

        ctx = mp.get_context('spawn')
        ready, send = ctx.Pipe(False)
        provider = ctx.Process(target=serve_fixture, args=(send,), kwargs={'authorized': True})
        provider.start()
        send.close()
        try:
            self.assertTrue(ready.poll(4))
            udp_port, tcp_port = ready.recv()
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as discovery:
                discovery.settimeout(2)
                discovery.sendto(wire(1), ('127.0.0.1', udp_port))
                response, peer = discovery.recvfrom(256)
                self.assertEqual(peer, ('127.0.0.1', udp_port))
                self.assertEqual(response, wire(4, b'ZARC0000000000000' +
                                                bytes.fromhex('1000') + b'ZARC01ZARCG1' + b'\x00'))
            with socket.create_connection(('127.0.0.1', tcp_port), timeout=2) as tester:
                tester.sendall(wire(5, bytes.fromhex('0e000000000000')))
                self.assertEqual(reply(tester), (6, bytes.fromhex('0e0010001000000000')))
                for request, expected in (
                    (bytes.fromhex('221234'), bytes.fromhex('621234') + bytes(range(64))),
                    (bytes.fromhex('220001'), bytes.fromhex('7f2231')),
                    (bytes.fromhex('2e'), bytes.fromhex('7f2e11')),
                ):
                    tester.sendall(wire(0x8001, bytes.fromhex('0e001000') + request))
                    self.assertEqual(reply(tester), (0x8002, bytes.fromhex('10000e0000')))
                    self.assertEqual(reply(tester), (0x8001, bytes.fromhex('10000e00') + expected))
            self.assertEqual(provider.exitcode if provider.exitcode is not None else
                             (provider.join(4) or provider.exitcode), 0)
        finally:
            ready.close()
            if provider.is_alive():
                provider.terminate()
                provider.join(3)

    def test_identification_rejects_other_requests(self):
        from engineering.simulation.diagnostic_doip import identification
        for request in (b'', encode(0, b'\x00'), encode(1, b'') + b'x'):
            with self.assertRaises(ValueError):
                identification(request)


class ConnectionLimitTests(unittest.TestCase):
    """Declared fixture connection bound; not a production or network policy."""

    def test_gate_admits_up_to_the_declared_limit(self):
        from engineering.simulation.diagnostic_doip import ConnectionGate
        gate = ConnectionGate(1)
        self.assertTrue(gate.admit())
        self.assertFalse(gate.admit())
        self.assertFalse(gate.admit())
        self.assertEqual(gate.status(), {'limit': 1, 'admitted': 1, 'refused': 2})
        gate.decline()
        self.assertEqual(gate.status()['refused'], 3)
        wide = ConnectionGate(3)
        self.assertTrue(wide.admit())
        self.assertTrue(wide.admit())
        self.assertTrue(wide.admit())
        self.assertFalse(wide.admit())
        self.assertEqual(wide.status(), {'limit': 3, 'admitted': 3, 'refused': 1})

    def test_gate_rejects_invalid_limits(self):
        from engineering.simulation.diagnostic_doip import ConnectionGate
        for limit in (0, -1, 9, True, 1.0, '1'):
            with self.subTest(limit=limit):
                with self.assertRaises(ValueError):
                    ConnectionGate(limit)

    def test_serve_fixture_validates_connection_parameters(self):
        from engineering.simulation.diagnostic_doip import serve_fixture

        class Dummy:
            def send(self, _):
                pass

            def close(self):
                pass

        for kwargs in ({'max_connections': 0}, {'max_connections': 9},
                       {'refuse_window_s': -1}, {'refuse_window_s': 11},
                       {'refuse_window_s': True}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    serve_fixture(Dummy(), authorized=True, **kwargs)

    def test_beyond_limit_peer_receives_no_doip_service(self):
        import multiprocessing as mp
        import struct
        from engineering.simulation.diagnostic_doip import serve_fixture

        def wire(kind, payload=b''):
            return struct.pack('>BBHI', 2, 253, kind, len(payload)) + payload

        def read(stream, length):
            result = bytearray()
            while len(result) < length:
                part = stream.recv(length - len(result))
                if not part:
                    raise EOFError('fixture stream closed')
                result.extend(part)
            return bytes(result)

        def reply(stream):
            version, inverse, kind, length = struct.unpack('>BBHI', read(stream, 8))
            self.assertEqual((version, inverse), (2, 253))
            self.assertLessEqual(length, 256)
            return kind, read(stream, length)

        ctx = mp.get_context('spawn')
        ready, send = ctx.Pipe(False)
        provider = ctx.Process(target=serve_fixture, args=(send,),
                               kwargs={'authorized': True, 'max_connections': 1,
                                       'refuse_window_s': 4})
        provider.start()
        send.close()
        try:
            self.assertTrue(ready.poll(4))
            udp_port, tcp_port = ready.recv()
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as discovery:
                discovery.settimeout(2)
                discovery.sendto(wire(1), ('127.0.0.1', udp_port))
                response, peer = discovery.recvfrom(256)
                self.assertEqual(peer, ('127.0.0.1', udp_port))
                self.assertEqual(response, wire(4, b'ZARC0000000000000' +
                                                bytes.fromhex('1000') + b'ZARC01ZARCG1' + b'\x00'))
            with socket.create_connection(('127.0.0.1', tcp_port), timeout=2) as tester:
                tester.sendall(wire(5, bytes.fromhex('0e000000000000')))
                self.assertEqual(reply(tester), (6, bytes.fromhex('0e0010001000000000')))
                for request, expected in (
                    (bytes.fromhex('221234'), bytes.fromhex('621234') + bytes(range(64))),
                    (bytes.fromhex('220001'), bytes.fromhex('7f2231')),
                    (bytes.fromhex('2e'), bytes.fromhex('7f2e11')),
                ):
                    tester.sendall(wire(0x8001, bytes.fromhex('0e001000') + request))
                    self.assertEqual(reply(tester), (0x8002, bytes.fromhex('10000e0000')))
                    self.assertEqual(reply(tester), (0x8001, bytes.fromhex('10000e00') + expected))
            # The declared per-run limit is spent: a further peer attempting
            # activation is declined and receives no DoIP service.
            declined = False
            try:
                with socket.create_connection(('127.0.0.1', tcp_port), timeout=2) as extra:
                    extra.settimeout(2)
                    extra.sendall(wire(5, bytes.fromhex('0e000000000000')))
                    try:
                        reply(extra)
                    except (OSError, EOFError):
                        declined = True
            except ConnectionRefusedError:
                declined = True
            self.assertTrue(declined, 'a beyond-limit peer must receive no DoIP service')
            self.assertEqual(provider.exitcode if provider.exitcode is not None else
                             (provider.join(6) or provider.exitcode), 0)
        finally:
            ready.close()
            if provider.is_alive():
                provider.terminate()
                provider.join(3)


if __name__ == "__main__":
    unittest.main()
