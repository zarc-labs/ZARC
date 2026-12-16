"""WP10 projection tests for the admitted UART fixture; no native execution."""
# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.local_exchange.studio_capture_view import CaptureView, ROLES


def row(role, marker=None, event=None, variant="baseline"):
    return {"schema": "zarc.multi-ecu-observation/1", "mode": "RECORDED_REPLAY",
            "variant": variant, "environment": "SIL", "role": role,
            "clock_domain": role + ".device-uptime", "reverse_authority": False,
            "quality": "UNVERIFIED_OBSERVATION", "acceptance": "NOT RUN",
            "lifecycle": marker, "observation": event}


def complete(variant="baseline"):
    view = CaptureView("RECORDED_REPLAY", variant)
    for role in ROLES:
        view.append(row(role, "READY", variant=variant))
        if role == "gateway":
            view.append(row(role, "REJECTED_MALFORMED_FIXTURE", variant=variant))
        for seq in range(3):
            view.append(row(role, event={"role": role, "sequence": seq,
                "device_uptime_ms": 10 + seq * 5, "button": seq == 1,
                "duty": 50 if seq == 1 else 0}, variant=variant))
        view.append(row(role, "DONE", variant=variant))
    view.finish(True)
    return view


class CaptureProjectionTests(unittest.TestCase):
    def test_retention_and_arrival_order(self):
        view = complete()
        self.assertEqual(view.retention()["maximum_records"], 21)
        self.assertEqual(view.retention()["retained_records"], 21)
        rows = view.timeline()
        self.assertEqual([r["arrival_ordinal"] for r in rows], list(range(21)))
        self.assertIsNone(rows[0]["observation"])
        self.assertEqual(rows[0]["lifecycle"], "READY")
        self.assertEqual(rows[5]["lifecycle"], "READY")
        rows[1]["observation"]["duty"] = 99
        self.assertEqual(view.timeline()[1]["observation"]["duty"], 0)
        with self.assertRaises(ValueError):
            view.append(row("body", "READY"))

    def test_role_signal_and_clock_filter(self):
        view = complete()
        rows = view.timeline(role="body", signal="duty", start_ms=15, end_ms=15)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["observation"]["duty"], 50)
        self.assertNotIn("button", rows[0]["observation"])
        for kwargs in ({"start_ms": 0}, {"role": "body", "start_ms": True},
                       {"role": "body", "start_ms": 20, "end_ms": 10},
                       {"role": "body", "end_ms": -1}, {"role": "unknown"},
                       {"signal": "unknown"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                view.timeline(**kwargs)

    def test_simultaneous_signals_keep_units(self):
        view = complete()
        result = view.signal_series("body", ("duty", "button"))
        self.assertEqual(result["clock_domain"], "body.device-uptime")
        self.assertEqual(result["cross_clock_order"], "NOT ASSERTED")
        self.assertEqual(result["series"][0]["unit"], "%")
        self.assertEqual(result["series"][1]["unit"], "boolean")
        self.assertEqual([p["value"] for p in result["series"][0]["points"]], [0, 50, 0])
        self.assertEqual([p["value"] for p in result["series"][1]["points"]], [False, True, False])
        self.assertEqual(len(view.signal_series("body", start_ms=16)["series"][0]["points"]), 1)
        for signals in ((), ("duty", "duty"), ("unknown",), "duty"):
            with self.subTest(signals=signals), self.assertRaises(ValueError):
                view.signal_series("body", signals)

    def test_comparison_does_not_align_recordings(self):
        first, second = complete(), complete("revised")
        result = first.compare_recording(second, "body")
        self.assertEqual(result["alignment"], "NOT ASSERTED")
        self.assertEqual([r["variant"] for r in result["recordings"]], ["baseline", "revised"])
        self.assertEqual(result["acceptance"], "NOT RUN")
        for other in (first, CaptureView("RECORDED_REPLAY", "baseline")):
            with self.assertRaises(ValueError):
                first.compare_recording(other, "body")

    def test_invalid_and_stale_observations(self):
        view = CaptureView("RECORDED_REPLAY", "baseline")
        marker = row("body", "READY")
        marker["unknown"] = "not retained"
        view.append(marker)
        self.assertNotIn("unknown", view.timeline()[0])
        with self.assertRaises(ValueError):
            view.append(row("body", "READY"))
        self.assertEqual(view.retention()["retained_records"], 1)
        view.finish(False)
        self.assertEqual(view.signal_series("body")["freshness"], "STALE")
        self.assertEqual(view.signal_series("body")["series"][0]["points"], [])

    def test_fixture_bound_rejects_excess_before_completion(self):
        view = CaptureView("RECORDED_REPLAY", "baseline")
        view.append(row("body", "READY"))
        for seq in range(3):
            view.append(row("body", event={"role": "body", "sequence": seq,
                "device_uptime_ms": seq + 1, "button": False, "duty": 0}))
        with self.assertRaises(ValueError):
            view.append(row("body", event={"role": "body", "sequence": 3,
                "device_uptime_ms": 4, "button": False, "duty": 0}))
        self.assertEqual(view.retention()["retained_records"], 4)


if __name__ == "__main__":
    unittest.main()
