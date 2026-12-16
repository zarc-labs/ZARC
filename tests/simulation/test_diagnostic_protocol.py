# SPDX-License-Identifier: Apache-2.0
import json
import unittest
from engineering.simulation.diagnostic_protocol import DiagnosticProtocol, SCHEMA, MAX_REQUEST
from tests.simulation import test_diagnostic_session


class DiagnosticProtocolTests(unittest.TestCase):
    def setUp(self):
        fixture = test_diagnostic_session.DiagnosticSessionTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture = fixture
        self.alice = DiagnosticProtocol(fixture.api, "alice")
        self.bob = DiagnosticProtocol(fixture.api, "bob")

    def exchange(self, endpoint, command, **fields):
        # Independent JSON client, not the server's canonical serializer.
        raw = json.dumps({"schema": SCHEMA, "request_id": "client-1",
                          "command": command, **fields}).encode()
        response = json.loads(endpoint.exchange(raw))
        self.assertEqual(response["request_id"], "client-1")
        return response

    def test_allowed_and_refused_wire_operations(self):
        token = self.exchange(self.alice, "open", role="body")["payload"]["token"]
        allowed = self.exchange(self.alice, "request", token=token, operation="observations")
        self.assertEqual(allowed["status"], "OK")
        self.assertEqual(len(allowed["payload"]["payload"]), 3)
        self.assertEqual(self.exchange(self.bob, "request", token=token, operation="catalog")["code"],
                         "SESSION_UNAVAILABLE")
        self.assertEqual(self.exchange(self.alice, "request", token=token, operation="write")["code"],
                         "UNSUPPORTED_OPERATION")
        self.assertEqual(self.exchange(self.alice, "open", role="body", principal="bob")["code"],
                         "INVALID_REQUEST")

    def test_expiry_limit_and_close(self):
        a = self.exchange(self.alice, "open", role="body")["payload"]["token"]
        b = self.exchange(self.bob, "open", role="sensor")["payload"]["token"]
        self.assertEqual(self.exchange(self.alice, "open", role="gateway")["code"], "SESSION_LIMIT")
        self.fixture.now = 10
        self.assertEqual(self.exchange(self.bob, "request", token=b, operation="catalog")["code"],
                         "SESSION_UNAVAILABLE")
        self.assertEqual(self.exchange(self.alice, "request", token=a, operation="catalog")["code"],
                         "SESSION_UNAVAILABLE")
        token = self.exchange(self.alice, "open", role="body")["payload"]["token"]
        self.assertEqual(self.exchange(self.alice, "close", token=token)["status"], "OK")
        self.assertEqual(self.exchange(self.alice, "close", token=token)["code"], "SESSION_UNAVAILABLE")

    def test_malformed_and_bounds(self):
        for raw in (b"", b"[" , b"x"*(MAX_REQUEST+1), b'{"a":1,"a":2}'):
            self.assertEqual(json.loads(self.alice.exchange(raw))["code"], "INVALID_REQUEST")

if __name__ == "__main__":
    unittest.main()
