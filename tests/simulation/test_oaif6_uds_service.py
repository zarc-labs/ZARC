# SPDX-License-Identifier: Apache-2.0
"""Executes the ZARC Edition 6 UDS layer against a ZARC-owned session model.

Every peer here is ZARC code: the endpoint is :class:`UdsEndpoint`, the bus is a
list in this file, and the frames are the ones ZARC's own CAN binding produces.
No ECU, no SocketCAN socket and no wall-clock quantity is involved, so nothing in
this module claims target behavior -- it pins ZARC's own reading of the request,
response, addressing, session and segmentation law, byte for byte.
"""
import unittest

from engineering.simulation.oaif6_can_binding import abi_frame, verify_abi
from engineering.simulation.communication_socketcan import CLASSIC
from engineering.simulation.oaif6_uds_service import (
    EMITTABLE, NRC_TABLE, SERVICE_TABLE, Answer, DiagnosticStack, P2Pair, Record, UdsEndpoint,
    UdsRefusal, build_request, decode_request, edition6_did_binding, edition6_read_projection,
    edition6_read_result, edition6_row_binding, edition6_write_leg, exchange_request,
    interpret_answer, nrc_label, negative_response, parse_session_timing, positive_response,
)
from engineering.simulation.oaif6_uds_transport import (
    FC_OVERFLOW, FC_WAIT, MAX_MESSAGE, IsoTpReceiver, IsoTpSender, parse_flow_control,
)

# The Edition 6 row keys the read leg. Its selector text is decimal, so the
# diagnostic identifier below is 1234 (0x04D2), not 0x1234; see
# test_selector_is_read_as_decimal_text.
EDITION6_DID = 0x04D2
EASY_VALUE = 0x0102
P2_GOLDEN = bytes((0x00, 0x32))          # p2_max 50
P2_STAR_GOLDEN = bytes((0x01, 0xF4))     # p2_star_max 500
RESPONSE_ID = 0x602
REQUEST_ID = 0x601


def make_endpoint(**changes):
    """One endpoint with a ZARC-owned store, then the caller's named flags applied."""
    endpoint = UdsEndpoint(
        records=(Record(EDITION6_DID, EASY_VALUE.to_bytes(2, "big")),
                 Record(0xF101, b"\x11" * 8, writable=True),
                 Record(0xF102, b"\x22" * 8, writable=True, min_security=2,
                        authenticated=True, condition="reception"),
                 Record(0xF104, b"\x33" * 4, min_security=3),
                 Record(0xF105, b"\x00", writable=True, authenticated=True),
                 Record(0xF106, b"\x44" * 40)),
        dtc_records=((0x00B100, 0x09), (0x00C200, 0x01), (0x00D300, 0x08)))
    for name, value in changes.items():
        setattr(endpoint, name, value)
    return endpoint


def single_frame(raw, identifier=REQUEST_ID):
    """One ISO-TP single frame carrying ``raw``, as ZARC's own sender builds it."""
    return IsoTpSender(identifier).begin(raw)[0]


class FakeBus:
    """An in-process CAN bus: it routes binding frames, it is not a socket."""

    def __init__(self):
        self.delivered = []
        self.drops = 0

    def publish(self, frames):
        for frame in frames:
            identifier, length, payload = CLASSIC.unpack(frame)
            verify_abi(frame, identifier, payload[:length], False)
            self.delivered.append((identifier, frame, payload[:length]))
        return len(frames)

    def for_identifier(self, identifier):
        """Every frame routed to ``identifier``, in arrival order."""
        return [frame for seen, frame, _data in self.delivered if seen == identifier]

    def messages(self, identifier, *, fd=False):
        """Reassemble what the bus carried for one identifier."""
        receiver = IsoTpReceiver(identifier, fd=fd)
        found = []
        for frame in self.for_identifier(identifier):
            result = receiver.feed(frame)
            if result["state"] == "complete":
                found.append(result["payload"])
        return found

    def expect_silence(self, identifier):
        frames = self.for_identifier(identifier)
        if frames:
            raise AssertionError(f"expected no frame for 0x{identifier:03X}, got {frames}")
        return True


class UdsResponseConstructionTests(unittest.TestCase):
    def test_positive_response_is_sid_plus_forty(self):
        self.assertEqual(positive_response(0x22, b"\x04\xd2\x01\x02").hex(), "6204d20102")
        self.assertEqual(positive_response(0x19).hex(), "59")

    def test_negative_response_is_three_bytes(self):
        self.assertEqual(negative_response(0x22, 0x31).hex(), "7f2231")
        self.assertEqual(negative_response(0x3e, 0x11).hex(), "7f3e11")

    def test_undocumented_negative_code_is_refused(self):
        with self.assertRaises(UdsRefusal) as caught:
            negative_response(0x22, 0x55)
        self.assertEqual(caught.exception.reason, "NRC_UNDECLARED")

    def test_nrc_labels_are_named_for_every_code(self):
        self.assertEqual(nrc_label(0x10), "generalReject")
        self.assertEqual(nrc_label(0x78), "responsePending")
        self.assertEqual(NRC_TABLE[0xF0]["status"], "manufacturer_specific_band")
        with self.assertRaises(UdsRefusal):
            nrc_label(0x99)

    def test_read_request_golden_bytes_and_decode(self):
        raw = build_request(0x22, body=EDITION6_DID.to_bytes(2, "big"))
        self.assertEqual(raw.hex(), "2204d2")
        self.assertEqual(decode_request(raw),
                         {"sid": 0x22, "subfunction": None, "suppress": False,
                          "body": b"\x04\xd2"})

    def test_write_request_carries_the_record(self):
        raw = build_request(0x2E, body=bytes((0xF1, 0x01)) + b"\xaa" * 4)
        self.assertEqual(raw.hex(), "2ef101" + "aa" * 4)

    def test_build_refuses_bad_shape(self):
        for args in (((0x2F),),):
            with self.subTest(args=args), self.assertRaises(UdsRefusal) as caught:
                build_request(*args)
            self.assertEqual(caught.exception.reason, "SERVICE_UNSUPPORTED")
        with self.assertRaises(UdsRefusal) as caught:
            build_request(0x10, 0x01, b"\x00")
        self.assertEqual(caught.exception.reason, "REQUEST_LENGTH")

    def test_suppression_bit_only_on_suppressible_services(self):
        self.assertEqual(build_request(0x3E, 0x00, suppress_positive=True).hex(), "3e80")
        with self.assertRaises(UdsRefusal) as caught:
            build_request(0x19, 0x01, b"\x01", suppress_positive=True)
        self.assertEqual(caught.exception.reason, "SUPPRESSION_UNSUPPORTED")
        self.assertEqual(caught.exception.nrc, 0x12)

    def test_decode_rejects_truncated_and_unknown(self):
        for raw in (b"", b"\x22\x04", b"\x31\x01", b"\x22\x04\xd2\x00"):
            with self.subTest(raw=raw.hex()), self.assertRaises(UdsRefusal):
                decode_request(raw)


class UdsNegativeResponseLawTests(unittest.TestCase):
    def test_unknown_service_refuses_service_not_supported(self):
        answer = exchange_request(make_endpoint(), b"\x2f\x01")
        self.assertEqual(answer.payload, bytes((0x7F, 0x2F, 0x11)))
        self.assertEqual(interpret_answer(answer, expected_sid=0x2F)["label"],
                         "serviceNotSupported")

    def test_unknown_subfunction_refuses_sub_function_not_supported(self):
        answer = exchange_request(make_endpoint(), b"\x10\x04")
        self.assertEqual(answer.payload.hex(), "7f1012")

    def test_reserved_subfunction_band_refuses_general_reject(self):
        answer = exchange_request(make_endpoint(), b"\x10\x55")
        self.assertEqual(answer.payload.hex(), "7f1010")

    def test_wrong_length_refuses_incorrect_length(self):
        answer = exchange_request(make_endpoint(), b"\x10\x01\x00")
        self.assertEqual(answer.payload.hex(), "7f1013")

    def test_every_negative_code_in_the_table_is_reachable(self):
        reached = {}

        def ask(raw, *, endpoint=None, tick=0, addressing="physical"):
            answer = exchange_request(endpoint or make_endpoint(), raw,
                                      addressing=addressing, tick=tick)
            if answer.kind == "pending":
                reached.setdefault(0x78, []).append(answer.payload)
            elif answer.kind == "negative":
                reached.setdefault(answer.nrc, []).append(answer.payload)
            return answer

        ask(b"\x2f\x01", endpoint=make_endpoint())                                  # 0x11
        ask(b"\x10\x04")                                                            # 0x12
        ask(b"\x10\x55")                                                            # 0x10
        ask(b"\x10\x01\x00")                                                        # 0x13
        ask(b"\x22\xff\xff", endpoint=make_endpoint())                              # 0x31
        ask(b"\x22\xf1\x04", endpoint=make_endpoint())                              # 0x33
        ask(b"\x22\xf1\x04", endpoint=make_endpoint(security_level=1))               # 0x27
        ask(b"\x11\x01", endpoint=make_endpoint(reset_prevented=True))              # 0x25
        ask(b"\x11\x01", endpoint=make_endpoint(silent=True))                        # 0xF0
        ask(b"\x11\x01", endpoint=make_endpoint(busy_operation=True))               # 0x21
        ask(b"\x19\x01\x01", endpoint=make_endpoint(dtc_store_available=False))     # 0x24
        ask(b"\x19\x04\x00\x00\xb1\x00", endpoint=make_endpoint())                  # 0x7E
        busy = make_endpoint()
        busy.pending = {"sid": 0x11, "ready_at": 9, "final": b""}
        ask(b"\x10\x01", endpoint=busy)                                             # 0x23
        ask(b"\x11\x01", endpoint=make_endpoint(max_response_bytes=4095))           # control
        ask(b"\x19\x04\x00\x00\xb1\x00", endpoint=make_endpoint(session="extended",
                                                                 dtc_setting="off"))  # 0x22
        ask(b"\x2e\xf1\x05\x01", endpoint=make_endpoint(session="extended"))        # 0x34
        ask(b"\x22\xf1\x06", endpoint=make_endpoint(max_response_bytes=4))          # 0x14
        ask(b"\x19\x01\x01", endpoint=make_endpoint(session="programming"))           # 0x7F
        # responsePending on the wire, then the write-leg codes inside the model.
        pending = make_endpoint()
        pending.queue_pending(0x11, 5, final=b"\x01\x02")
        ask(b"\x11\x01", endpoint=pending, tick=1)
        self.assertEqual(set(reached), {0x10, 0x11, 0x12, 0x13, 0x14, 0x21, 0x22, 0x23, 0x24,
                                        0x25, 0x27, 0x31, 0x33, 0x34, 0x78, 0x7E, 0x7F, 0xF0})
        self.assertEqual(reached[0x78], [bytes((0x7F, 0x11, 0x78))])
        self.assertEqual(EMITTABLE, frozenset(NRC_TABLE),
                         "the reachable sweep must cover the whole declared table")

    def test_transport_carries_the_remaining_codes(self):
        receiver = IsoTpReceiver(RESPONSE_ID)
        cts = receiver.flow_frame()
        wait = receiver.flow_frame(fs=FC_WAIT)
        overflow = receiver.flow_frame(fs=FC_OVERFLOW)
        self.assertEqual(CLASSIC.unpack(cts)[2][:3], bytes((0x30, 0, 0)))
        self.assertEqual(CLASSIC.unpack(wait)[2][0], 0x31)
        self.assertEqual(CLASSIC.unpack(overflow)[2][0], 0x32)
        self.assertEqual(parse_flow_control(cts)["fs"], 0)
        self.assertIsNone(parse_flow_control(wait)["stmin_ticks"])
        second = IsoTpSender(RESPONSE_ID, max_waits=1)
        second.begin(b"\x22" * 40)
        self.assertEqual(second.continue_with(wait, tick=1), ())
        with self.assertRaises(UdsRefusal) as caught:
            second.continue_with(wait, tick=2)
        self.assertEqual((caught.exception.reason, caught.exception.nrc),
                         ("TRANSFER_SUSPENDED", 0x71))
        third = IsoTpSender(RESPONSE_ID)
        third.begin(b"\x22" * 40)
        self.assertTrue(third.continue_with(cts, tick=1))
        self.assertTrue(third.finished())
        fourth = IsoTpSender(RESPONSE_ID)
        fourth.begin(b"\x22" * 40)
        with self.assertRaises(UdsRefusal) as declined:
            fourth.continue_with(overflow, tick=1)
        self.assertEqual((declined.exception.reason, declined.exception.nrc),
                         ("TRANSFER_OVERFLOW", 0x72))

    def test_receiver_declines_an_oversized_download(self):
        sender = IsoTpSender(RESPONSE_ID)
        strict = IsoTpReceiver(RESPONSE_ID, capacity=1024)
        frames = sender.begin(b"\x22" * 2048)
        with self.assertRaises(UdsRefusal) as caught:
            strict.feed(frames[0])
        self.assertEqual((caught.exception.reason, caught.exception.nrc),
                         ("TRANSFER_NOT_ACCEPTED", 0x70))
        loose = IsoTpReceiver(RESPONSE_ID)
        self.assertEqual(loose.feed(frames[0])["state"], "flow_control_needed")


class UdsSessionStateTests(unittest.TestCase):
    def test_session_control_returns_p2_pair_as_data(self):
        answer = exchange_request(make_endpoint(), b"\x10\x03")
        self.assertEqual(answer.payload.hex(), "5003" + P2_GOLDEN.hex() + P2_STAR_GOLDEN.hex())
        parsed = parse_session_timing(answer.payload)
        self.assertEqual(parsed["session"], "extended")
        self.assertEqual((parsed["timing"].p2_max, parsed["timing"].p2_star_max), (50, 500))

    def test_p2_pair_order_is_enforced(self):
        with self.assertRaises(UdsRefusal) as caught:
            P2Pair(500, 50)
        self.assertEqual(caught.exception.reason, "TIMING_ORDER")
        with self.assertRaises(UdsRefusal):
            P2Pair(0, 50)

    def test_no_sleeping_and_no_clock_in_the_module(self):
        import engineering.simulation.oaif6_uds_service as service
        import engineering.simulation.oaif6_uds_transport as transport
        for module in (service, transport):
            source = __import__("inspect").getsource(module)
            for needle in ("import time", "import datetime", "time.sleep", "monotonic"):
                self.assertNotIn(needle, source, f"{module.__name__} must not touch a clock")

    def test_services_outside_their_session_refuse(self):
        endpoint = make_endpoint()
        exchange_request(endpoint, b"\x10\x03")
        self.assertEqual(endpoint.session, "extended")
        answer = exchange_request(endpoint, b"\x85\x01")
        self.assertEqual(answer.kind, "positive")
        self.assertEqual(endpoint.dtc_setting, "off")
        default = make_endpoint()
        self.assertEqual(exchange_request(default, b"\x85\x01").payload.hex(), "7f857f")
        self.assertEqual(exchange_request(default, b"\x2e\xf1\x01\x01").payload.hex(), "7f2e7f")

    def test_sub_function_known_but_not_in_session_refuses_0x7e(self):
        answer = exchange_request(make_endpoint(), b"\x19\x04\x00\x00\xb1\x00")
        self.assertEqual(answer.payload.hex(), "7f197e")

    def test_response_pending_semantics_use_ticks(self):
        endpoint = make_endpoint()
        endpoint.queue_pending(0x11, 5, final=b"\x99\x88")
        early = exchange_request(endpoint, b"\x11\x01", tick=0)
        self.assertEqual(early.kind, "pending")
        self.assertEqual(early.nrc, 0x78)
        self.assertEqual(early.payload.hex(), "7f1178")
        interpreted = interpret_answer(early, timing=endpoint.timing, elapsed=1)
        self.assertEqual(interpreted["ready_at"], 5)
        other = exchange_request(endpoint, b"\x22\x04\xd2", tick=2)
        self.assertEqual(other.payload.hex(), "7f2221")
        self.assertEqual(exchange_request(endpoint, b"\x11\x01", tick=4).payload.hex(), "7f1178")
        late = exchange_request(endpoint, b"\x11\x01", tick=5)
        self.assertEqual(late.kind, "positive")
        self.assertEqual(late.payload.hex(), "519988")
        self.assertIsNone(endpoint.pending)

    def test_read_dtc_information_subfunctions(self):
        endpoint = make_endpoint()
        exchange_request(endpoint, b"\x10\x03")
        count = exchange_request(endpoint, b"\x19\x01\x09")
        self.assertEqual(count.payload.hex(), "5901" + "09" + "0003")
        listing = exchange_request(endpoint, b"\x19\x02\x08")
        self.assertEqual(listing.payload.hex(), "590209" + "00b10009" + "00d30008")
        snapshot = exchange_request(endpoint, b"\x19\x04\x00\xb1\x00\x01")
        self.assertEqual(snapshot.payload.hex(), "5904" + "09" + "00b10001" + "0101")
        self.assertEqual(exchange_request(endpoint, b"\x19\x04\x00\xb1\x00\x00").payload.hex(),
                         "7f1931")
        self.assertEqual(exchange_request(endpoint, b"\x19\x04\x00\x99\x99\x01").payload.hex(),
                         "7f1931")

    def test_p2_window_exceeded_is_refused_by_the_tester(self):
        answer = exchange_request(make_endpoint(), b"\x10\x01")
        timing = P2Pair(50, 500)
        self.assertEqual(interpret_answer(answer, timing=timing, elapsed=500)["kind"], "positive")
        with self.assertRaises(UdsRefusal) as caught:
            interpret_answer(answer, timing=timing, elapsed=501)
        self.assertEqual(caught.exception.reason, "P2_WINDOW_EXCEEDED")

    def test_negotiated_budget_too_small_refuses_the_answer(self):
        answer = exchange_request(make_endpoint(), b"\x22\xf1\x06")
        self.assertEqual(len(answer.payload), 43)
        with self.assertRaises(UdsRefusal) as caught:
            interpret_answer(answer, max_response_bytes=42)
        self.assertEqual((caught.exception.reason, caught.exception.nrc),
                         ("P2_PAYLOAD_TOO_LONG", 0x14))

    def test_ecu_reset_restores_default_session(self):
        endpoint = make_endpoint()
        exchange_request(endpoint, b"\x10\x03")
        endpoint.grant_security(2)
        self.assertEqual(endpoint.session, "extended")
        answer = exchange_request(endpoint, b"\x11\x01")
        self.assertEqual(answer.payload.hex(), "51")
        self.assertEqual((endpoint.session, endpoint.security_level, endpoint.dtc_setting),
                         ("default", 0, "on"))


class UdsAddressingTests(unittest.TestCase):
    def test_functional_request_never_yields_a_positive_frame(self):
        endpoint = make_endpoint()
        answer = exchange_request(endpoint, b"\x10\x01", addressing="functional")
        self.assertEqual(answer.kind, "suppressed")
        self.assertEqual(answer.payload, b"")
        self.assertEqual(endpoint.session, "default")
        self.assertEqual(interpret_answer(answer, addressing="functional"),
                         {"kind": "no_frame", "payload": b""})

    def test_functional_read_of_a_defined_did_is_silent(self):
        answer = exchange_request(make_endpoint(), build_request(0x22, body=b"\x04\xd2"),
                                  addressing="functional")
        self.assertEqual(answer.kind, "suppressed")
        self.assertEqual(answer.payload, b"")

    def test_functional_negative_only_for_service_or_subfunction(self):
        endpoint = make_endpoint()
        rejected = exchange_request(endpoint, b"\x2f\x01", addressing="functional")
        self.assertEqual(rejected.kind, "negative")
        self.assertEqual(rejected.payload.hex(), "7f2f11")
        muted = exchange_request(endpoint, b"\x19\x01\x01", addressing="functional")
        self.assertEqual(muted.kind, "suppressed")

    def test_interpreting_a_functional_positive_frame_is_refused(self):
        forged = Answer("positive", b"\x50\x01", sid=0x10, session="default",
                        addressing="functional")
        with self.assertRaises(UdsRefusal) as caught:
            interpret_answer(forged, addressing="functional")
        self.assertEqual(caught.exception.reason, "FUNCTIONAL_RESPONSE_INTERPRETATION")

    def test_interpreting_a_physical_frame_as_functional_is_refused(self):
        answer = exchange_request(make_endpoint(), b"\x10\x01")
        with self.assertRaises(UdsRefusal) as caught:
            interpret_answer(answer, addressing="functional")
        self.assertEqual(caught.exception.reason, "ANSWER_ADDRESSING")

    def test_suppressed_request_expects_no_frame_on_the_bus(self):
        bus, stack = FakeBus(), DiagnosticStack(make_endpoint())
        frames = stack.submit_frames([single_frame(build_request(0x3E, 0x00,
                                                                suppress_positive=True))])
        bus.publish(frames)
        self.assertEqual(list(frames), [])
        bus.expect_silence(RESPONSE_ID)
        self.assertEqual([row["kind"] for row in stack.endpoint.log], ["suppressed"])

    def test_suppression_bit_on_unsuppressible_service_refuses(self):
        answer = exchange_request(make_endpoint(), b"\x19\x81\x01")
        self.assertEqual(answer.payload.hex(), "7f1912")

    def test_control_dtc_setting_suppressed_still_applies(self):
        endpoint = make_endpoint()
        exchange_request(endpoint, b"\x10\x03")
        answer = exchange_request(endpoint, b"\x85\x81")
        self.assertEqual(answer.kind, "suppressed")
        self.assertEqual(endpoint.dtc_setting, "off")


class UdsMultiFrameTests(unittest.TestCase):
    def test_single_frame_round_trip(self):
        sender, receiver = IsoTpSender(RESPONSE_ID), IsoTpReceiver(RESPONSE_ID)
        frames = sender.begin(b"\x22\x04\xd2")
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].hex(), "0206000008000000032204d200000000")
        result = receiver.feed(frames[0])
        self.assertEqual(result["state"], "complete")
        self.assertEqual(result["payload"], b"\x22\x04\xd2")
        self.assertTrue(sender.finished())

    def test_first_frame_uses_the_twelve_bit_length(self):
        sender = IsoTpSender(RESPONSE_ID)
        payload = bytes(range(60))
        frame = sender.begin(payload)[0]
        data = CLASSIC.unpack(frame)[2]
        self.assertEqual(data[0], 0x10 | (60 >> 8))
        self.assertEqual(data[1], 60 & 0xFF)

    def test_boundary_above_0x1000_uses_the_escape_first_frame(self):
        total = 0x1100  # 4352 bytes: the 12-bit length field cannot hold it
        payload = bytes((index & 0xFF for index in range(total)))
        sender = IsoTpSender(RESPONSE_ID)
        receiver = IsoTpReceiver(RESPONSE_ID)
        first = sender.begin(payload)[0]
        self.assertEqual(first.hex(), "02060000080000001000000011000001")
        verify_abi(first, RESPONSE_ID, CLASSIC.unpack(first)[2], False)
        out = receiver.feed(first)
        self.assertEqual(out["state"], "flow_control_needed")
        self.assertEqual(CLASSIC.unpack(out["flow_frame"])[2][0], 0x30)
        control = parse_flow_control(out["flow_frame"])
        self.assertEqual(control["fs"], 0)
        tick = 0
        assembled = None
        while not sender.finished():
            for frame in sender.continue_with(out["flow_frame"], tick=tick):
                result = receiver.feed(frame, tick=tick)
                if result["state"] == "complete":
                    assembled = result["payload"]
            tick += 1
        self.assertEqual(assembled, payload)
        self.assertEqual(len(assembled), total)
        # One escape first frame carrying six payload bytes, then seven bytes
        # per consecutive frame: ceil((4352 - 6) / 7) = 621 frames in all.
        cf_count = -(-(total - 6) // 7)
        self.assertEqual(receiver.received, 1 + cf_count)
        self.assertEqual(receiver.received, 622)

    def test_consecutive_frames_number_in_order_and_wrap(self):
        sender = IsoTpSender(RESPONSE_ID)
        receiver = IsoTpReceiver(RESPONSE_ID)
        frames = list(sender.begin(b"\xa5" * 300))
        out = receiver.feed(frames[0])
        frames += sender.continue_with(out["flow_frame"], tick=0)
        sequences = [CLASSIC.unpack(frame)[2][0] & 0xF for frame in frames[1:]]
        self.assertEqual(sequences[:16], list(range(1, 16)) + [0])
        self.assertEqual(sequences[15], 0)
        self.assertEqual(sequences[-1], (len(sequences)) % 16)

    def test_out_of_order_consecutive_frame_is_refused(self):
        sender = IsoTpSender(RESPONSE_ID)
        receiver = IsoTpReceiver(RESPONSE_ID)
        receiver.feed(sender.begin(b"\xa5" * 300)[0])
        frames = sender.continue_with(receiver.flow_frame(), tick=1)
        bad = abi_frame(RESPONSE_ID, bytes((0x29,)) + b"\xa5" * 7, False)
        self.assertEqual(len(bad), 16)
        with self.assertRaises(UdsRefusal) as caught:
            receiver.feed(bad)
        self.assertEqual((caught.exception.reason, caught.exception.nrc), ("BLOCK_SEQUENCE", 0x73))
        self.assertTrue(frames)

    def test_block_size_and_stmin_are_carried_as_data(self):
        sender = IsoTpSender(RESPONSE_ID)
        receiver = IsoTpReceiver(RESPONSE_ID)
        payload = b"\x5a" * 100
        receiver.feed(sender.begin(payload)[0])
        fc = receiver.flow_frame(block_size=2, stmin_ticks=3)
        self.assertEqual(CLASSIC.unpack(fc)[2][:3], bytes((0x30, 2, 3)))
        # stmin 3 gates each consecutive frame by the logical tick, and block
        # size 2 stops the block after two frames.
        self.assertEqual(len(sender.continue_with(fc, tick=10)), 1)
        self.assertFalse(sender.finished())
        self.assertEqual(sender.continue_with(fc, tick=11), ())
        self.assertEqual(len(sender.continue_with(fc, tick=13)), 1)
        unspaced = IsoTpSender(RESPONSE_ID)
        peer = IsoTpReceiver(RESPONSE_ID)
        unspaced.begin(b"\x5a" * 100)
        plain = peer.flow_frame(block_size=2, stmin_ticks=0)
        self.assertEqual(len(unspaced.continue_with(plain, tick=0)), 2)
        self.assertFalse(unspaced.finished())
        self.assertEqual(len(unspaced.continue_with(plain, tick=0)), 2)

    def test_malformed_frames_are_refused(self):
        good = abi_frame(RESPONSE_ID, b"\x22\x04\xd2", False)
        receiver = IsoTpReceiver(RESPONSE_ID)
        cases = (
            (abi_frame(0x500, b"\x22\x04\xd2", False), "FRAME_ADDRESS"),
            (abi_frame(RESPONSE_ID, b"\x22\x04\xd2", False)[:15], "FRAME_SIZE"),
            (abi_frame(RESPONSE_ID, b"\x10\x64\x22\x22", False), "FRAME_DLC"),
            (abi_frame(RESPONSE_ID, b"\x42\x04\xd2", False), "PCI_UNKNOWN"),
            (b"not a frame", "FRAME_SIZE"),
        )
        for frame, token in cases:
            with self.subTest(token=token), self.assertRaises(UdsRefusal) as caught:
                receiver.feed(frame)
            self.assertEqual(caught.exception.reason, token)
        self.assertEqual(CLASSIC.unpack(good)[2][:3], b"\x22\x04\xd2")

    def test_cannot_open_two_transfers_at_once(self):
        sender = IsoTpSender(RESPONSE_ID)
        sender.begin(b"\xa5" * 40)
        with self.assertRaises(UdsRefusal) as caught:
            sender.begin(b"\xa5" * 40)
        self.assertEqual(caught.exception.reason, "TRANSFER_ACTIVE")

    def test_can_fd_frames_use_the_sixty_four_byte_abi(self):
        sender = IsoTpSender(RESPONSE_ID, fd=True)
        receiver = IsoTpReceiver(RESPONSE_ID, fd=True)
        payload = bytes(range(64)) * 3
        frames = sender.begin(payload)
        self.assertEqual(len(frames[0]), 72)
        result = receiver.feed(frames[0])
        self.assertEqual(result["state"], "flow_control_needed")
        collected = list(frames)
        tick = 0
        while not sender.finished():
            collected += sender.continue_with(result["flow_frame"], tick=tick)
            tick += 1
        self.assertGreater(len(collected), 2)
        self.assertEqual(len(frames[0]), 72)
        assembled = None
        for frame in collected[1:]:
            answer = receiver.feed(frame)
            if answer["state"] == "complete":
                assembled = answer["payload"]
        self.assertEqual(assembled, payload)


class UdsStackExchangeTests(unittest.TestCase):
    def test_large_request_reassembles_then_answers_over_the_bus(self):
        endpoint = make_endpoint()
        stack, bus = DiagnosticStack(endpoint, request_id=REQUEST_ID,
                                     response_id=RESPONSE_ID), FakeBus()
        request = build_request(0x2E, body=bytes((0xF1, 0x01)) + b"\x77" * 40)
        sender = IsoTpSender(REQUEST_ID)
        # Writing is only answerable outside the default session, so the
        # session change travels over the same bus as a single frame first.
        opener = stack.submit_frames([single_frame(build_request(0x10, 0x03))])
        bus.publish(opener)
        self.assertEqual(bus.messages(RESPONSE_ID), [b"\x50\x03\x00\x32\x01\xf4"])
        frames = list(sender.begin(request))
        self.assertEqual(len(frames), 1)
        bus.publish(frames)
        control = stack.submit_frames(frames)
        self.assertEqual(len(control), 1)
        self.assertEqual(CLASSIC.unpack(control[0])[2][0], 0x30)
        tick = 0
        reply = []
        while not sender.finished():
            chunk = sender.continue_with(control[0], tick=tick)
            bus.publish(chunk)
            reply += stack.submit_frames(chunk, tick=tick)
            tick += 1
        bus.publish(reply)
        self.assertTrue(reply)
        self.assertEqual(stack.answer.kind, "positive")
        self.assertEqual(bus.messages(RESPONSE_ID)[-1], b"\x6e\xf1\x01")
        self.assertEqual(endpoint.store[0xF101].value, b"\x77" * 40)

    def test_suppressed_exchange_produces_no_frames_at_all(self):
        stack, bus = DiagnosticStack(make_endpoint(), request_id=REQUEST_ID,
                                     response_id=RESPONSE_ID), FakeBus()
        raw = build_request(0x3E, 0x00, suppress_positive=True)
        frames = stack.submit_frames([single_frame(raw)])
        self.assertEqual(list(frames), [])
        self.assertEqual(bus.publish([]), 0)
        bus.expect_silence(RESPONSE_ID)

    def test_read_round_trip_over_the_bus(self):
        stack, bus = DiagnosticStack(make_endpoint(), request_id=REQUEST_ID,
                                     response_id=RESPONSE_ID), FakeBus()
        frames = stack.submit_frames([single_frame(build_request(
            0x22, body=EDITION6_DID.to_bytes(2, "big")))])
        bus.publish(frames)
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].hex(), "0206000008000000056204d201020000")
        self.assertEqual(bus.messages(RESPONSE_ID),
                         [bytes((0x62,)) + EDITION6_DID.to_bytes(2, "big") + b"\x01\x02"])
        self.assertEqual(len(bus.for_identifier(RESPONSE_ID)), 1)

    def test_releaser_requires_an_open_transfer(self):
        stack = DiagnosticStack(make_endpoint())
        with self.assertRaises(UdsRefusal) as caught:
            stack.release(IsoTpReceiver(RESPONSE_ID).flow_frame())
        self.assertEqual(caught.exception.reason, "NO_TRANSFER")

    def test_stack_construction_checks_its_addresses(self):
        with self.assertRaises(UdsRefusal) as caught:
            DiagnosticStack(make_endpoint(), request_id=0x601, response_id=0x601)
        self.assertEqual(caught.exception.reason, "ADDRESS_COLLISION")
        with self.assertRaises(UdsRefusal):
            DiagnosticStack(object())
        with self.assertRaises(UdsRefusal):
            DiagnosticStack(make_endpoint(), addressing="broadcast")


class UdsEdition6RowTests(unittest.TestCase):
    """Keys the read leg to the pinned Edition 6 tuple, read at test time."""

    @classmethod
    def setUpClass(cls):
        from engineering.integration.oaif import edition6_interop_ledger
        from engineering.integration.oaif.edition6_interop_ledger import (
            InteropRefusal, catalogue_rows, conversion_factor, load_ledger)
        cls.ledger = edition6_interop_ledger
        cls.interop = InteropRefusal
        # Bound as a static method: a bare function on a class would gain ``cls``.
        cls.conversion_factor = staticmethod(conversion_factor)
        record = load_ledger()
        rows = [row for row in record["rows"]
                if row.get("target") == "UDS" and row.get("kind") == "catalogue"]
        if len(rows) != 1:
            raise AssertionError(f"expected one UDS catalogue row in the ledger, got {len(rows)}")
        cls.row = rows[0]
        cls.catalogue_row = catalogue_rows()[(cls.row["target"], cls.row["edition"],
                                              cls.row["selector"])]

    def binding(self):
        """The public Edition 6 entrypoint, driven by the tuple the register carries."""
        return edition6_did_binding(self.ledger, self.row["target"], self.row["edition"],
                                    self.row["selector"])

    def test_row_shape_is_what_the_binding_keys_on(self):
        self.assertEqual(self.row["target"], "UDS")
        self.assertEqual(self.row["datatype"], self.catalogue_row["datatype"])
        self.assertEqual(self.row["selector"], self.catalogue_row["selector"])
        self.assertEqual(self.row["binding_surface"], "FIXTURE_ONLY")
        self.assertEqual(self.row["unit"], "1")
        self.assertEqual(self.row["meaning"], "sample")

    def test_selector_is_read_as_decimal_text(self):
        binding = self.binding()
        self.assertEqual(binding["selector"], "1234")
        self.assertEqual(binding["did"], int(self.row["selector"]))
        self.assertEqual(binding["did"], 0x04D2)
        self.assertNotEqual(binding["did"], 0x1234)
        self.assertEqual(binding["datatype"], "uint16")
        self.assertEqual(binding["width_bytes"], 2)
        self.assertEqual(binding["byte_order"], "big")

    def test_datatype_unit_and_meaning_survive_a_read_round_trip(self):
        binding = self.binding()
        value = 4660
        record = edition6_read_projection(binding, value)
        endpoint = UdsEndpoint(records=(record,))
        stack, bus = DiagnosticStack(endpoint, request_id=REQUEST_ID,
                                     response_id=RESPONSE_ID), FakeBus()
        frames = stack.submit_frames([single_frame(build_request(
            0x22, body=binding["did"].to_bytes(2, "big")))])
        bus.publish(frames)
        observed = bus.messages(RESPONSE_ID)[0]
        self.assertEqual(observed[:1], bytes((0x62,)))
        self.assertEqual(observed[1:3], binding["did"].to_bytes(2, "big"))
        result = edition6_read_result(binding, observed[3:5])
        self.assertEqual(result["value"], value)
        self.assertEqual(result["raw_hex"], "1234")
        self.assertEqual(result["preservation"],
                         {"datatype": "uint16", "unit": "1", "meaning": "sample"})
        self.assertEqual(result["unit_conversion"], "NOT_ADMISSIBLE")
        self.assertEqual(binding["required_preservation"], ("meaning",))

    def test_placeholder_unit_is_named_rather_than_invented(self):
        binding = self.binding()
        self.assertTrue(binding["dimensionless_unit"])
        self.assertEqual(binding["unit"], self.row["unit"])
        result = edition6_read_result(binding, b"\x00\x01")
        self.assertEqual(result["unit_conversion"], "NOT_ADMISSIBLE")
        self.assertNotIn("km/h", result["preservation"]["unit"])
        # the ledger's own conversion helper refuses to derive anything from '1'
        with self.assertRaises(self.interop):
            self.conversion_factor(binding["unit"], "m/s")
        self.assertIn(self.row["unit_convention"], "Unit '1' placeholder; no conversion is"
                                                   " admissible from it.")

    def test_write_leg_for_the_row_is_refused(self):
        refused = edition6_write_leg(self.binding())
        self.assertTrue(refused["refused"])
        self.assertEqual(refused["reason"], "TARGET_READ_ONLY")
        self.assertIn("read-only", refused["detail"])

    def test_write_leg_refuses_the_keyed_identifier_in_the_model_too(self):
        binding = self.binding()
        endpoint = UdsEndpoint(records=(edition6_read_projection(binding, 1),))
        exchange_request(endpoint, b"\x10\x03")
        answer = exchange_request(endpoint, build_request(0x2E, body=bytes((0x04, 0xD2)) + b"\x01"))
        self.assertEqual(answer.payload.hex(), "7f2e31")

    def test_row_mutations_refuse(self):
        for field, value in (("selector", "0x1234"), ("selector", "999999"),
                             ("datatype", "uint32"), ("member", "command"),
                             ("datatype", None)):
            row = dict(self.row)
            row[field] = value
            with self.subTest(field=field, value=value), self.assertRaises(UdsRefusal):
                edition6_row_binding(row)
        bare = {"target": "UDS", "edition": self.row["edition"], "selector": "1234"}
        with self.assertRaises(UdsRefusal) as caught:
            edition6_row_binding(bare)
        self.assertEqual(caught.exception.reason, "EDITION6_ROW_INCOMPLETE")

    def test_a_hand_made_row_is_not_an_input_to_the_public_entrypoint(self):
        """The transcription route is gone: the register is the only source of a row.

        Before this seam the public entrypoint took a row dict, so a caller could project a
        tuple by writing the fields itself -- which is exactly what ``pin_row`` above still
        does, but only against the private keying half. The entrypoint now takes a tuple and
        refuses a tuple the pinned register does not carry, naming the absence.
        """
        with self.assertRaises(TypeError):
            edition6_did_binding(self.row)
        with self.assertRaises(UdsRefusal) as caught:
            edition6_did_binding(self.ledger, self.row["target"], self.row["edition"], "4321")
        self.assertEqual(caught.exception.reason, "MAPPING_ROW_ABSENT")
        self.assertEqual(self.binding()["did"], int(self.row["selector"]),
                         "the control: the register's own tuple still resolves through the same call")

    def test_read_only_record_refuses_a_write_through_the_store(self):
        binding = self.binding()
        endpoint = UdsEndpoint(records=(edition6_read_projection(binding, 2),))
        exchange_request(endpoint, b"\x10\x03")
        answer = exchange_request(endpoint, b"\x2e\x04\xd2\x03")
        self.assertEqual(answer.nrc, 0x31)


class UdsServiceTableTests(unittest.TestCase):
    def test_table_declares_the_subset(self):
        self.assertEqual(sorted(SERVICE_TABLE), [0x10, 0x11, 0x19, 0x22, 0x2E, 0x3E, 0x85])
        for sid, service in SERVICE_TABLE.items():
            self.assertTrue(service["sessions"], f"0x{sid:02X} admits no session")
            self.assertTrue(len(service["lengths"]), f"0x{sid:02X} admits no request length")
            self.assertLessEqual(min(service["lengths"]), max(service["lengths"]))
            self.assertIsInstance(service["hint"], str)
            self.assertIn(service["functional_ok"], (True, False))

    def test_answer_repr_is_informative(self):
        answer = exchange_request(make_endpoint(), b"\x10\x01")
        self.assertIn("positive", repr(answer))
        with self.assertRaises(UdsRefusal):
            exchange_request(make_endpoint(), b"")
        with self.assertRaises(UdsRefusal) as wrong:
            exchange_request(make_endpoint(), "\x10\x01")
        self.assertEqual(wrong.exception.reason, "REQUEST_TYPE")
        with self.assertRaises(UdsRefusal):
            exchange_request(make_endpoint(), b"\x10\x01", addressing="logical")
        with self.assertRaises(UdsRefusal):
            exchange_request(make_endpoint(), b"\x10\x01", tick=-1)

    def test_endpoint_input_type_refusals(self):
        endpoint = make_endpoint()
        with self.assertRaises(UdsRefusal) as caught:
            endpoint.handle(bytearray(b"\x10\x01"))
        self.assertEqual(caught.exception.reason, "REQUEST_TYPE")
        with self.assertRaises(UdsRefusal):
            UdsEndpoint(records=(b"\x10",))
        with self.assertRaises(UdsRefusal):
            UdsEndpoint(records=(Record(0x1, b""),))
        with self.assertRaises(UdsRefusal):
            UdsEndpoint(records=(Record(0x1, b"\x00"), Record(0x1, b"\x00")))
        with self.assertRaises(UdsRefusal):
            UdsEndpoint(records=(), dtc_records=((0x1FFFFFF, 0x00),))
        with self.assertRaises(UdsRefusal):
            endpoint.queue_pending(0x2F, 1)


class RefusalPinMixin:
    """Shared driver for the refusal-token pins.

    ``pin`` is the whole point of these classes: it drives one guard with the
    smallest input that reaches it, names the machine token on the refusal, and
    then names the operand the detail cites, so a guard that keeps firing with a
    swapped token or a blanked detail still fails here.
    """

    def pin(self, thunk, token, *needles, nrc="ANY"):
        with self.assertRaises(UdsRefusal) as caught:
            thunk()
        error = caught.exception
        self.assertEqual(error.reason, token)
        text = str(error)
        self.assertTrue(text.startswith(token + ":"), f"{token} detail lost its token prefix: {text}")
        for needle in needles:
            self.assertIn(needle, text, f"{token} detail must name {needle!r}: {text}")
        if nrc != "ANY":
            self.assertEqual(error.nrc, nrc)
        return error


class UdsConstructionRefusalPinTests(RefusalPinMixin, unittest.TestCase):
    def test_negative_response_refuses_an_sid_above_one_byte(self):
        self.pin(lambda: negative_response(0x100, 0x31), "SID_OUT_OF_DOMAIN", "256")

    def test_positive_response_refuses_an_sid_above_one_byte(self):
        self.pin(lambda: positive_response(0x1000), "SID_OUT_OF_DOMAIN", "4096")

    def test_positive_response_refuses_a_sid_with_no_offset_identity(self):
        # 0xC1 + 0x40 leaves the one-byte SID domain, so no positive identity exists.
        self.pin(lambda: positive_response(0xC1), "SID_OUT_OF_DOMAIN", "0xC1", "below 0x100")

    def test_build_request_refuses_an_sid_above_one_byte(self):
        self.pin(lambda: build_request(256), "SID_OUT_OF_DOMAIN", "256")

    def test_positive_response_refuses_a_non_bytes_body(self):
        self.pin(lambda: positive_response(0x22, "6204d2"), "BODY_TYPE", "str", "not bytes")

    def test_build_request_refuses_a_non_bytes_body(self):
        self.pin(lambda: build_request(0x2E, body=bytearray(b"\x04\xd2\x01")), "BODY_TYPE",
                 "bytearray", "not bytes")

    def test_positive_response_refuses_a_body_above_the_transport_bound(self):
        self.pin(lambda: positive_response(0x22, bytes(MAX_MESSAGE + 1)), "RESPONSE_TOO_LONG",
                 f"{MAX_MESSAGE + 1} bytes", f"above the {MAX_MESSAGE}-byte bound")

    def test_build_request_refuses_a_body_above_the_transport_bound(self):
        self.pin(lambda: build_request(0x2E, body=bytes(MAX_MESSAGE + 1)), "REQUEST_TOO_LONG",
                 f"{MAX_MESSAGE + 1} bytes", f"above the {MAX_MESSAGE}-byte bound")

    def test_build_request_refuses_a_subfunction_that_is_not_an_int(self):
        self.pin(lambda: build_request(0x10, "01"), "SUBFUNCTION_TYPE", "0x10", "'01'", nrc=0x12)

    def test_build_request_refuses_a_subfunction_on_a_service_that_takes_none(self):
        self.pin(lambda: build_request(0x22, 0x01), "SUBFUNCTION_TYPE",
                 "0x22", "carries no sub-function", nrc=0x13)


class UdsTimingLawRefusalPinTests(RefusalPinMixin, unittest.TestCase):
    def test_p2_pair_refuses_a_value_above_the_two_byte_domain(self):
        self.pin(lambda: P2Pair(70000, 80000), "TIMING_DOMAIN", "p2_max=70000", "1..65535")

    def test_p2_pair_refuses_a_non_int_timing_value(self):
        self.pin(lambda: P2Pair(50, "500"), "TIMING_DOMAIN", "p2_star_max='500'")

    def test_within_p2_star_refuses_a_negative_elapsed_reading(self):
        pair = P2Pair(50, 500)
        self.pin(lambda: pair.within_p2_star(-1), "TIMING_DOMAIN", "elapsed -1", "non-negative")

    def test_handle_refuses_a_negative_logical_tick(self):
        endpoint = make_endpoint()
        self.pin(lambda: endpoint.handle(b"\x10\x01", tick=-1), "TIMING_DOMAIN",
                 "logical tick -1")

    def test_queue_pending_refuses_a_negative_ready_at(self):
        endpoint = make_endpoint()
        self.pin(lambda: endpoint.queue_pending(0x11, -3), "TIMING_DOMAIN", "ready_at -3")

    def test_endpoint_refuses_timing_that_is_not_a_pair(self):
        self.pin(lambda: UdsEndpoint(timing=(50, 500)), "TIMING_TYPE", "tuple", "P2Pair")

    def test_parse_session_timing_refuses_a_short_quad(self):
        self.pin(lambda: parse_session_timing(b"\x50\x01\x00"), "TIMING_SHAPE",
                 "3 bytes", "two 16-bit timing values")

    def test_parse_session_timing_refuses_a_text_response(self):
        self.pin(lambda: parse_session_timing("5001003201f4"), "TIMING_SHAPE", "? bytes")

    def test_parse_session_timing_refuses_a_foreign_positive_sid(self):
        self.pin(lambda: parse_session_timing(b"\x62\x01\x00\x32\x01\xf4"), "PCI_MISMATCH",
                 "0x62", "session-control positive SID")

    def test_parse_session_timing_refuses_an_undefined_session_code(self):
        self.pin(lambda: parse_session_timing(b"\x50\x04\x00\x32\x01\xf4"), "SESSION_UNKNOWN",
                 "session 0x4", "does not define")

    def test_parse_session_timing_refuses_a_zero_p2_inside_the_quad(self):
        # The quad is decoded before it is validated, so a wire zero still lands on
        # the P2Pair domain guard rather than being read as a real budget.
        self.pin(lambda: parse_session_timing(b"\x50\x01\x00\x00\x01\xf4"), "TIMING_DOMAIN",
                 "p2_max=0")


class UdsStackOverflowTests(RefusalPinMixin, unittest.TestCase):
    def test_stack_refuses_an_answer_above_the_transport_bound(self):
        """Retargeted in wave C; the behaviour wave B pinned as a fact has changed.

        Wave B pinned the frame-level escape: queue_pending accepted a 65535-byte final,
        the release route built a 65536-byte answer, and DiagnosticStack._respond refused
        it with RESPONSE_TOO_LONG -- after the service layer had already decided the
        answer was legal. The repaired budget law refuses that configuration at queue
        time with P2_PAYLOAD_TOO_LONG, which is the stronger law: the caller is told
        before an unsendable answer exists. _respond's transport-bound guard is kept and
        is still dereferenced, by a caller that overwrites the queued final directly.
        """
        endpoint = make_endpoint()
        self.pin(lambda: endpoint.queue_pending(0x22, 1, final=bytes(MAX_MESSAGE)),
                 "P2_PAYLOAD_TOO_LONG", f"{MAX_MESSAGE + 1} bytes", nrc=0x14)
        endpoint.queue_pending(0x22, 1, final=b"\x01\x02")
        endpoint.pending["final"] = bytes(MAX_MESSAGE)      # past the queue-time law
        stack = DiagnosticStack(endpoint, request_id=REQUEST_ID, response_id=RESPONSE_ID)
        self.pin(lambda: stack.submit_frames([single_frame(b"\x22\x04\xd2")], tick=2),
                 "RESPONSE_TOO_LONG", f"{MAX_MESSAGE + 1} bytes", "above the transport bound")


class UdsStoreGuardRefusalPinTests(RefusalPinMixin, unittest.TestCase):
    def test_record_refuses_an_identifier_above_sixteen_bits(self):
        self.pin(lambda: Record(0x10000, b"\x00"), "DID_DOMAIN", "65536", "16-bit")

    def test_record_refuses_an_identifier_that_is_not_an_int(self):
        self.pin(lambda: Record("0x12", b"\x00"), "DID_DOMAIN", "'0x12'", "16-bit")

    def test_record_refuses_an_empty_value(self):
        self.pin(lambda: Record(0xF100, b""), "RECORD_BOUNDS", "0xf100", "0 bytes",
                 f"expected 1..{MAX_MESSAGE}")

    def test_record_refuses_a_value_that_is_not_bytes(self):
        self.pin(lambda: Record(0xF100, "\x01\x02"), "RECORD_BOUNDS", "0xf100", "? bytes")

    def test_record_refuses_a_minimum_security_above_the_domain(self):
        self.pin(lambda: Record(0xF100, b"\x00", min_security=4), "SECURITY_DOMAIN",
                 "minimum security level 4", "0..3")

    def test_granting_security_refuses_a_level_above_the_domain(self):
        endpoint = make_endpoint()
        self.pin(lambda: endpoint.grant_security(9), "SECURITY_DOMAIN",
                 "security level 9", "0..3")
        self.assertEqual(endpoint.security_level, 0)

    def test_the_store_refuses_a_duplicate_identifier(self):
        self.pin(lambda: UdsEndpoint(records=(Record(0xF100, b"\x01"), Record(0xF100, b"\x02"))),
                 "DID_DUPLICATE", "0xf100", "defined twice")

    def test_the_store_refuses_a_dtc_above_twenty_four_bits(self):
        self.pin(lambda: UdsEndpoint(dtc_records=((0x1000000, 0x00),)), "DTC_DOMAIN",
                 "16777216", "24-bit")

    def test_the_store_refuses_a_dtc_status_above_one_byte(self):
        self.pin(lambda: UdsEndpoint(dtc_records=((0x00B100, 0x100),)), "DTC_DOMAIN",
                 "status byte 256", "one byte")

    def test_queue_pending_refuses_a_final_that_is_not_bytes(self):
        endpoint = make_endpoint()
        self.pin(lambda: endpoint.queue_pending(0x11, 5, final="\x01\x02"), "PENDING_FINAL",
                 "str", "not bytes")

    def test_the_endpoint_refuses_a_zero_negotiated_budget(self):
        self.pin(lambda: UdsEndpoint(max_response_bytes=0), "P2_PAYLOAD_DOMAIN",
                 "budget 0", f"1..{MAX_MESSAGE}")

    def test_the_endpoint_refuses_a_budget_that_is_not_an_int(self):
        self.pin(lambda: UdsEndpoint(max_response_bytes="huge"), "P2_PAYLOAD_DOMAIN",
                 "budget 'huge'")

    def test_the_stack_refuses_an_endpoint_that_is_not_one(self):
        self.pin(lambda: DiagnosticStack(object()), "ENDPOINT_TYPE", "object", "expected UdsEndpoint")

    def test_the_stack_refuses_an_addressing_mode_it_does_not_know(self):
        self.pin(lambda: DiagnosticStack(make_endpoint(), addressing="broadcast"),
                 "ADDRESSING_MODE", "'broadcast'", "neither physical nor functional")

    def test_exchange_refuses_an_addressing_mode_it_does_not_know(self):
        self.pin(lambda: exchange_request(make_endpoint(), b"\x10\x01", addressing="logical"),
                 "ADDRESSING_MODE", "'logical'")


class UdsInterpretationRefusalPinTests(RefusalPinMixin, unittest.TestCase):
    def test_interpreting_something_that_is_not_an_answer_is_refused(self):
        self.pin(lambda: interpret_answer(None), "ANSWER_TYPE", "NoneType", "expected Answer")

    def test_interpreting_under_an_unknown_addressing_mode_is_refused(self):
        answer = exchange_request(make_endpoint(), b"\x10\x01")
        self.pin(lambda: interpret_answer(answer, addressing="logical"), "ADDRESSING_MODE",
                 "'logical'")

    def test_handling_under_an_unknown_addressing_mode_is_refused(self):
        self.pin(lambda: make_endpoint().handle(b"\x10\x01", addressing="multicast"),
                 "ADDRESSING_MODE", "'multicast'")

    def test_interpreting_an_answer_as_the_wrong_service_is_refused(self):
        answer = exchange_request(make_endpoint(), b"\x10\x01")
        self.pin(lambda: interpret_answer(answer, expected_sid=0x22), "SID_MISMATCH",
                 "0x10", "awaited 0x22")

    def test_interpreting_a_pending_answer_without_a_tick_is_refused(self):
        stranded = Answer("pending", negative_response(0x11, 0x78), nrc=0x78, sid=0x11,
                          session="default", addressing="physical", pending_ticks=None)
        self.pin(lambda: interpret_answer(stranded), "PENDING_TICKS",
                 "pending answer", "logical tick")

    def test_interpreting_a_pending_frame_with_the_wrong_nrc_is_refused(self):
        warped = Answer("pending", b"\x7f\x11\x77", nrc=0x78, sid=0x11, session="default",
                        addressing="physical", pending_ticks=3)
        self.pin(lambda: interpret_answer(warped), "RESPONSE_SHAPE",
                 "response-pending frame", "NRC 0x78")

    def test_interpreting_a_negative_frame_that_drops_the_nrc_is_refused(self):
        warped = Answer("negative", b"\x7f\x22\x31", nrc=0x33, sid=0x22, session="default",
                        addressing="physical")
        self.pin(lambda: interpret_answer(warped), "RESPONSE_SHAPE",
                 "negative response", "0x7f")

    def test_interpreting_a_positive_frame_with_a_foreign_identity_is_refused(self):
        warped = Answer("positive", b"\x63\x04\xd2\x01\x02", sid=0x22, session="default",
                        addressing="physical")
        self.pin(lambda: interpret_answer(warped), "RESPONSE_SHAPE",
                 "0x63", "0x22 + 0x40")

    def test_interpreting_with_a_non_int_budget_is_refused(self):
        answer = exchange_request(make_endpoint(), b"\x10\x01")
        self.pin(lambda: interpret_answer(answer, max_response_bytes=-2), "P2_PAYLOAD_DOMAIN",
                 "budget -2", "positive int")

    def test_interpreting_with_timing_that_is_not_a_pair_is_refused(self):
        answer = exchange_request(make_endpoint(), b"\x10\x01")
        self.pin(lambda: interpret_answer(answer, timing="fast"), "TIMING_TYPE", "timing is str")

    def test_interpreting_with_a_negative_elapsed_reading_is_refused(self):
        answer = exchange_request(make_endpoint(), b"\x10\x01")
        self.pin(lambda: interpret_answer(answer, timing=P2Pair(50, 500), elapsed=-1),
                 "TIMING_DOMAIN", "elapsed -1", "non-negative int")


def pin_row(**changes):
    """A minimal well-formed Edition 6 row, with the caller's mutations applied."""
    row = {"target": "UDS", "edition": 6, "selector": "1234", "datatype": "uint16",
           "member": "property", "unit": "1", "meaning": "sample",
           "required_preservation": ["meaning"]}
    row.update(changes)
    return row


class UdsEdition6RefusalPinTests(RefusalPinMixin, unittest.TestCase):
    def test_binding_refuses_a_row_that_is_not_a_dict(self):
        self.pin(lambda: edition6_row_binding(("UDS", 6, "1234")), "EDITION6_ROW_TYPE",
                 "tuple", "not a dict")

    def test_projection_refuses_a_binding_that_is_not_a_dict(self):
        # Retargeted in wave C: the detail used to name the producer only ("pass the dict
        # edition6_did_binding made"), which wave B recorded as the asymmetry finding. The
        # site now names its operand the way edition6_did_binding does.
        self.pin(lambda: edition6_read_projection([EDITION6_DID], 1), "EDITION6_ROW_TYPE",
                 "list", "not the dict edition6_did_binding made")

    def test_binding_refuses_a_selector_that_is_not_decimal_text(self):
        self.pin(lambda: edition6_row_binding(pin_row(selector="0x1234")),
                 "EDITION6_SELECTOR_MALFORMED", "'0x1234'", "decimal digit text")

    def test_binding_refuses_a_selector_that_is_not_text(self):
        self.pin(lambda: edition6_row_binding(pin_row(selector=1234)),
                 "EDITION6_SELECTOR_MALFORMED", "1234", "decimal digit text")

    def test_binding_refuses_a_selector_above_the_sixteen_bit_domain(self):
        # Five digits is inside the regex, so only the domain guard separates a
        # readable selector from one that cannot name an identifier.
        self.pin(lambda: edition6_row_binding(pin_row(selector="99999")),
                 "EDITION6_SELECTOR_OUT_OF_DOMAIN", "99999", "16-bit identifier domain")

    def test_binding_refuses_a_datatype_the_layout_does_not_describe(self):
        self.pin(lambda: edition6_row_binding(pin_row(datatype="uint32")),
                 "EDITION6_DATATYPE_UNSUPPORTED", "'uint32'", "uint16")

    def test_binding_refuses_a_member_kind_a_read_cannot_carry(self):
        self.pin(lambda: edition6_row_binding(pin_row(member="command")),
                 "EDITION6_MEMBER_UNSUPPORTED", "'command'", "property kind")

    def test_projection_refuses_a_value_that_is_not_an_int(self):
        binding = edition6_row_binding(pin_row())
        self.pin(lambda: edition6_read_projection(binding, "4660"), "EDITION6_VALUE_TYPE",
                 "'4660'", "str")

    def test_projection_refuses_a_bool_value(self):
        # ``True`` satisfies ``type(...) is int`` in the loose reading; the guard
        # excludes bools explicitly, and this pins that it does.
        binding = edition6_row_binding(pin_row())
        self.pin(lambda: edition6_read_projection(binding, True), "EDITION6_VALUE_TYPE",
                 "True", "bool")

    def test_projection_refuses_a_value_above_the_uint16_domain(self):
        binding = edition6_row_binding(pin_row())
        self.pin(lambda: edition6_read_projection(binding, 0x10000),
                 "EDITION6_VALUE_OUT_OF_DOMAIN", "65536", "unsigned 16-bit domain")

    def test_projection_refuses_a_negative_value(self):
        binding = edition6_row_binding(pin_row())
        self.pin(lambda: edition6_read_projection(binding, -1), "EDITION6_VALUE_OUT_OF_DOMAIN",
                 "-1", "unsigned 16-bit domain")

    def test_result_refuses_a_record_of_the_wrong_width(self):
        binding = edition6_row_binding(pin_row())
        self.pin(lambda: edition6_read_result(binding, b"\x01"), "EDITION6_RECORD_LENGTH",
                 "1 bytes", "2-byte uint16")

    def test_result_refuses_a_record_that_is_not_bytes(self):
        binding = edition6_row_binding(pin_row())
        self.pin(lambda: edition6_read_result(binding, "\x01\x02"), "EDITION6_RECORD_LENGTH",
                 "? bytes", "2-byte uint16")

    def test_result_refuses_a_mandatory_field_the_tuple_lost(self):
        row = pin_row(unit=None, required_preservation=["unit"])
        del row["unit"]
        binding = edition6_row_binding(row)
        self.assertIsNone(binding["unit"])
        self.assertEqual(binding["required_preservation"], ("unit",))
        self.pin(lambda: edition6_read_result(binding, b"\x01\x02"), "EDITION6_MANDATORY_LOSS",
                 "makes 'unit' mandatory", "carries no value")


class UdsWaveCClosureTests(RefusalPinMixin, unittest.TestCase):
    """Wave C: the guards wave B reported as escaping, dead or asymmetric are made real.

    Each method quotes the escape measured at the unfixed wave-B tip `148d06254` in its
    docstring, so the repair is a recorded change of fact rather than a silent edit. No
    bound is widened and no wave-B check is relaxed here; the two wave-B methods that
    pinned the old budget law and the old asymmetric detail are retargeted in place.
    """

    # -- defect 1: oaif6_uds_service.py:666-669, the positive-branch shape guard -------
    def test_interpreting_an_empty_positive_frame_refuses_with_its_operand(self):
        # Before: the detail interpolated answer.payload[0] eagerly, so this input -- the
        # exact case the guard was written to report -- escaped as
        # "IndexError: index out of range" instead of a typed RESPONSE_SHAPE.
        empty = Answer("positive", b"", sid=0x22, session="extended", addressing="physical")
        self.pin(lambda: interpret_answer(empty), "RESPONSE_SHAPE",
                 "0 bytes", "no response identifier")

    def test_interpreting_a_mismatched_positive_identity_still_names_both_operands(self):
        # Splitting the guard above must not cost the identity law anything: both the
        # observed identifier and the expected one stay in the message.
        warped = Answer("positive", b"\x63\x04\xd2", sid=0x22, session="extended",
                        addressing="physical")
        self.pin(lambda: interpret_answer(warped), "RESPONSE_SHAPE", "0x63", "0x22 + 0x40")

    # -- defect 2: :350-352 against :820, the negotiated response budget ---------------
    def test_the_negotiated_budget_bounds_the_frame_not_only_the_body(self):
        # Before: a body of exactly max_response_bytes was legal, so the frame that left
        # the endpoint was one byte larger than the budget the caller negotiated.
        endpoint = UdsEndpoint(records=(Record(0xF107, b"\xaa\xbb"),), max_response_bytes=4)
        answer = exchange_request(endpoint, b"\x22\xf1\x07")     # body = DID + value = 4
        self.assertEqual((answer.kind, answer.nrc), ("negative", 0x14))
        self.assertIn("5 bytes", endpoint.log[-1]["detail"])

    def test_an_endpoint_at_the_transport_ceiling_never_emits_an_over_bound_frame(self):
        # Before: the read body came back 65535 bytes long, the answer 65536, and the
        # stack refused with "RESPONSE_TOO_LONG: the answer is 65536 bytes, above the
        # transport bound" -- an answer the service layer had already called legal.
        endpoint = UdsEndpoint(records=(Record(0xF106, bytes(MAX_MESSAGE - 2)),),
                               max_response_bytes=MAX_MESSAGE)
        answer = exchange_request(endpoint, b"\x22\xf1\x06")
        self.assertEqual((answer.kind, answer.nrc), ("negative", 0x14))
        self.assertLessEqual(len(answer.payload), MAX_MESSAGE)
        self.assertIn(f"{MAX_MESSAGE + 1} bytes", endpoint.log[-1]["detail"])

    def test_the_largest_admissible_frame_still_leaves_the_transport_bound(self):
        # The repair keeps the ceiling usable: one byte less body is legal and the frame
        # is exactly the transport bound, so the stack segments it without refusing.
        endpoint = UdsEndpoint(records=(Record(0xF106, bytes(MAX_MESSAGE - 3)),),
                               max_response_bytes=MAX_MESSAGE)
        stack = DiagnosticStack(endpoint, request_id=REQUEST_ID, response_id=RESPONSE_ID)
        frames = stack.submit_frames([single_frame(b"\x22\xf1\x06")], tick=1)
        self.assertEqual(len(stack.answer.payload), MAX_MESSAGE)
        self.assertTrue(frames)

    def test_queue_pending_refuses_a_final_the_transport_could_not_carry(self):
        # Before: queue_pending type-checked the final body and nothing more, so the
        # release route handed DiagnosticStack a frame above MAX_MESSAGE and the refusal
        # surfaced as RESPONSE_TOO_LONG deep inside _respond, after the answer existed.
        endpoint = make_endpoint()
        self.pin(lambda: endpoint.queue_pending(0x22, 1, final=bytes(MAX_MESSAGE)),
                 "P2_PAYLOAD_TOO_LONG", f"{MAX_MESSAGE + 1} bytes", "budget of 4095 bytes",
                 f"{MAX_MESSAGE}-byte transport bound", nrc=0x14)
        self.assertIsNone(endpoint.pending)

    # -- defect 3: :607-608, the never-false DTC guard on the wire ---------------------
    def test_snapshot_request_with_a_truncated_dtc_field_is_refused_not_crashed(self):
        # Before: three bytes are always <= 0xFFFFFF so _validate_dtc could not fire, and
        # the request walked on to raw[5] and raised "IndexError: index out of range".
        endpoint = make_endpoint()
        exchange_request(endpoint, b"\x10\x03")             # extended knows 0x19 0x04
        self.pin(lambda: exchange_request(endpoint, b"\x19\x04\x00"), "DTC_DOMAIN",
                 "1 of the 3 bytes", "diagnostic trouble code")

    def test_a_full_snapshot_field_still_answers_from_the_recorded_code(self):
        # The width guard must not eat the legal wire request: same sub-function, same
        # session, six bytes, and the golden frame wave B already pinned.
        endpoint = make_endpoint()
        exchange_request(endpoint, b"\x10\x03")
        answer = exchange_request(endpoint, b"\x19\x04\x00\xb1\x00\x01")
        self.assertEqual(answer.kind, "positive")
        self.assertEqual(answer.payload.hex(), "5904" + "09" + "00b10001" + "0101")

    # -- defect 4: :733, the projection-side EDITION6_ROW_TYPE detail ------------------
    def test_both_edition6_row_type_sites_name_their_operand(self):
        # Before: the projection site said only "pass the dict edition6_did_binding made",
        # so a wrong-typed binding was indistinguishable from the shape complaint at :706.
        binding_error = self.pin(lambda: edition6_row_binding(("UDS", 6, "1234")),
                                 "EDITION6_ROW_TYPE", "tuple", "not a dict")
        projection_error = self.pin(lambda: edition6_read_projection([EDITION6_DID], 1),
                                    "EDITION6_ROW_TYPE", "list", "not the dict")
        self.assertNotEqual(str(binding_error), str(projection_error))

    # -- defect 5: :585, the write path re-assigning a stored value --------------------
    def test_the_write_path_reapplies_the_record_bounds_law(self):
        # Before: record.value was assigned without the law Record.__init__ enforces, so
        # the store could hold a 0-byte record. handle's 0x2E length law (4..65535) keeps
        # that unreachable from the wire, so this pin drives the store method itself.
        record = Record(0xF101, b"\x11", writable=True)
        endpoint = UdsEndpoint(records=(record,))
        self.pin(lambda: endpoint._write(b"\x2e\xf1\x01", "physical"), "RECORD_BOUNDS",
                 "0xf101", "0 bytes", f"expected 1..{MAX_MESSAGE}")
        self.assertEqual(record.value, b"\x11")

    def test_a_wire_write_still_leaves_the_record_inside_its_own_bounds(self):
        endpoint = make_endpoint()
        exchange_request(endpoint, b"\x10\x03")
        answer = exchange_request(endpoint, b"\x2e\xf1\x01" + b"\xaa" * 4)
        self.assertEqual(answer.payload.hex(), "6ef101")
        self.assertEqual(endpoint.store[0xF101].value, b"\xaa" * 4)


if __name__ == "__main__":
    unittest.main()
