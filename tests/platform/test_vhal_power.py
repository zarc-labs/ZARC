# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.platform.vhal_observation import AOSP_TAG
from engineering.platform.vhal_power import POWER_REQUEST, POWER_REPORT, inspect_power, project_readiness


def sample(prop, state, *, status="AVAILABLE", timestamp=100, parameter=0):
    return {"prop": prop, "area_id": 0, "timestamp_ns": timestamp, "status": status,
            "int32_values": [state, parameter] if status == "AVAILABLE" else []}


class VhalPowerTests(unittest.TestCase):
    def readiness(self, request, report, ready=True):
        return project_readiness(request, report, release=AOSP_TAG, now_ns=110,
                                 max_age_ns=20, controller_ready=ready)

    def test_selected_ready_requires_local_controller(self):
        request, report = sample(POWER_REQUEST, 0), sample(POWER_REPORT, 6)
        self.assertTrue(self.readiness(request, report)["ready"])
        self.assertFalse(self.readiness(request, report, False)["ready"])
        self.assertFalse(self.readiness(request, report)["control_authority"])
        self.assertEqual(self.readiness(request, report)["native_interoperability"], "NOT RUN")

    def test_missing_stale_shutdown_and_waiting(self):
        request, report = sample(POWER_REQUEST, 0), sample(POWER_REPORT, 6)
        for req, rep in (
                (None, report), (request, None),
                (sample(POWER_REQUEST, 0, timestamp=89), report),
                (sample(POWER_REQUEST, 0, status="ERROR"), report),
                (sample(POWER_REQUEST, 1, parameter=1), report),
                (sample(POWER_REQUEST, 2), report),
                (request, sample(POWER_REPORT, 1))):
            with self.subTest(req=req, rep=rep):
                self.assertFalse(self.readiness(req, rep)["ready"])

    def test_reject_unsupported_data(self):
        for record in (
                sample(POWER_REPORT, 100),
                sample(POWER_REQUEST, 0, parameter=1),
                dict(sample(POWER_REQUEST, 0), area_id=1),
                dict(sample(POWER_REQUEST, 0), int32_values=[True, 0]),
                dict(sample(POWER_REQUEST, 0), status="UNAVAILABLE"),
                sample(0, 0)):
            with self.subTest(record=record), self.assertRaises(ValueError):
                inspect_power(record, release=AOSP_TAG)
        with self.assertRaises(ValueError):
            self.readiness(sample(POWER_REQUEST, 0, timestamp=111), sample(POWER_REPORT, 6))
        with self.assertRaises(ValueError):
            self.readiness(sample(POWER_REPORT, 6), sample(POWER_REQUEST, 0))
        with self.assertRaises(ValueError):
            inspect_power(sample(POWER_REQUEST, 0), release="unknown")

if __name__ == "__main__":
    unittest.main()
