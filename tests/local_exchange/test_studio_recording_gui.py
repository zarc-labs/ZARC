"""Opt-in desktop recording journey on a provisioned graphical host."""
# SPDX-License-Identifier: Apache-2.0
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch


@unittest.skipUnless(os.environ.get("ZARC_STUDIO_GUI_TEST") == "1", "Provisioned GUI test is opt-in")
class RecordingGUIJourney(unittest.TestCase):
    def test_functional_and_native_fixture_recording(self):
        import tkinter as tk
        from engineering.local_exchange import studio_project, studio_recording as rec
        from engineering.local_exchange.studio_desktop import Desktop

        window = tk.Tk()
        self.addCleanup(window.destroy)
        ui = Desktop(window, studio_project.ROOT)

        def finish():
            # TIMING-DEPENDENT: opt-in Tk journey; the Desktop worker reports progress
            # only through ui.busy while the event loop runs, so pumping window.update()
            # with a short pause is the wait itself. Condition-driven: it exits as soon
            # as ui.busy clears, and the bounded deadline turns any stall into a named
            # failure instead of a hang.
            deadline = time.monotonic() + 15
            while ui.busy and time.monotonic() < deadline:
                window.update()
                time.sleep(.01)
            self.assertFalse(ui.busy, "Desktop recording operation timed out")
            window.update()

        with tempfile.TemporaryDirectory() as temp, patch.object(ui.message, "showerror") as errors:
            root = Path(temp)
            first, second = root / "functional.jsonl", root / "p01.jsonl"
            ecus = [{"id": "body", "isa": "arm", "memory_bytes": 64, "peripherals": {"lamp": "gpio"}}]
            events = [{"tick": 1, "ecu": "body", "port": "lamp", "value": 1},
                      {"tick": 2, "ecu": "body", "port": "lamp", "value": 0}]
            for widget, value in ((ui.configuration, ecus), (ui.events, events)):
                widget.delete("1.0", "end")
                widget.insert("1.0", json.dumps(value))
            ui.tabs.select(ui.recording_tab)
            window.update_idletasks()
            self.assertTrue(ui.recording_tab.winfo_ismapped())
            ui.rec_mode.set("functional")
            with patch.object(ui.dialog, "asksaveasfilename", return_value=str(first)):
                ui.acquire_recording()
                finish()
            self.assertEqual(rec.query(first)["matched"], 2)

            # Explicitly synthetic fixture text, not native execution evidence.
            samples = []
            for role in ("front", "rear", "body", "power"):
                lines = [f"ZARC-P01-NET {role} READY runtime=1"]
                if role in ("front", "rear"):
                    lines.append(f"ZARC-P01-PLANT {role} adc=123 demand=1 output=1 seq=1")
                    samples.append({"role": role, "adc": 123, "demand": 1, "output": 1,
                                    "seq": 1, "voltage_uv": 100000})
                (root / f"{role}.uart").write_text("\n".join(lines) + "\n", encoding="utf-8")
            guest = root / "guest.uart"
            guest.write_text("ZARC-P01-HPC READY runtime=1 zones=2\n"
                             "ZARC-P01-GRANT step=1 logical_ms=1000 front=1 rear=1 bits=3\n",
                             encoding="utf-8")
            (root / "grants.jsonl").write_text(json.dumps({"step": 1, "logical_ms": 1000,
                "hpc_ack": True, "samples": samples,
                "next_voltage_uv": {"front": 100000, "rear": 100000}}) + "\n", encoding="utf-8")
            ui.tabs.select(ui.native_recording_tab)
            window.update_idletasks()
            self.assertTrue(ui.native_recording_tab.winfo_ismapped())
            ui.p01_rec_directory.set(str(root))
            ui.p01_rec_guest.set(str(guest))
            ui.p01_rec_steps.set("1")
            with patch.object(ui.dialog, "asksaveasfilename", return_value=str(second)):
                ui.acquire_native_recording()
                finish()
            self.assertEqual(rec.query(second)["matched"], 11)
            ui.rec_first.set(str(first))
            ui.rec_second.set(str(second))
            ui.compare_recordings()
            finish()
            self.assertEqual(ui.last["alignment"], "NOT ASSERTED")
            self.assertEqual([r["matched"] for r in ui.last["recordings"]], [2, 11])
            errors.assert_not_called()


if __name__ == "__main__":
    unittest.main()
