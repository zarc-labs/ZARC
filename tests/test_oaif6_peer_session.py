# SPDX-License-Identifier: Apache-2.0
"""Framing and local session state tests; stub declaration is not OAIF admission."""
import unittest
from struct import pack

from engineering.integration.oaif.edition6_peer_session import (
    SCHEMA, PeerSession, encode, decode, exchange_local,
)


class DeclarationFixture:
    bundle_digest = "sha256:" + "1" * 64
    contract_digest = "sha256:" + "2" * 64

    def document(self):
        return {"service": [{"member": "speed", "provider": "central", "discovered": True,
                             "authorized": True, "revoked": False, "supported": ["read"], "required": ["read"]}]}

    def member(self, name):
        if name != "speed":
            raise ValueError("unknown fixture member")
        return {"kind": "property", "access": "read"}

    def validate_member_value(self, name, value, *, purpose, quality):
        if name != "speed" or type(value) is not int or purpose != "read" or quality != "valid":
            raise ValueError("invalid fixture value")


def build(provider=lambda name, purpose, inputs: {"value": 72, "quality": "valid"}, clock=lambda: 0):
    return PeerSession(DeclarationFixture(), "sha256:" + "1"*64, "sha256:" + "2"*64, "central", "studio",
                       ("speed",), provider, lease_ns=10, clock=clock)


def hello():
    return {"schema": SCHEMA, "kind": "hello", "client": "studio", "provider": "central",
            "bundle_sha256": "sha256:" + "1"*64, "contract_sha256": "sha256:" + "2"*64, "features": ["read"]}


def reading():
    return {"schema": SCHEMA, "kind": "request", "member": "speed", "inputs": None}


class PeerSessionTests(unittest.TestCase):
    def test_exact_framing_and_duplicate_refusal(self):
        self.assertEqual(decode(encode(hello())), hello())
        raw = b'{"a":1,"a":2}'
        with self.assertRaises(ValueError):
            decode(pack("!I", len(raw)) + raw)

    def test_unsafe_integers_and_nonfinite_refused(self):
        for value in (2**53, float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                encode({"x": value})

    def test_local_socket_transfer_and_close(self):
        result = exchange_local(build(), [hello(), reading(),
                                          {"schema": SCHEMA, "kind": "close", "member": None, "inputs": None}])
        self.assertEqual(result["exchanges"][1]["response"]["outcome"]["value"], 72)
        self.assertEqual(result["exchanges"][2]["response"]["kind"], "closed")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_pin_mismatch_and_unoffered_feature(self):
        for message in ({**hello(), "bundle_sha256": "sha256:" + "3"*64}, {**hello(), "features": ["resume"]}):
            with self.assertRaises(ValueError):
                build().handle(message)

    def test_unprefixed_identity_is_not_an_edition_six_digest(self):
        with self.assertRaises(ValueError):
            PeerSession(DeclarationFixture(), "1"*64, "sha256:" + "2"*64, "central", "studio",
                        ("speed",), lambda *_: {"value": 0, "quality": "valid"})

    def test_replay_and_lease_expiry(self):
        tick = [0]
        session = build(clock=lambda: tick[0])
        token = session.handle(hello())["session"]
        request = {**reading(), "session": token, "sequence": 1}
        session.handle(request)
        with self.assertRaises(ValueError):
            session.handle(request)
        tick[0] = 10
        with self.assertRaisesRegex(ValueError, "lease"):
            session.handle({**reading(), "session": token, "sequence": 2})

    def test_provider_failure_consumes_sequence(self):
        session = build(provider=lambda *args: {"value": "bad", "quality": "valid"})
        token = session.handle(hello())["session"]
        request = {**reading(), "session": token, "sequence": 1}
        with self.assertRaisesRegex(ValueError, "fixture"):
            session.handle(request)
        with self.assertRaisesRegex(ValueError, "sequence"):
            session.handle(request)


if __name__ == "__main__":
    unittest.main()
