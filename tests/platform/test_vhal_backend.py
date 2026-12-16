# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.platform.vhal_observation import AOSP_TAG
from engineering.platform.vhal_backend import ReadOnlyVhalSession

SPEED, BATTERY = 0x11600207, 0x11600309


class FixtureProvider:
    identity = "fixture"
    interface_revision = "local-1"

    def __init__(self):
        self.open_ok = self.close_ok = True
        self.calls = []
        self.rows = {}

    def open(self):
        self.calls.append("open")
        return self.open_ok

    def close(self):
        self.calls.append("close")
        return self.close_ok

    def read(self, prop):
        self.calls.append(prop)
        return self.rows[prop]


class VhalBackendTests(unittest.TestCase):
    def setUp(self):
        self.provider = FixtureProvider()
        self.manifest = {"schema": "zarc.vhal-read-session/1", "release": AOSP_TAG,
                         "provider": "fixture", "interface_revision": "local-1",
                         "properties": [SPEED, BATTERY], "max_age_ns": 10}
        self.session = ReadOnlyVhalSession(self.provider, manifest=self.manifest,
                                          expected_manifest_sha256=sha256_object(self.manifest))

    def row(self, prop, timestamp, value):
        return {"prop": prop, "area_id": 0, "timestamp_ns": timestamp,
                "status": "AVAILABLE", "float_values": [value]}

    def test_poll_stale_and_unavailable(self):
        self.session.open("boot-1")
        self.provider.rows[SPEED] = self.row(SPEED, 95, 10)
        report = self.session.poll(100)
        self.assertEqual(report["properties"]["PERF_VEHICLE_SPEED"]["value"], 10)
        self.assertEqual(report["properties"]["EV_BATTERY_LEVEL"]["status"], "UNAVAILABLE")
        self.assertEqual(len(report["properties"]), 2)
        self.assertFalse(report["control_authority"])
        report = self.session.poll(106)
        self.assertEqual(report["properties"]["PERF_VEHICLE_SPEED"]["status"], "STALE")
        self.provider.rows[SPEED] = self.row(SPEED, 95, 11)
        report = self.session.poll(107)
        self.assertEqual(report["properties"]["PERF_VEHICLE_SPEED"]["status"], "UNAVAILABLE")
        self.assertIsNone(report["properties"]["PERF_VEHICLE_SPEED"]["value"])
        self.assertEqual(report["native_interoperability"], "NOT RUN")

    def test_restart_requires_new_epoch_and_clears_history(self):
        self.session.open("boot-1")
        self.provider.rows[SPEED] = self.row(SPEED, 95, 10)
        self.session.poll(100)
        self.session.close()
        with self.assertRaises(ValueError):
            self.session.open("boot-1")
        self.session.open("boot-2")
        self.provider.rows[SPEED] = self.row(SPEED, 1, 2)
        self.assertEqual(self.session.poll(2)["properties"]["PERF_VEHICLE_SPEED"]["value"], 2)

    def test_failed_open_requires_cleanup(self):
        self.provider.open_ok = False
        with self.assertRaises(ValueError):
            self.session.open("boot-1")
        with self.assertRaises(ValueError):
            self.session.open("boot-2")
        self.provider.close_ok = False
        with self.assertRaises(ValueError):
            self.session.close()
        self.provider.close_ok = True
        self.session.close()
        self.provider.open_ok = True
        self.session.open("boot-2")
        self.assertEqual(self.provider.calls, ["open", "close", "close", "open"])


class VhalPowerSessionTests(unittest.TestCase):
    def setUp(self):
        from engineering.platform.vhal_power import POWER_REQUEST, POWER_REPORT
        self.request, self.report = POWER_REQUEST, POWER_REPORT
        self.provider = FixtureProvider()
        self.manifest = {"schema": "zarc.vhal-read-session/2", "release": AOSP_TAG,
                         "provider": "fixture", "interface_revision": "local-1",
                         "properties": [SPEED, self.request, self.report], "max_age_ns": 10}
        self.session = self.create(self.manifest)

    def create(self, manifest):
        return ReadOnlyVhalSession(self.provider, manifest=manifest,
                                   expected_manifest_sha256=sha256_object(manifest))

    def power(self, prop, timestamp, state):
        return {"prop": prop, "area_id": 0, "timestamp_ns": timestamp,
                "status": "AVAILABLE", "int32_values": [state, 0]}

    def test_power_poll_in_same_epoch_and_fail_closed(self):
        self.session.open("boot-1")
        self.provider.rows = {
            SPEED: {"prop": SPEED, "area_id": 0, "timestamp_ns": 95,
                    "status": "AVAILABLE", "float_values": [3]},
            self.request: self.power(self.request, 95, 0),
            self.report: self.power(self.report, 95, 6),
        }
        report = self.session.poll(100, controller_ready=True)
        self.assertEqual(report["schema"], "zarc.vhal-read-session-report/2")
        self.assertEqual(report["properties"]["PERF_VEHICLE_SPEED"]["value"], 3)
        self.assertTrue(report["power_readiness"]["ready"])
        self.assertFalse(self.session.poll(101)["power_readiness"]["ready"])
        self.assertFalse(self.session.poll(106, controller_ready=True)["power_readiness"]["ready"])
        self.provider.rows[self.request] = self.power(self.request, 107, 0)
        self.provider.rows[self.report] = self.power(self.report, 107, 6)
        self.assertTrue(self.session.poll(107, controller_ready=True)["power_readiness"]["ready"])
        self.provider.rows[self.request] = self.power(self.request, 107, 1)
        result = self.session.poll(108, controller_ready=True)
        self.assertFalse(result["power_readiness"]["ready"])
        self.assertIn("AP_POWER_STATE_REQ", result["unavailable_reasons"])
        del self.provider.rows[self.report]
        self.assertFalse(self.session.poll(109, controller_ready=True)["power_readiness"]["ready"])
        self.session.close()
        self.session.open("boot-2")
        self.provider.rows[self.request] = self.power(self.request, 1, 0)
        self.provider.rows[self.report] = self.power(self.report, 1, 6)
        self.assertTrue(self.session.poll(2, controller_ready=True)["power_readiness"]["ready"])

    def test_manifest_admission(self):
        for manifest in (dict(self.manifest, schema="zarc.vhal-read-session/1"),
                         dict(self.manifest, properties=[self.request]),
                         dict(self.manifest, properties=[self.report, self.report])):
            with self.subTest(manifest=manifest), self.assertRaises(ValueError):
                self.create(manifest)

if __name__ == "__main__":
    unittest.main()
