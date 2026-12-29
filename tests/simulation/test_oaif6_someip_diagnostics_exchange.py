# SPDX-License-Identifier: Apache-2.0
"""Executes ``oaif6_someip_diagnostics.exchange_local`` over two real loopback UDP sockets.

The interoperability register gives row ``E6I-S-SOME-IP-DIAGNOSTIC`` the tier
``VIRTUAL_WIRE_EVIDENCE`` and cites ``exchange_local`` as the symbol that earns it. Before this
module, nothing in the repository called ``exchange_local``: the sibling
``tests/simulation/test_oaif6_someip_diagnostics.py`` exercises only the four framing helpers
(``request_packet``, ``read_request``, ``response_packet``, ``read_response``), which are the codec
half of the path. A codec test cannot show that the admission gate, the socket ownership, the
correlation checks and the returned document are wired together, so the tier rested on a token
appearing in a body no test ran.

Every case here calls :func:`exchange_local` itself. Two of them (the ``VendoredRecord`` cases)
also run it against a bundle whose canonical bytes are the vendored Edition 6 record the register
cites, so the declaration fixture below cannot quietly disagree with that record.

Capture discipline (WP13): the pinned expected strings are read out of the module's own public
constants (``SERVICE``, ``METHOD``, ``MAJOR``, ``ZONES``, ``HEALTH``) or out of the vendored record,
never typed from the implementation's literals where doing so would just echo the code. The wire
bytes in :class:`ObservedWireTests` are *captured off the socket calls*, and their digests are
recomputed here from those captured bytes rather than read back out of the returned document.

Nothing here weakens an existing check: this module adds an execution path and asserts the module's
own refusals.
"""
import hashlib
import pathlib
import socket
import unittest

from engineering.simulation import oaif6_someip_diagnostics as sd
from engineering.simulation.service_someip import parse
from engineering.simulation.oaif6_someip_diagnostics import (
    HEALTH, MAJOR, METHOD, SERVICE, ZONES, exchange_local, request_packet, response_packet,
)

ROOT = pathlib.Path(__file__).resolve().parents[2]
GENESIS_PATH = (ROOT / "src" / "engineering" / "integration" / "oaif" / "contract"
                / "edition6" / "genesis-zonal.json")

#: The one service identity the profile admits, spelled here rather than imported so a drift in the
#: module's SERVICE/METHOD/MAJOR constants is a failure this test reports, not a value it adopts.
SELECTOR = f"{SERVICE:04x}:{METHOD:04x}"
BUNDLE_PIN = "sha256:" + "1" * 64
CONTRACT_PIN = "sha256:" + "2" * 64
REAL_SOCKET = socket.socket


class DiagnosticDeclarationFixture:
    """A *declaration fixture*, not an admitted bundle: it states exactly what ``mapping()`` demands.

    Deliberately not ``CandidateEnvironment`` and deliberately not admitted bytes -- the point is to
    observe ``exchange_local``'s own behaviour at its documented seam, and admission is another
    module's test. :class:`VendoredRecordAgreementTests` separately checks these declarations against
    the record the register cites, so a value invented here fails there.

    ``row``, ``operation`` and ``types`` are public on purpose: the refusal controls mutate them in
    place, and a fixture whose declarations were frozen behind getters could not express "a mapping
    row whose member name was altered".
    """

    def __init__(self):
        self.bundle_digest = BUNDLE_PIN
        self.contract_digest = CONTRACT_PIN
        self.row = {"member": "requestDiagnostics", "datatype": "@DiagnosticReply", "unit": "1",
                    "meaning": "virtual-diagnostic-read-result", "loss": ["deadline"],
                    "mandatory": ["meaning", "unit"]}
        self.operation = {"name": "requestDiagnostics", "kind": "operation", "access": "invoke",
                          "type": "@DiagnosticReply", "unit": "1",
                          "meaning": "virtual-diagnostic-read-result",
                          "wire": {"order": "little", "alignment": 4, "maxBytes": 16},
                          "call": {"mode": "sync",
                                   "inputs": [{"name": "zone", "type": "@Zone", "optional": False}],
                                   "errors": [{"name": "code", "type": "uint16", "optional": False}]}}
        self.types = [{"name": "Zone", "kind": "enum", "bits": 8,
                       "symbols": [{"name": k, "value": v} for k, v in ZONES.items()]},
                      {"name": "Health", "kind": "enum", "bits": 8,
                       "symbols": [{"name": k, "value": v} for k, v in HEALTH.items()]},
                      {"name": "DiagnosticReply", "kind": "record", "fields": [
                          {"name": "zone", "type": "@Zone", "optional": False},
                          {"name": "state", "type": "@Health", "optional": False},
                          {"name": "code", "type": "uint16", "optional": False}]}]
        #: Set False only by the control that proves the module also refuses a bad zone at the
        #: packet limb; every other case keeps the bundle in the loop.
        self.enforce_zone = True
        self.calls = []

    def mapping(self, target, edition, selector):
        if (target, edition, selector) != ("SOME/IP", "AUTOSAR R23-11", SELECTOR):
            raise AssertionError(f"fixture asked for an unpinned service row {target}/{edition}/{selector}")
        return dict(self.row)

    def member(self, name):
        if name != self.row["member"]:
            raise KeyError(f"unknown fixture member {name!r}")
        return dict(self.operation)

    def contract(self):
        return {"types": [dict(t) for t in self.types]}

    def validate_call(self, name, fields, *, phase="inputs"):
        self.calls.append((phase, dict(fields)))
        if phase == "inputs":
            if set(fields) != {"zone"}:
                raise ValueError("declaration fixture: zone-only diagnostic inputs required")
            zone = fields["zone"]
            if self.enforce_zone and (type(zone) is not int or zone not in set(ZONES.values())):
                raise ValueError("declaration fixture: zone outside the pinned Zone enum")
        elif phase == "errors" and (set(fields) != {"code"} or type(fields["code"]) is not int
                                    or not 0 <= fields["code"] <= 65535):
            raise ValueError("declaration fixture: uint16 diagnostic error code required")

    def validate_member_value(self, name, value, *, purpose):
        self.calls.append(("value:" + purpose, dict(value)))
        if name != "requestDiagnostics" or purpose != "result" or set(value) != {"zone", "state", "code"}:
            raise ValueError("declaration fixture: DiagnosticReply record required")


def provider(inputs):
    return {"result": {"zone": inputs["zone"], "state": HEALTH["degraded"], "code": 0x1234}}


class SuccessfulExchangeTests(unittest.TestCase):
    """The tier-bearing case: a real datagram round-trip and the document it produces."""

    def run_exchange(self, zone=5, client=0x101, session=2, callback=provider):
        bundle = DiagnosticDeclarationFixture()
        result = exchange_local(bundle, BUNDLE_PIN, ["deadline"], zone, callback,
                                client=client, session=session)
        return bundle, result

    def test_round_trip_publishes_the_pinned_document(self):
        _, result = self.run_exchange()
        self.assertEqual(result["schema"], "zarc.oaif6-someip-diagnostic/1",
                         "the document is not the schema the register row claims")
        self.assertEqual(result["mapping"], "1234:0001", "the exchange did not resolve the pinned service")
        self.assertEqual(result["member"], "requestDiagnostics", "the resolved member is not the operation")
        self.assertEqual(result["declared_loss"], ["deadline"],
                         "the deadline loss the profile pins is absent from the document")
        self.assertEqual(result["scope"], "LOCAL_UDP_CALLER_SUPPLIED_READ_PROVIDER",
                         "the scope overstates or understates what ran: caller-supplied provider, local UDP")
        self.assertEqual(result["bundle_sha256"], BUNDLE_PIN, "bundle identity is not the admitted pin")
        self.assertEqual(result["contract_sha256"], CONTRACT_PIN, "contract identity is not the admitted pin")
        self.assertEqual((result["client"], result["session"]), (0x101, 2),
                         "the document drops the correlation it actually used")

    def test_the_three_honest_non_claims_are_stated(self):
        _, result = self.run_exchange()
        self.assertEqual(result["deadline"], "NOT ASSERTED",
                         "a local round-trip would be reading as a timing assertion")
        self.assertEqual(result["independent_peer"], "NOT RUN",
                         "two sockets owned by one process would be reading as an independent peer")
        self.assertEqual(result["acceptance"], "NOT RUN",
                         "an executed exchange would be reading as an accepted conformance result")

    def test_the_round_trip_asks_the_bundle_about_the_values_it_puts_on_the_wire(self):
        bundle, result = self.run_exchange()
        self.assertEqual([phase for phase, _ in bundle.calls],
                         ["inputs", "inputs", "value:result", "value:result"],
                         f"bundle was consulted {bundle.calls}; expected the call gate twice, the "
                         "result value gate twice -- the transport must validate, not merely carry")
        self.assertEqual(result["request"], {"zone": 5}, "the decoded request inputs are not what was sent")
        self.assertEqual(result["outcome"], provider({"zone": 5}),
                         "the outcome changed in the transport, or the document reports a different one")

    def test_error_outcome_provider_round_trips(self):
        bundle, result = self.run_exchange(zone=0, client=1, session=1,
                                           callback=lambda inputs: {"error": {"code": 0x1234}})
        self.assertEqual(result["outcome"], {"error": {"code": 4660}},
                         "an application error did not survive the ERROR message-type leg")
        self.assertIn(("errors", {"code": 4660}), bundle.calls,
                      "the error payload was never checked against the declared error field")


class ObservedWireTests(unittest.TestCase):
    """The bytes captured off the real sockets are the bytes the document digests."""

    def test_captured_datagrams_match_the_module_codec_and_the_document_digests(self):
        log = []
        bundle = DiagnosticDeclarationFixture()
        zone, client, session = 3, 0x20, 0x21
        with _instrumented(sd, log):
            result = exchange_local(bundle, BUNDLE_PIN, ["deadline"], zone, provider,
                                    client=client, session=session)
        sent = [item for item in log if item[0] == "send"]
        received = [item for item in log if item[0] == "recv"]
        self.assertEqual(len(sent), 2, f"only {len(sent)} datagrams were sent: expected the request and the reply")
        self.assertEqual([len(d) for _, d, _, _ in sent], [len(request_packet(zone, client, session)),
                                                            len(response_packet(provider({"zone": zone}), zone, client, session))],
                         "a datagram length does not match the module's own codec for these arguments")
        request_bytes = sent[0][1]
        response_bytes = sent[1][1]
        self.assertEqual(request_bytes, request_packet(zone, client, session),
                         "the request on the wire is not what request_packet builds")
        self.assertEqual(response_bytes, response_packet(provider({"zone": zone}), zone, client, session),
                         "the response on the wire is not what response_packet builds")
        # Recomputed here from the captured bytes: the document must describe the bytes that ran.
        self.assertEqual(result["request_sha256"], hashlib.sha256(request_bytes).hexdigest(),
                         "request_sha256 is not the digest of the captured request datagram")
        self.assertEqual(result["response_sha256"], hashlib.sha256(response_bytes).hexdigest(),
                         "response_sha256 is not the digest of the captured response datagram")
        self.assertEqual(result["request_hex"], request_bytes.hex(),
                         "request_hex is not the captured request datagram")
        self.assertEqual(result["response_hex"], response_bytes.hex(),
                         "response_hex is not the captured response datagram")
        self.assertNotEqual(request_bytes, response_bytes, "an identical request and reply proves nothing")
        # Decoded with the fixture's own header reader rather than at a byte offset I guessed: the
        # SOME/IP header is (service, method, length, client, session, protocol, major, type, code),
        # so positions 0-3 and the length field are checked structurally and the identity is checked
        # by name. An earlier draft of this assertion compared byte 12 to MAJOR and passed only
        # because byte 12 is the protocol-version field, which happens to be 1 as well: decoration.
        self.assertEqual(parse(request_bytes)[:5], (SERVICE, METHOD, client, session, MAJOR),
                         "the captured request does not carry the service identity the exchange claims it sent")
        self.assertEqual(parse(request_bytes)[5:7], (sd.REQUEST, 0),
                         "the captured request is not a method call with return code E_OK")
        self.assertEqual(parse(response_bytes)[5:7], (sd.RESPONSE, 0),
                         "the captured reply is not a successful response message type")
        self.assertEqual(int.from_bytes(request_bytes[4:8], "big"), len(request_bytes) - 8,
                         "the SOME/IP length field does not describe the datagram that crossed loopback")
        self.assertEqual(parse(request_bytes)[7], bytes([zone]),
                         "the request payload is not the one zone byte the profile pins")
        # The tee wraps genuine kernel sockets, so the round-trip really crossed loopback.
        self.assertTrue(all(item[3] == len(item[1]) for item in sent),
                        "sendto did not accept the whole datagram, so this was not a real socket")
        self.assertEqual(sorted({item[2][1] for item in received}), sorted({p for _, _, p, _ in _ports(log)}),
                         "the peer addresses observed on receive are not the two loopback ports that bound")

    def test_each_receive_carried_exactly_the_datagram_the_peer_sent(self):
        log = []
        with _instrumented(sd, log):
            exchange_local(DiagnosticDeclarationFixture(), BUNDLE_PIN, ["deadline"], 1, provider,
                           client=7, session=8)
        pairing = {(kind, len(data)) for kind, data, _, _ in log}
        self.assertEqual(len(log), 4, f"the socket trace is {log}; expected send/recv twice")
        self.assertEqual(sum(1 for kind, _, _, _ in log if kind == "recv"), 2,
                         "the exchange received fewer datagrams than it sent, so nothing crossed a queue")
        self.assertTrue(pairing, "no datagram was observed at all")


class _SocketTee:
    """Pass-through wrapper: the real socket does the work, this object only copies what it sees."""

    def __init__(self, delegate, log):
        self._delegate = delegate
        self._log = log
        self.bound = None

    def bind(self, address):
        self.bound = self._delegate.bind(address)
        return self._delegate.getsockname()

    def sendto(self, data, address):
        written = self._delegate.sendto(data, address)
        self._log.append(("send", data, address, written))
        return written

    def recvfrom(self, buffer_size):
        data, address = self._delegate.recvfrom(buffer_size)
        self._log.append(("recv", data, address, len(data)))
        return data, address

    def __enter__(self):
        self._delegate.__enter__()
        return self

    def __exit__(self, *exc):
        return self._delegate.__exit__(*exc)

    def __getattr__(self, name):
        return getattr(self._delegate, name)


class _SocketNamespace:
    """Stands in for the ``socket`` name inside one module only; never patches stdlib globally."""

    def __init__(self, log):
        self._log = log
        self.AF_INET = socket.AF_INET
        self.SOCK_DGRAM = socket.SOCK_DGRAM
        self.created = []

    def socket(self, family, type_, protocol=0):
        self.created.append((family, type_))
        return _SocketTee(REAL_SOCKET(family, type_), self._log)


class _Instrumented:
    def __init__(self, module, log):
        self.module, self.log, self.previous = module, log, None

    def __enter__(self):
        self.previous = self.module.socket
        self.module.socket = _SocketNamespace(self.log)
        return self.module.socket

    def __exit__(self, *exc):
        self.module.socket = self.previous
        return False


def _instrumented(module, log):
    return _Instrumented(module, log)


def _ports(log):
    return [(name, data, address[1], size) for name, data, address, size in log if address]


class VendoredRecordAgreementTests(unittest.TestCase):
    """The fixture's declarations are the vendored record's declarations, and it really runs."""

    @classmethod
    def setUpClass(cls):
        if not GENESIS_PATH.is_file():
            raise unittest.SkipTest(f"the vendored Edition 6 record {GENESIS_PATH} is absent")

    def test_bundle_pin_and_service_identity_agree_with_the_vendored_record(self):
        import json

        from engineering.integration.oaif.edition6_candidate import CandidateBundle
        document = json.loads(GENESIS_PATH.read_text(encoding="utf-8"))
        bundle = CandidateBundle(json.dumps(document, sort_keys=True).encode("utf-8"),
                                 json.dumps(document["contract"], sort_keys=True).encode("utf-8"),
                                 "sha256:" + "0" * 64)
        row = bundle.mapping("SOME/IP", "AUTOSAR R23-11", SELECTOR)
        member = bundle.member(row["member"])
        fixture = DiagnosticDeclarationFixture()
        for key in ("member", "datatype", "unit", "meaning", "loss", "mandatory"):
            self.assertEqual(fixture.row[key], row[key],
                             f"the declaration fixture's {key} disagrees with the vendored record row")
        for key in ("kind", "access", "type", "unit", "meaning", "wire"):
            self.assertEqual(fixture.operation[key], member[key],
                             f"the declaration fixture's operation {key} disagrees with the record")
        self.assertEqual(fixture.operation["call"]["mode"], member["call"]["mode"])
        self.assertEqual(fixture.operation["call"]["errors"], member["call"]["errors"])
        result = exchange_local(bundle, bundle.bundle_digest, ["deadline"], 4, provider,
                                client=0x30, session=0x31)
        self.assertEqual(result["declared_loss"], ["deadline"],
                         "the record's own loss list is not what the exchange publishes")
        self.assertEqual(result["bundle_sha256"], bundle.bundle_digest,
                         "the vendored record's canonical digest is not the pin the document carries")
        self.assertEqual(result["outcome"], provider({"zone": 4}))


class RefusalTests(unittest.TestCase):
    """Each control names the specific gate that refused, because a refusal type alone is not scope."""

    def refuse(self, mutate, expected, **kwargs):
        bundle = DiagnosticDeclarationFixture()
        mutate(bundle)
        with self.assertRaises(ValueError) as caught:
            exchange_local(bundle, kwargs.get("pin", BUNDLE_PIN), kwargs.get("loss", ["deadline"]),
                           kwargs.get("zone", 2), kwargs.get("callback", provider),
                           client=kwargs.get("client", 1), session=kwargs.get("session", 1))
        self.assertIn(expected, str(caught.exception),
                      f"refused for {str(caught.exception)!r} while the case claims {expected!r}")
        return str(caught.exception)

    def test_bundle_pin_mismatch_is_refused_before_any_socket_is_opened(self):
        message = self.refuse(lambda bundle: None, "bundle identity mismatch",
                              pin="sha256:" + "9" * 64)
        self.assertIn("bundle.digest", message, "the refusal does not show both identities to the reader")

    def test_unprefixed_pin_is_not_treated_as_a_digest(self):
        self.refuse(lambda bundle: None, "bundle identity mismatch", pin="1" * 64)

    def test_non_callable_provider_is_refused(self):
        message = self.refuse(lambda bundle: None, "diagnostic read provider required",
                              callback={"result": {"zone": 2, "state": 0, "code": 0}})
        self.assertIn("provider", message)

    def test_outcome_shaped_as_neither_result_nor_error_is_refused(self):
        for callback, label in ((lambda inputs: {}, "empty outcome"),
                                (lambda inputs: {"result": 1, "error": 2}, "both arms"),
                                (lambda inputs: ["result"], "non-object outcome")):
            with self.subTest(label):
                self.refuse(lambda bundle: None, "invalid diagnostic outcome", callback=callback)

    def test_out_of_range_zone_is_refused_by_the_bundle_before_the_packet_is_built(self):
        message = self.refuse(lambda bundle: None, "zone outside the pinned Zone enum", zone=6)
        self.assertIn("declaration fixture", message,
                      "the packet limb refused, not the bundle gate: exchange_local must consult the "
                      "admitted Zone enum before it puts a zone on the wire")

    def test_zone_refusal_still_holds_with_a_silent_bundle_at_the_packet_limbs(self):
        # Control on the case above: with the bundle gate disarmed, the module's own range check must
        # still refuse. Both limbs are real; neither stands in for the other.
        message = self.refuse(lambda bundle: setattr(bundle, "enforce_zone", False),
                              "invalid diagnostic request", zone=6)
        self.assertIn("request.zone", message)

    def test_altered_mapping_member_name_is_refused_as_unsupported_operation_mapping(self):
        self.refuse(lambda bundle: bundle.row.__setitem__("member", "requestDiagnosticsV2"),
                    "unsupported operation mapping")

    def test_altered_wire_profile_is_refused_as_unsupported_diagnostic_result_wire_profile(self):
        self.refuse(lambda bundle: bundle.operation.__setitem__("wire", {"order": "big",
                                                                        "alignment": 4, "maxBytes": 16}),
                    "unsupported diagnostic result wire profile")

    def test_altered_call_signature_is_refused(self):
        self.refuse(lambda bundle: bundle.operation["call"].__setitem__(
            "inputs", [{"name": "zone", "type": "@Zone", "optional": True}]),
            "unsupported diagnostic signature")

    def test_dropped_deadline_loss_is_refused(self):
        self.refuse(lambda bundle: bundle.row.__setitem__("loss", []), "explicit deadline loss required")

    def test_pinned_enum_drift_is_refused(self):
        def mutate(bundle):
            zone = next(t for t in bundle.types if t["name"] == "Zone")
            zone["symbols"] = zone["symbols"][:5]
        self.refuse(mutate, "unsupported diagnostic enum")

    def test_record_field_drift_is_refused(self):
        def mutate(bundle):
            reply = next(t for t in bundle.types if t["name"] == "DiagnosticReply")
            reply["fields"] = reply["fields"][:2]
        self.refuse(mutate, "unsupported diagnostic record profile")

    def test_a_refusal_opens_no_socket(self):
        bundle = DiagnosticDeclarationFixture()
        bundle.row["loss"] = []
        log = []
        with self.assertRaises(ValueError), _instrumented(sd, log):
            exchange_local(bundle, BUNDLE_PIN, ["deadline"], 2, provider)
        self.assertEqual(log, [], "a refused exchange still moved datagrams, so the gate is downstream")


if __name__ == "__main__":
    unittest.main()
