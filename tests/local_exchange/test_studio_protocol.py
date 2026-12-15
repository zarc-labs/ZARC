"""Scoped tests for the published Studio provider-bridge protocol advertisement."""
# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import tempfile
import unittest

from engineering.local_exchange import studio_protocol as protocol
from engineering.local_exchange import studio_sessions as sessions


def write_document(root, changes):
    document = protocol.advertisement()
    document.update(changes)
    path = Path(root) / "provider-protocol.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


class StudioProtocolTests(unittest.TestCase):
    def test_published_advertisement_is_emitted(self):
        document = protocol.advertisement()
        self.assertEqual(document["schema"], protocol.SCHEMA)
        self.assertEqual(document["compatibility"], protocol.RULE)
        self.assertEqual(document["acceptance"], "NOT RUN")
        advertised = protocol.advertise()
        self.assertEqual(advertised, {"protocol_version": document["protocol_version"],
                                      "protocol_supported": document["protocol_supported"]})
        self.assertEqual(advertised["protocol_version"], "1.0.0")
        self.assertEqual(advertised["protocol_supported"],
                         {"minimum": "1.0.0", "maximum": "1.0.0"})

    def test_host_readiness_publishes_the_advertisement(self):
        advertised = protocol.advertise()
        readiness = sessions.host_readiness()
        self.assertEqual(readiness["protocol_version"], advertised["protocol_version"])
        self.assertEqual(readiness["protocol_supported"], advertised["protocol_supported"])
        # No consumer version was stated, so the provider must not assume one.
        self.assertEqual(readiness["protocol_compatibility"]["state"], "absent")
        self.assertEqual(sessions.host_readiness(advertised["protocol_version"])
                         ["protocol_compatibility"]["state"], "compatible")
        self.assertEqual(sessions.host_readiness("2.0.0")
                         ["protocol_compatibility"]["state"], "incompatible")

    def test_negotiation_accepts_the_supported_range(self):
        self.assertEqual(protocol.negotiate("1.0.0")["state"], "compatible")
        # An older revision inside a widened published range stays usable.
        wider = ("1.0.0", "1.4.0")
        self.assertEqual(protocol.negotiate("1.2.0", wider)["state"], "compatible")
        self.assertEqual(protocol.negotiate("1.0.0", wider)["state"], "compatible")
        self.assertEqual(protocol.negotiate("1.4.0", wider)["state"], "compatible")

    def test_negotiation_refuses_unsupported_versions(self):
        wider = ("1.0.0", "1.4.0")
        for version, reason in (("2.0.0", "major"), ("0.9.0", "major"),
                               ("1.5.0", "range"), ("0.9.9", "major")):
            with self.subTest(version=version):
                outcome = protocol.negotiate(version, wider)
                self.assertEqual(outcome["state"], "incompatible")
                self.assertEqual(outcome["version"], version)
                self.assertIn(reason, outcome["reason"])

    def test_missing_and_malformed_versions_stay_distinct(self):
        absent = protocol.negotiate(None)
        self.assertEqual(absent["state"], "absent")
        self.assertIsNone(absent["version"])
        self.assertIn("no protocol version", absent["reason"])
        for malformed in ("1.0", "1", "v1.0.0", "1.0.0.0", "", 1, 1.0, True,
                          ["1.0.0"], {"version": "1.0.0"}):
            with self.subTest(malformed=malformed):
                outcome = protocol.negotiate(malformed)
                self.assertEqual(outcome["state"], "invalid")
                self.assertIsNone(outcome["version"])
        # An absent advertisement must never be reported as the malformed case,
        # or a pre-negotiation revision looks like a corrupt one.
        self.assertNotEqual(absent["reason"], protocol.negotiate("1.0")["reason"])

    def test_negotiation_refuses_an_unusable_range(self):
        for supported in (("1.0.0", "2.0.0"), ("1.4.0", "1.0.0"), ("1.0.0",),
                          ("1.0", "1.4"), "1.0.0", ("1.0.0", "1.4.0", "1.5.0")):
            with self.subTest(supported=supported):
                with self.assertRaises(ValueError):
                    protocol.negotiate("1.2.0", supported)

    def test_damaged_advertisements_are_refused(self):
        cases = (
            ({"schema": "zarc.studio-provider-bridge-protocol/2"}, "schema"),
            ({"compatibility": "anything_goes"}, "rule"),
            ({"acceptance": "PASS"}, "acceptance"),
            ({"protocol_version": "1.0"}, "version"),
            ({"protocol_version": "2.0.0"}, "range"),
            ({"protocol_supported": {"minimum": "1.0.0", "maximum": "2.0.0"}}, "major"),
            ({"protocol_supported": {"minimum": "1.2.0", "maximum": "1.0.0"}}, "maximum"),
            ({"protocol_supported": {"minimum": "1.0.0"}}, "minimum and maximum"),
            ({"protocol_supported": {"minimum": "1.0.0", "maximum": "1.0.0",
                                     "extra": "1.0.0"}}, "protocol_supported"),
            ({"scope": ""}, "scope"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            for changes, expected in cases:
                with self.subTest(changes=sorted(changes)):
                    path = write_document(tmp, changes)
                    with self.assertRaisesRegex(ValueError, expected):
                        protocol.advertisement(path)

    def test_advertisement_rejects_missing_unknown_and_duplicate_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            for field in protocol.FIELDS:
                document = protocol.advertisement()
                document.pop(field)
                path = Path(tmp) / ("missing-" + field + ".json")
                path.write_text(json.dumps(document), encoding="utf-8")
                with self.subTest(missing=field), self.assertRaises(ValueError):
                    protocol.advertisement(path)
            path = Path(tmp) / "unknown.json"
            path.write_text(json.dumps(dict(protocol.advertisement(),
                                            protocol_extension="1.0.0")), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unknown protocol_extension"):
                protocol.advertisement(path)
            duplicate = ("{\n" + ",\n".join(
                '"protocol_version": "1.0.0"' for _ in range(2)) + "\n}")
            path = Path(tmp) / "duplicate.json"
            path.write_text(duplicate, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "repeats the field"):
                protocol.advertisement(path)

    def test_unreadable_advertisement_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "absent.json"
            with self.assertRaisesRegex(ValueError, "cannot be read"):
                protocol.advertisement(missing)
            corrupt = Path(tmp) / "corrupt.json"
            corrupt.write_text("{", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "not valid JSON"):
                protocol.advertisement(corrupt)
            oversized = Path(tmp) / "oversized.json"
            oversized.write_text(json.dumps(dict(protocol.advertisement(),
                                                 scope="x" * protocol.MAX_BYTES)),
                                 encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "exceeds"):
                protocol.advertisement(oversized)
            # The real document must remain readable from this checkout.
            self.assertEqual(protocol.advertisement()["schema"], protocol.SCHEMA)


if __name__ == "__main__":
    unittest.main()
