# SPDX-License-Identifier: Apache-2.0
import hashlib
import unittest

from engineering.simulation.ldf import import_ldf
from engineering.simulation.lin import SlotStatus


LDF = b'''LIN_description_file;
LIN_protocol_version = "2.2";
LIN_language_version = "2.2";
LIN_speed = 19.2 kbps;
Nodes { Master: Controller, 5 ms, 0.1 ms; Slaves: Responder; }
Signals {
    Reading: 4, 3, Responder, Controller;
    Flag: 1, 1, Responder, Controller;
    Command: 8, 0, Controller, Responder;
}
Frames {
    Status: 0x10, Responder, 1 { Reading, 0; Flag, 4; }
    Setpoint: 0x11, Controller, 1 { Command, 0; }
}
Schedule_tables { Main { Status delay 5 ms; Setpoint delay 5 ms; } }
'''


def load(raw=LDF):
    return import_ldf(raw, expected_sha256=hashlib.sha256(raw).hexdigest())


class LdfTests(unittest.TestCase):
    def test_import_and_cluster(self):
        result = load()
        self.assertEqual(result["baud"], 19200)
        self.assertEqual(result["jitter_ns"], 100000)
        binding, positions, initial = result["frames"]["Status"]
        self.assertEqual(positions, {"Reading": 0, "Flag": 4})
        self.assertEqual(initial, b"\x13")
        self.assertEqual(binding.publisher, "Responder")
        cluster = result["cluster"]
        cluster.publish("Responder", 0x10, initial)
        slot = result["schedules"]["Main"][0]
        delivery = cluster.run_slot("Controller", slot.profile.frame_id, slot.duration_ns)
        self.assertEqual(delivery.result.status, SlotStatus.RECEIVED)
        self.assertEqual(delivery.result.payload, initial)
        self.assertEqual(delivery.subscribers, ("Controller",))
        self.assertEqual(result["physical_verification"], "NOT RUN")

    def test_reject_loss_and_ambiguity(self):
        for old, new in [
            (b"Flag, 4", b"Flag, 3"),
            (b"Reading: 4, 3", b"Reading: 4, 16"),
            (b"Status: 0x10", b"Status: 0x11"),
            (b"Status: 0x10, Responder", b"Status: 0x10, Controller"),
            (b"Status delay 5 ms", b"Status delay 1 ms"),
            (b"Setpoint delay 5 ms;", b""),
            (b"LIN_speed = 19.2", b"LIN_speed = 25"),
            (b"Flag, 4;", b""),
            (b"Reading, 0", b"Unknown, 0"),
            (b"Schedule_tables", b"Event_triggered_frames"),
        ]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                load(LDF.replace(old, new))
        with self.assertRaises(ValueError):
            load(LDF + b"Node_attributes {}")
        with self.assertRaises(ValueError):
            import_ldf(LDF, expected_sha256="0"*64)

    def test_comments(self):
        self.assertEqual(load(b"/* fixture */\n" + LDF)["controller"], "Controller")

if __name__ == "__main__":
    unittest.main()
