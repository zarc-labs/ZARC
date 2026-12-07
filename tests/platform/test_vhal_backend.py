# SPDX-License-Identifier: MIT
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
