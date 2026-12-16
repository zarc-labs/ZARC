# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.tooling.simulation.verify_vhal_release import evaluate, check_enum


PROPERTY = b"""
enum VehicleProperty {
    INVALID = 0,
    /** @change_mode VehiclePropertyChangeMode.ON_CHANGE
      * @access VehiclePropertyAccess.READ */
    AP_POWER_STATE_REQ = 0x0A00 + 0x10000000 + 0x01000000
        + 0x00410000,
    /** @change_mode VehiclePropertyChangeMode.ON_CHANGE
      * @access VehiclePropertyAccess.READ_WRITE */
    AP_POWER_STATE_REPORT = 0x0A01 + 0x10000000 + 0x01000000
        + 0x00410000,
}
"""
REQUEST = b"""enum VehicleApPowerStateReq {
    ON = 0, // normal operation
    SHUTDOWN_PREPARE = 1,
    CANCEL_SHUTDOWN = 2,
    FINISHED = 3,
}"""
REPORT = b"""enum VehicleApPowerStateReport {
    WAIT_FOR_VHAL = 0x1,
    DEEP_SLEEP_ENTRY = 2,
    ON = 0x6,
}"""


def fixture():
    return {"VehicleProperty": PROPERTY, "VehicleApPowerStateReq": REQUEST,
            "VehicleApPowerStateReport": REPORT}


class VhalReleaseTests(unittest.TestCase):
    def test_selected_fixture(self):
        report = evaluate(fixture())
        self.assertEqual(report["source_declarations"], "MATCH")
        self.assertEqual(report["native_interoperability"], "NOT RUN")
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual([x["property_id"] for x in report["properties"]],
                         [0x11410A00, 0x11410A01])

    def test_reject_property_semantic_change(self):
        for original, changed in (
                (b"0x00410000", b"0x00400000"),
                (b"VehiclePropertyAccess.READ */", b"VehiclePropertyAccess.WRITE */"),
                (b"VehiclePropertyChangeMode.ON_CHANGE", b"VehiclePropertyChangeMode.STATIC"),
                (b"0x0A00", b"0x0A02")):
            sources = fixture()
            sources["VehicleProperty"] = PROPERTY.replace(original, changed, 1)
            with self.subTest(original=original), self.assertRaises(ValueError):
                evaluate(sources)

    def test_reject_enum_change_and_comment_spoofing(self):
        sources = fixture()
        sources["VehicleApPowerStateReport"] = REPORT.replace(b"ON = 0x6", b"ON = 7")
        with self.assertRaises(ValueError):
            evaluate(sources)
        with self.assertRaises(ValueError):
            check_enum(b"enum Example { /* ON = 0, */ OFF = 1, }", "Example", {0: "ON"})
        with self.assertRaises(ValueError):
            check_enum(b"enum Example { ON = 0, ON = 0, }", "Example", {0: "ON"})
        with self.assertRaises(ValueError):
            check_enum(b"enum Example { ON = 1 + 1, }", "Example", {2: "ON"})

    def test_reject_missing_source(self):
        sources = fixture()
        del sources["VehicleApPowerStateReq"]
        with self.assertRaises(ValueError):
            evaluate(sources)

if __name__ == "__main__":
    unittest.main()
