"""Scoped state and real local stream regression."""
# SPDX-License-Identifier: Apache-2.0
import socket
import hashlib
import json
import unittest
from engineering.simulation import typed_observation as wire
from engineering.simulation.observation_receiver import (Clock, ConsumerPolicy, Receiver,
                                                         ReceiverError, Route, frame, receive_frame)


def record(producer="A", epoch=1, generation=0, tick=10, quality=1, value=42, origin="fixture"):
    return dict(version=1, producer=producer, epoch=epoch, generation=generation, tick=tick,
                quality=quality, value=value, origin=origin)


def clock(producer="A", sync=1, offset=0, uncertainty=0):
    return Clock(producer, "host", sync, offset, uncertainty)


class ObservationReceiverTests(unittest.TestCase):
    def setUp(self):
        self.r = Receiver([Route("a", "A", "A", "json", 10), Route("b", "B", "B", "cbor", 10)])
        self.r.advance(10)
        self.r.open("a", 1, 1, clock())
        self.r.open("b", 1, 1, clock("B"))

    def send(self, kind="snapshot", link="a", session=1, **fields):
        producer, binding = ("A", "json") if link == "a" else ("B", "cbor")
        return self.r.receive(link, session, kind, wire.encode(record(producer=producer, **fields), binding))

    def test_epoch_session_and_link_isolation(self):
        self.send(); self.send(link="b")
        self.r.close("a", 1)
        self.assertEqual(self.r.view("a")["status"], "LINK_DOWN")
        self.assertIsNone(self.r.view("a")["value"])
        self.assertEqual(self.r.view("b")["value"], 42)
        self.r.open("a", 2, 1, clock(sync=2))
        with self.assertRaises(ReceiverError):
            self.send(session=1)
        self.assertEqual(self.r.view("a")["status"], "SNAPSHOT_REQUIRED")
        self.send(session=2)
        self.assertEqual(self.r.view("a")["value"], 42)
        self.r.close("a", 2)
        self.r.open("a", 3, 2, clock(sync=3))
        with self.assertRaises(ReceiverError):
            self.send(session=3, epoch=1)
        self.send(session=3, epoch=2, generation=0, value=5)
        self.assertEqual(self.r.view("a")["value"], 5)
        self.r.close("a", 3)
        with self.assertRaises(ReceiverError):
            self.r.open("a", 4, 1, clock(sync=4))

    def test_reset_invalidates_actual_session_and_requires_fresh_snapshot(self):
        self.send(); self.send(link="b")
        retained = dict(epoch=1, schema=1, payload=b"retained",
                        sha256=hashlib.sha256(b"retained").hexdigest())
        report = self.r.begin_reset("a",1,new_epoch=2,cause="software",
                      allowed_retention_causes=["software"],expected_schema=1,retained=retained)
        self.assertEqual(report["prior_sessions"],"INVALIDATED_RECEIVER_LINK")
        self.assertEqual(report["candidate_recovery"],"HOLD")
        self.assertIsNone(report["reuse_payload"])
        self.assertEqual(self.r.view("a")["status"],"LINK_DOWN")
        self.assertEqual(self.r.view("b")["value"],42)
        with self.assertRaises(ReceiverError):
            self.send(session=1)
        with self.assertRaises(ReceiverError):
            self.r.open("a",2,1,clock(sync=2))
        with self.assertRaises(ReceiverError):
            self.r.open("a",2,3,clock(sync=2))
        self.r.open("a",2,2,clock(sync=2))
        with self.assertRaises(ReceiverError):
            self.send(session=2,epoch=1)
        self.send("event",session=2,epoch=2)
        self.assertEqual(self.r.complete_reset("a",2)["candidate_recovery"],"HOLD")
        self.send(session=2,epoch=2,quality=2,generation=1)
        self.assertEqual(self.r.complete_reset("a",2)["candidate_recovery"],"HOLD")
        self.send("event",session=2,epoch=2,generation=2)
        self.assertEqual(self.r.complete_reset("a",2)["candidate_recovery"],"HOLD")
        self.send(session=2,epoch=2,generation=2)
        result=self.r.complete_reset("a",2)
        self.assertEqual(result["reuse_payload"],b"retained")
        with self.assertRaises(ReceiverError):
            self.r.complete_reset("a",2)

    def test_reset_invalid_policy_is_atomic_and_unsafe_cause_refused(self):
        self.send()
        before=self.r.view("a")
        with self.assertRaises(ValueError):
            self.r.begin_reset("a",1,new_epoch=1,cause="software",
                 allowed_retention_causes=["software"],expected_schema=1,retained=None)
        self.assertEqual(self.r.view("a"),before)
        retained=dict(epoch=1,schema=1,payload=b"x",sha256=hashlib.sha256(b"x").hexdigest())
        self.r.begin_reset("a",1,new_epoch=2,cause="brownout",
                 allowed_retention_causes=["software"],expected_schema=1,retained=retained)
        self.r.open("a",2,2,clock(sync=2))
        self.send(session=2,epoch=2)
        result=self.r.complete_reset("a",2)
        self.assertEqual(result["retention"],"CAUSE_REFUSED")
        self.assertIsNone(result["reuse_payload"])
        self.assertEqual(result["candidate_recovery"],"REVIEW_READY")

    def test_gap_and_snapshot_handover(self):
        self.assertEqual(self.send("event", generation=2), "SNAPSHOT_REQUIRED")
        self.assertIsNone(self.r.view("a")["value"])
        with self.assertRaises(ReceiverError):
            self.send(generation=1)
        self.send(generation=2)
        self.assertEqual(self.send("event", generation=3), "ACCEPTED")
        self.assertEqual(self.send("event", generation=3), "DUPLICATE")
        self.assertEqual(self.send("event", generation=5), "SNAPSHOT_REQUIRED")
        with self.assertRaises(ReceiverError):
            self.send(generation=4)
        self.send(generation=5)
        self.assertEqual(self.r.view("a")["value"], 42)
        with self.assertRaises(ReceiverError):
            self.send("event", generation=5, value=999, tick=9)
        self.assertEqual(self.r.view("a")["status"], "SNAPSHOT_REQUIRED")
        with self.assertRaises(ReceiverError):
            self.send(generation=5)
        self.send(generation=6)
        self.assertEqual(self.r.view("a")["value"], 42)

    def test_age_uncertainty_quality_and_no_duplicate_refresh(self):
        self.send()
        self.r.advance(20)
        self.assertEqual(self.r.view("a")["status"], "AVAILABLE")
        self.r.advance(21)
        self.send("event")
        self.assertEqual(self.r.view("a")["status"], "STALE")
        self.r.set_clock("a", 1, clock(sync=2, offset=10, uncertainty=2))
        self.send()
        self.assertEqual(self.r.view("a")["status"], "TIME_UNCERTAIN")
        self.r.advance(22)
        self.assertEqual(self.r.view("a")["age_interval"], (0, 4))
        self.assertEqual(self.r.view("a")["status"], "TIME_UNCERTAIN")
        self.send()
        self.assertEqual(self.r.view("a")["arrival_age_interval"], (0, 4))
        self.assertEqual(self.r.view("a")["status"], "AVAILABLE")
        self.send("event", generation=1, quality=0)
        self.assertEqual(self.r.view("a")["status"], "UNKNOWN_QUALITY")
        self.send("event", generation=2, quality=2)
        self.assertEqual(self.r.view("a")["status"], "INVALID_QUALITY")
        self.assertIsNone(self.r.view("a")["value"])
        self.r.lose_clock("a", 1)
        self.assertEqual(self.r.view("a")["status"], "UNSYNCHRONIZED")
        with self.assertRaises(ReceiverError):
            self.r.set_clock("a", 1, clock(sync=2))
        self.r.set_clock("a", 1, clock(sync=3))
        self.assertEqual(self.r.view("a")["status"], "SNAPSHOT_REQUIRED")

    def test_drift_bound_expiry_and_resynchronization(self):
        self.r.set_clock("a", 1, Clock("A", "host", 2, 0, 0, 0, 25, 100000))
        self.r.advance(12)
        self.send(tick=10)
        self.assertEqual(self.r.view("a")["arrival_age_interval"], (1, 3))
        self.assertEqual(self.r.view("a")["status"], "AVAILABLE")
        self.r.advance(20)
        self.assertEqual(self.r.view("a")["age_interval"], (9, 11))
        self.assertEqual(self.r.view("a")["status"], "STALE")
        self.r.advance(26)
        self.assertEqual(self.r.view("a")["status"], "UNSYNCHRONIZED")
        self.assertIsNone(self.r.view("a")["value"])
        with self.assertRaises(ReceiverError):
            self.r.set_clock("a", 1, Clock("A", "host", 3, 0, 0, 0, 25, 0))
        self.r.set_clock("a", 1, Clock("A", "host", 3, 0, 0, 25, 40, 100))
        self.assertEqual(self.r.view("a")["status"], "SNAPSHOT_REQUIRED")
        self.send(generation=1, tick=25)
        self.assertEqual(self.r.view("a")["status"], "AVAILABLE")

    def test_pre_anchor_observation_and_invalid_drift_policy(self):
        self.r.set_clock("a", 1, Clock("A", "host", 2, 0, 0, 10, 30, 100))
        self.send(tick=9)
        self.assertEqual(self.r.view("a")["status"], "TIME_UNCERTAIN")
        self.assertIsNone(self.r.view("a")["value"])
        self.r.advance(12)
        self.send(generation=1, tick=11)
        self.assertEqual(self.r.view("a")["age_interval"], (0, 2))
        for args in ((None,None,1), (10,None,0), (10,9,0), (0,20,1000001)):
            with self.assertRaises(ReceiverError):
                Clock("A", "host", 3, 0, 0, *args)

    def test_invalid_input_does_not_mutate_observation(self):
        self.send()
        old = self.r.view("a")
        for bad in (b"{}", b"x" * 513, wire.encode(record(producer="B"), "json")):
            with self.assertRaises(ValueError):
                self.r.receive("a", 1, "event", bad)
            self.assertEqual(self.r.view("a"), old)
        with self.assertRaises(ReceiverError):
            self.r.advance(9)
        with self.assertRaises(ReceiverError):
            self.r.set_clock("a", 1, clock("B", 2))
        self.assertEqual(self.r.view("a"), old)
        with self.assertRaises(ReceiverError):
            self.send("event", generation=1, tick=9)
        self.assertEqual(self.r.view("a"), old)

    def test_capacity_and_configuration(self):
        with self.assertRaises(ReceiverError):
            Receiver([])
        routes = [Route(str(i), str(i), str(i), "json", 1) for i in range(17)]
        Receiver(routes[:16])
        for bad in (routes, [routes[0], routes[0]], ["route"]):
            with self.assertRaises(ReceiverError):
                Receiver(bad)
        for bad in (0, True, 2**32):
            with self.assertRaises(ReceiverError):
                Route("a", "A", "A", "json", bad)
        with self.assertRaises(ReceiverError):
            Clock("A", "host", 1, 2**32, 0)
        with self.assertRaises(ReceiverError):
            self.r.view("no-link")

    def test_real_stream_frames_all_bindings(self):
        bindings = ["json", "cbor"]
        try:
            wire.protobuf_class()
        except ImportError:
            pass
        else:
            bindings.append("protobuf")
        for binding in bindings:
            with self.subTest(binding=binding):
                receiver = Receiver([Route("a", "A", "A", binding, 10)])
                receiver.advance(10)
                receiver.open("a", 1, 1, clock())
                tx, rx = socket.socketpair()
                with tx, rx:
                    raw = frame("snapshot", wire.encode(record(), binding))
                    raw += frame("event", wire.encode(record(generation=1, value=43), binding))
                    tx.sendall(raw)
                    self.assertEqual(receive_frame(rx, receiver, "a", 1), "ACCEPTED")
                    self.assertEqual(receiver.view("a")["value"], 42)
                    self.assertEqual(receive_frame(rx, receiver, "a", 1), "ACCEPTED")
                    self.assertEqual(receiver.view("a")["value"], 43)
                    self.assertIsNone(rx.gettimeout())

    def test_stream_failure_and_recovery(self):
        self.send()
        for index, bad in enumerate((b"\x01\x02\x01", b"\x01\x00\x04x", b"\x03\x00\x01x", b""), 1):
            if index > 1:
                self.r.open("a", index, 1, clock(sync=index))
                self.send(session=index)
            tx, rx = socket.socketpair()
            with tx, rx:
                tx.sendall(bad)
                tx.shutdown(socket.SHUT_WR)
                with self.assertRaisesRegex(ReceiverError, "STREAM_FAILURE"):
                    receive_frame(rx, self.r, "a", index)
            self.assertEqual(self.r.view("a")["status"], "LINK_DOWN")
        self.r.open("a", 5, 1, clock(sync=5))
        tx, rx = socket.socketpair()
        with tx, rx:
            with self.assertRaisesRegex(ReceiverError, "STREAM_FAILURE"):
                receive_frame(rx, self.r, "a", 5, timeout=0.01)
        self.assertIsNone(self.r.view("a")["value"])
        self.r.open("a", 6, 1, clock(sync=6))
        self.send(session=6)
        self.assertEqual(self.r.view("a")["value"], 42)

    def test_application_refusal_does_not_break_framing(self):
        tx, rx = socket.socketpair()
        with tx, rx:
            tx.sendall(frame("snapshot", b"{}") + frame("snapshot", wire.encode(record(), "json")))
            with self.assertRaises(wire.ObservationError):
                receive_frame(rx, self.r, "a", 1)
            self.assertEqual(receive_frame(rx, self.r, "a", 1), "ACCEPTED")
        self.assertEqual(self.r.view("a")["value"], 42)

    def test_fragmented_stream_and_closed_socket(self):
        tx, rx = socket.socketpair()
        raw = frame("snapshot", wire.encode(record(), "json"))
        with tx, rx:
            # A scripted read transport hands the frame to receive_frame across the
            # same 1/2/6/rest chunk boundaries the previous sleep-paced sender only
            # made probable, so the fragmented path is guaranteed, not raced.
            class ChunkedStream:
                def __init__(self, sock, chunks):
                    self.sock, self.chunks = sock, list(chunks)
                def recv(self, count):
                    return self.chunks.pop(0)[:count] if self.chunks else b""
                def settimeout(self, timeout):
                    self.sock.settimeout(timeout)
                def gettimeout(self):
                    return self.sock.gettimeout()
            chunks = [raw[:1], raw[1:3], raw[3:9], raw[9:]]
            self.assertEqual(receive_frame(ChunkedStream(rx, chunks), self.r, "a", 1), "ACCEPTED")
            self.assertEqual(self.r.view("a")["value"], 42)
        with self.assertRaisesRegex(ReceiverError, "STREAM_FAILURE"):
            receive_frame(rx, self.r, "a", 1)
        self.assertEqual(self.r.view("a")["status"], "LINK_DOWN")

    def test_origin_is_surfaced_and_pre_origin_payloads_refused(self):
        self.assertEqual(self.r.view("a")["origin"], None)
        self.send()
        self.assertEqual(self.r.view("a")["origin"], "fixture")
        before = self.r.view("a")
        # Serialized before origin existed, then invented labels the schema
        # does not declare. None of them may mutate retained observation state.
        legacy = b'{"epoch":1,"generation":0,"producer":"A","quality":1,"tick":10,"value":42,"version":1}'
        for bad in (legacy,
                    json.dumps({**record(), "origin": "live"}, sort_keys=True).encode("ascii"),
                    json.dumps({**record(), "origin": "RUNTIME"}, sort_keys=True).encode("ascii"),
                    json.dumps({**record(), "origin": "runtime "}, sort_keys=True).encode("ascii"),
                    json.dumps({**record(), "origin": None}, sort_keys=True).encode("ascii")):
            with self.subTest(bad=bad):
                with self.assertRaises(wire.ObservationError):
                    self.r.receive("a", 1, "event", bad)
                self.assertEqual(self.r.view("a"), before)

    def test_labelled_fixture_never_projects_as_live(self):
        """A fixture-labelled record reports its origin even while AVAILABLE."""
        self.send()
        view = self.r.view("a")
        self.assertEqual(view["status"], "AVAILABLE")
        self.assertEqual(view["origin"], "fixture")
        self.assertNotIn(view["origin"], ("runtime", "simulated", "demo"))


class DeliveryProfileTests(unittest.TestCase):
    """ZARC-TEC-013: sequence reuse, wrap boundary and unordered delivery."""

    def setUp(self):
        self.r = Receiver([Route("u", "U", "U", "json", 10, "unordered"),
                           Route("o", "O", "O", "cbor", 10)])
        self.r.advance(10)
        self.r.open("u", 1, 1, clock("U"))
        self.r.open("o", 1, 1, clock("O"))

    def send(self, kind="snapshot", link="u", session=1, **fields):
        producer, binding = ("U", "json") if link == "u" else ("O", "cbor")
        return self.r.receive(link, session, kind, wire.encode(record(producer=producer, **fields), binding))

    def test_unordered_profile_admits_reordered_identities(self):
        self.assertEqual(self.send(), "ACCEPTED")
        self.assertEqual(self.r.view("u")["delivery"], "unordered")
        self.assertEqual(self.r.view("u")["sequence_claim"], "NOT CLAIMED")
        # Out-of-order and reordered identities are admissible: the profile
        # inherits no increasing-sequence claim and no timestamp ordering.
        self.assertEqual(self.send("event", generation=5, tick=9), "ACCEPTED")
        self.assertEqual(self.send("event", generation=2, tick=4), "ACCEPTED")
        self.assertEqual(self.r.view("u")["generation"], 2)
        # A benign re-send of an admitted identity is not a fresh sample.
        self.assertEqual(self.send("event", generation=2, tick=4), "DUPLICATE")
        with self.assertRaisesRegex(ReceiverError, "GENERATION_CONFLICT"):
            self.send("event", generation=2, tick=4, value=999)
        self.assertEqual(self.r.view("u")["status"], "SNAPSHOT_REQUIRED")
        # Only the approved new epoch/session semantics retire the identity.
        self.r.close("u", 1)
        self.r.open("u", 2, 2, clock("U", sync=2))
        self.assertEqual(self.send(session=2, epoch=2, generation=2, tick=4), "ACCEPTED")
        self.assertEqual(self.r.view("u")["value"], 42)

    def test_ordered_profile_keeps_sequence_claim_and_refuses_wrap(self):
        self.assertEqual(self.r.view("o")["delivery"], "ordered")
        self.assertEqual(self.r.view("o")["sequence_claim"], "INCREASING_GENERATION")
        self.assertEqual(self.send(link="o", generation=wire.U32), "ACCEPTED")
        # uint32 generation counter wrap: the lower identity is reused, never
        # fresh, until approved epoch or session semantics were re-opened.
        with self.assertRaisesRegex(ReceiverError, "GENERATION_WRAP"):
            self.send("event", link="o", generation=0)
        # The refusal never mutates retained state.
        self.assertEqual(self.r.view("o")["generation"], wire.U32)
        self.assertEqual(self.r.view("o")["status"], "AVAILABLE")
        self.r.close("o", 1)
        self.r.open("o", 2, 2, clock("O", sync=2))
        self.assertEqual(self.send(link="o", session=2, epoch=2, generation=0), "ACCEPTED")
        self.assertEqual(self.r.view("o")["generation"], 0)

    def test_identity_window_protects_the_retained_sample(self):
        self.assertEqual(self.send(), "ACCEPTED")
        for generation in range(1, 70):
            self.assertEqual(self.send("event", generation=generation, tick=10 + generation), "ACCEPTED")
        # The bounded window evicted older identities but never the retained one.
        self.assertEqual(self.r.view("u")["generation"], 69)
        self.assertEqual(self.send("event", generation=69, tick=79), "DUPLICATE")
        with self.assertRaisesRegex(ReceiverError, "GENERATION_CONFLICT"):
            self.send("event", generation=69, tick=79, value=7)

    def test_undeclared_delivery_profile_is_refused(self):
        for bad in ("sorted", "", None, 3, "ORDERED"):
            with self.subTest(bad=bad), self.assertRaises(ReceiverError):
                Route("z", "Z", "Z", "json", 10, bad)

class ConsumerPolicyTests(unittest.TestCase):
    """ZARC-TEC-012: allocated per-consumer response table and exact boundaries."""

    def setUp(self):
        self.r = Receiver([Route("a", "A", "A", "json", 10)])
        self.r.advance(10)
        self.r.open("a", 1, 1, clock())

    def send(self, kind="snapshot", link="a", session=1, **fields):
        return self.r.receive(link, session, kind, wire.encode(record(producer="A", **fields), "json"))

    def test_declared_table_responses(self):
        self.send()
        policy = ConsumerPolicy("hmi", {"AVAILABLE": "ACCEPT_VALUE", "STALE": "UNAVAILABLE",
                                        "TIME_UNCERTAIN": "DEGRADED_USE"})
        result = self.r.consumer_response("a", policy)
        self.assertEqual((result["status"], result["response"], result["value"]),
                         ("AVAILABLE", "ACCEPT_VALUE", 42))
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.r.advance(21)
        result = self.r.consumer_response("a", policy)
        self.assertEqual((result["status"], result["response"], result["value"]),
                         ("STALE", "UNAVAILABLE", None))

    def test_undeclared_status_never_projects_a_value(self):
        self.send()
        self.r.advance(21)
        policy = ConsumerPolicy("hmi", {"AVAILABLE": "ACCEPT_VALUE"})
        result = self.r.consumer_response("a", policy)
        self.assertEqual(result["status"], "STALE")
        self.assertEqual(result["response"], "UNDECLARED_POLICY")
        self.assertIsNone(result["value"])

    def test_exact_age_and_value_boundaries(self):
        self.send(tick=10)
        self.r.advance(20)
        # The exact allocated age bound is still valid; one tick over is stale.
        self.assertEqual(self.r.view("a")["age_interval"], (10, 10))
        self.assertEqual(self.r.view("a")["status"], "AVAILABLE")
        self.r.advance(21)
        self.assertEqual(self.r.view("a")["status"], "STALE")
        # Exact declared value-domain boundaries admit, beyond them refuses.
        self.r.close("a", 1)
        self.r.open("a", 2, 2, clock(sync=2))
        self.send(session=2, epoch=2, tick=21, value=-2**31)
        self.assertEqual(self.r.view("a")["status"], "AVAILABLE")
        self.assertEqual(self.r.view("a")["value"], -2**31)
        self.send(session=2, epoch=2, generation=1, tick=21, value=2**31 - 1)
        self.assertEqual(self.r.view("a")["value"], 2**31 - 1)
        with self.assertRaises(wire.ObservationError):
            self.send(session=2, epoch=2, generation=2, tick=21, value=2**31)

    def test_future_timestamp_degrades_never_valid(self):
        # Same-clock reference input with a future timestamp: the age interval
        # touches the future, so the consumer is degraded or unavailable and
        # never receives a valid result. (Clock regression refusal is covered
        # by the existing advance() regression test.)
        self.assertEqual(self.send(tick=30), "ACCEPTED")
        self.assertEqual(self.r.view("a")["status"], "TIME_UNCERTAIN")
        self.assertIsNone(self.r.view("a")["value"])
        policy = ConsumerPolicy("hmi", {"TIME_UNCERTAIN": "UNAVAILABLE", "AVAILABLE": "ACCEPT_VALUE"})
        result = self.r.consumer_response("a", policy)
        self.assertEqual((result["response"], result["value"]), ("UNAVAILABLE", None))

    def test_policy_shape_refusals(self):
        for bad in ({"STALE": "ACCEPT_VALUE"}, {"NOPE": "UNAVAILABLE"}, {"AVAILABLE": "APPROVE"},
                    {"AVAILABLE": "ACCEPT_VALUE", "STALE": "ACCEPT_VALUE"}, {}, 5, None):
            with self.subTest(bad=bad), self.assertRaises(ReceiverError):
                ConsumerPolicy("hmi", bad)
        with self.assertRaises(ReceiverError):
            ConsumerPolicy("", {"AVAILABLE": "ACCEPT_VALUE"})
        with self.assertRaises(ReceiverError):
            self.r.consumer_response("a", {"AVAILABLE": "ACCEPT_VALUE"})


class UdpObservationInteroperability(unittest.TestCase):
    def test_connected_independent_datagram_peer(self):
        from engineering.simulation.observation_receiver import receive_datagram
        receiver = Receiver([Route("a", "A", "A", "json", 10, "unordered")])
        receiver.advance(10)
        receiver.open("a", 1, 1, clock())
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender, \
                socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as peer:
            sender.bind(("127.0.0.1", 0))
            peer.bind(("127.0.0.1", 0))
            sender.connect(peer.getsockname())
            peer.connect(sender.getsockname())
            payload = json.dumps(record(), sort_keys=True, separators=(",", ":")).encode("ascii")
            sender.send(bytes([1]) + len(payload).to_bytes(2, "big") + payload)
            self.assertEqual(receive_datagram(peer, receiver, "a", 1), "ACCEPTED")
            self.assertEqual(receiver.view("a")["value"], 42)
            sender.send(b"\x02\x00\x02x")
            with self.assertRaisesRegex(ReceiverError, "UDP_FRAME"):
                receive_datagram(peer, receiver, "a", 1)
            self.assertEqual(receiver.view("a")["value"], 42)
            sender.send(bytes([2]) + len(payload).to_bytes(2, "big") + payload)
            self.assertEqual(receive_datagram(peer, receiver, "a", 1), "DUPLICATE")
            receiver.advance(21)
            self.assertEqual(receiver.view("a")["status"], "STALE")


if __name__ == "__main__":
    unittest.main()
