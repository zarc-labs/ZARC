"""Read-only capture projection checks; synthetic records are not native evidence."""
# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.local_exchange.studio_capture_view import CaptureView, ROLES


def row(role, marker=None, event=None):
    return {"schema": "zarc.multi-ecu-observation/1", "mode": "LIVE_CAPTURE",
            "variant": "baseline", "environment": "SIL", "role": role,
            "clock_domain": role + ".device-uptime", "quality": "UNVERIFIED_OBSERVATION",
            "acceptance": "NOT RUN", "reverse_authority": False,
            "lifecycle": marker, "observation": event}


def event(role, sequence, uptime):
    return {"role": role, "sequence": sequence, "device_uptime_ms": uptime,
            "button": sequence == 1, "duty": 50 if role == "body" and sequence == 1 else 0}


class CaptureViewTests(unittest.TestCase):
    def test_complete_historical_and_clock_separation(self):
        view = CaptureView("LIVE_CAPTURE", "baseline")
        for role in ROLES:
            view.append(row(role, "READY"))
            if role == "gateway":
                view.append(row(role, "REJECTED_MALFORMED_FIXTURE"))
            for sequence in range(3):
                view.append(row(role, event=event(role, sequence, sequence+1)))
            view.append(row(role, "DONE"))
        view.finish(True)
        snapshot = view.snapshot()
        self.assertEqual(snapshot["freshness"], "HISTORICAL")
        self.assertEqual(snapshot["cross_clock_order"], "NOT ASSERTED")
        self.assertEqual(snapshot["nodes"]["body"]["observations"][1]["duty"], 50)
        snapshot["nodes"]["body"]["observations"].clear()
        self.assertEqual(len(view.snapshot()["nodes"]["body"]["observations"]), 3)
        with self.assertRaises(ValueError):
            view.append(row("body", "READY"))

    def test_incomplete_and_failed_stale(self):
        view = CaptureView("LIVE_CAPTURE", "baseline")
        view.append(row("body", "READY"))
        with self.assertRaises(ValueError):
            view.finish(True)
        self.assertEqual(view.snapshot()["freshness"], "STALE")
        view = CaptureView("LIVE_CAPTURE", "baseline")
        view.finish(False)
        self.assertEqual(view.snapshot()["freshness"], "STALE")

    def test_identity_and_order_refusals(self):
        view = CaptureView("LIVE_CAPTURE", "baseline")
        with self.assertRaises(ValueError):
            view.append(dict(row("body", "READY"), clock_domain="other"))
        with self.assertRaises(ValueError):
            view.append(row("body", event=event("body", 0, 1)))
        view.append(row("body", "READY"))
        view.append(row("body", event=event("body", 0, 2)))
        with self.assertRaises(ValueError):
            view.append(row("body", event=event("body", 1, 2)))
        with self.assertRaises(ValueError):
            view.append(dict(row("body", event=event("body", 1, 3)), reverse_authority=True))
        self.assertEqual(len(view.snapshot()["nodes"]["body"]["observations"]), 1)


if __name__ == "__main__":
    unittest.main()
