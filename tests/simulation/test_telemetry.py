# SPDX-License-Identifier: Apache-2.0
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from engineering.simulation.telemetry import events
from tests.simulation.test_provider import synthetic

class TelemetryTests(unittest.TestCase):
    def test_replay_and_fail_closed(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/"body.uart"
            p.write_bytes(synthetic("body"))
            records=list(events(p,False))
            self.assertEqual(len(records),3)
            self.assertEqual(records[1]["duty"],50)
            self.assertEqual(records[0]["mode"],"RECORDED_REPLAY")
            self.assertEqual(records[0]["quality"],"UNVERIFIED_OBSERVATION")
            p.write_bytes(synthetic("body").replace(b"ZARC-VEH DONE body",b""))
            with self.assertRaises(ValueError): list(events(p,False))
    def test_live_mode_is_explicit(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/"body.uart"
            subscription = events(p, True)
            p.write_bytes(synthetic("body"))
            self.assertEqual(list(subscription)[0]["mode"], "LIVE_CAPTURE")
            self.assertEqual(list(events(p, True))[0]["mode"], "RECORDED_REPLAY")

    def test_variant_and_invalid_capture(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "body.uart"
            path.write_bytes(synthetic("body", 25))
            self.assertEqual(list(events(path, False, variant="revised"))[1]["duty"], 25)
            with self.assertRaises(ValueError):
                list(events(path, False, variant="baseline"))
            for raw in (
                synthetic("body") + b"ZARC-VEH FAIL body io\n",
                synthetic("body") + b"ZARC-VEH DONE body\n",
                synthetic("body").replace(b" 1 50\n", b" 0 0\n"),
                synthetic("body").replace(b"110", b"100"),
            ):
                with self.subTest(raw=raw):
                    path.write_bytes(raw)
                    with self.assertRaises(ValueError):
                        list(events(path, False))

    def test_display_clears_live_state_on_all_terminal_events(self):
        from engineering.simulation.telemetry import PAGE
        self.assertIn("classList.remove('on')", PAGE)
        self.assertIn("style.width='0%'", PAGE)
        for event in ("done", "invalid"):
            self.assertIn(f"addEventListener('{event}',()=>finish(", PAGE)
        self.assertIn("stream.onerror=()=>finish(", PAGE)

if __name__ == "__main__":
    unittest.main()
