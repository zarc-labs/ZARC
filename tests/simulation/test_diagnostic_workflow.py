"""Offline interoperability tests, not independent automotive conformance."""
# SPDX-License-Identifier: Apache-2.0
import unittest
from xml.etree import ElementTree

from engineering.local_exchange.serialization import sha256_object
from engineering.simulation import diagnostic_workflow as w
from tests.simulation import test_diagnostic_session as sessions


class TransportExampleTests(unittest.TestCase):
    def test_roundtrip_every_payload_length(self):
        for size in range(1, w.MAX_PAYLOAD + 1):
            payload = bytes(range(size))
            self.assertEqual(w.reassemble(w.segment(payload)), payload)
            self.assertEqual(w.unwrap(w.envelope(payload)), payload)

    def test_segment_refusals(self):
        frames = w.segment(bytes(range(128)))
        for invalid in ([], frames[:-1], frames + [b"\x21\x01"],
                        [frames[0], frames[2]] + frames[2:], [b"\x01"], [b"\x00"]):
            with self.assertRaises(ValueError):
                w.reassemble(invalid)
        for payload in (b"", b"x" * 129, bytearray(b"x")):
            with self.assertRaises(ValueError):
                w.segment(payload)

    def test_envelope_refusals(self):
        packet = w.envelope(b"abc")
        for bad in (packet[:-1], packet + b"x", b"\x03" + packet[1:],
                    packet[:9] + b"\x03" + packet[10:]):
            with self.assertRaises(ValueError):
                w.unwrap(bad)

    def test_description(self):
        parsed = ElementTree.fromstring(w.description_xml())
        self.assertEqual(parsed.tag, "{urn:zarc:fixture-diagnostics:1}fixture-description")
        self.assertEqual([x.attrib["name"] for x in parsed.findall("{urn:zarc:fixture-diagnostics:1}read")],
                         w.description()["operations"])
        self.assertEqual(w.description()["standard_conformance"], "NOT ASSERTED")


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        fixture = sessions.DiagnosticSessionTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.api = fixture.api

    def test_read_only_service_example(self):
        token = self.api.open("alice", "body")
        request = b"\x22" + w.FIXTURE_DID
        self.assertEqual(w.uds_example(self.api, "alice", token, request),
                         b"\x62" + w.FIXTURE_DID + bytes([0, 50, 0]))
        self.assertEqual(w.uds_example(self.api, "alice", token, b"\x2e"), b"\x7f\x2e\x11")
        self.assertEqual(w.uds_example(self.api, "alice", token, b"\x22"), b"\x7f\x22\x13")
        self.assertEqual(w.uds_example(self.api, "alice", token, b"\x22\x00\x00"), b"\x7f\x22\x31")
        with self.assertRaises(ValueError):
            w.uds_example(self.api, "bob", token, request)
        self.api.close("alice", token)
        token = self.api.open("bob", "sensor")
        self.assertEqual(w.uds_example(self.api, "bob", token, request), b"\x7f\x22\x31")

    def test_discovery_and_measurement_scope(self):
        token = self.api.open("alice", "body")
        result = w.discovery(self.api, "alice", token)
        self.assertEqual(result["role"], "body")
        self.assertEqual(result["availability"]["current_health"], "UNKNOWN")
        self.assertEqual(result["binding"], "LOCAL_ONLY")
        result = w.measurement(self.api, "alice", token)
        self.assertEqual(result["configured_percent"], 50)
        self.assertFalse(result["write_authority"])
        self.api.close("alice", token)
        token = self.api.open("bob", "sensor")
        self.assertEqual(w.measurement(self.api, "bob", token)["status"], "UNAVAILABLE")

    def test_obd_no_invented_vehicle_data(self):
        token = self.api.open("alice", "body")
        result = w.obd_example(self.api, "alice", token, b"\x01\x00")
        self.assertEqual(result["response"], b"\x41\x00\x00\x00\x00\x00")
        self.assertEqual(result["vehicle_data"], "UNAVAILABLE")
        self.assertIsNone(w.obd_example(self.api, "alice", token, b"\x01\x0c")["response"])

    def test_sequence_and_digest(self):
        sequence = {"schema": w.SCHEMA, "steps": ["inventory", "events", "availability"]}
        result = w.run_sequence(self.api, "alice", "gateway", sequence)
        record = result["record"]
        self.assertEqual(result["record_sha256"], sha256_object(record))
        self.assertEqual(record["outputs"][1]["payload"][0]["event"], "FIXTURE_MALFORMED_INPUT_REJECTED")
        self.assertEqual(record["acceptance"], "NOT RUN")
        self.api.open("alice", "body")
        self.api.open("alice", "gateway")  # sequence released its slot

    def test_invalid_sequence_never_opens_session(self):
        for steps in ([], ["reset"], ["inventory"] * 17, [None]):
            with self.assertRaises(ValueError):
                w.run_sequence(self.api, "alice", "body", {"schema": w.SCHEMA, "steps": steps})
        self.api.open("alice", "body")
        self.api.open("alice", "gateway")


class ConformanceDeclarationTests(unittest.TestCase):
    def test_description_publishes_versioned_registry_and_units(self):
        described = w.description()
        self.assertEqual(described["schema_registry"], [{
            "schema": w.SCHEMA, "version": 1,
            "fields": [{"name": "fixture_duty_command", "unit": "percent"},
                       {"name": "duty_command_percent", "unit": "percent"}],
            "unsupported_fields": list(w.UNSUPPORTED),
            "conformance_scope": "FIXTURE_ONLY"}])
        self.assertEqual(described["unsupported"], list(w.UNSUPPORTED))
        self.assertEqual(described["conformance_claim_policy"],
                         "PINNED_SCOPE_AND_EVIDENCE_REQUIRED")
        self.assertEqual(described["standard_conformance"], "NOT ASSERTED")

    def test_declaration_records_pinned_scope_and_evidence_without_asserting(self):
        result = w.declare_conformance({"standard": "ASAM TDF", "scope": "fixture read projection"},
                                       scope_sha256="a" * 64, evidence_sha256="b" * 64)
        self.assertEqual(result["schema"], w.CONFORMANCE_DECLARATION_SCHEMA)
        self.assertEqual(result["status"], "DECLARED_PENDING_INDEPENDENT_VALIDATION")
        self.assertFalse(result["asserted"])
        self.assertEqual(result["source_schema"], w.SCHEMA)
        self.assertEqual(result["scope_sha256"], "a" * 64)
        self.assertEqual(result["evidence_sha256"], "b" * 64)
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_declaration_refuses_unpinned_or_malformed_claims(self):
        claim = {"standard": "ASAM TDF", "scope": "fixture read projection"}
        for scope, evidence in (("0" * 63, "b" * 64), (None, "b" * 64),
                                ("a" * 64, "g" * 64), ("a" * 64, 1)):
            with self.subTest(scope=scope, evidence=evidence), self.assertRaises(ValueError):
                w.declare_conformance(claim, scope_sha256=scope, evidence_sha256=evidence)
        for bad in (None, [], {"standard": "", "scope": "s"}, {"standard": "S", "scope": "  "},
                    {"standard": "S"}, {"standard": "S", "scope": "s", "extra": 1}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                w.declare_conformance(bad, scope_sha256="a" * 64, evidence_sha256="b" * 64)

if __name__ == "__main__":
    unittest.main()
