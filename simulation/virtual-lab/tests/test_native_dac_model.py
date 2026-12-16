"""Host-only checks of the scoped Renode DAC register script."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from types import SimpleNamespace
import unittest

MODEL = Path(__file__).resolve().parents[2] / "renode/peripherals/dac-extension.repl"


class DACModel(unittest.TestCase):
    def setUp(self):
        text = MODEL.read_text(encoding="utf-8")
        self.script = compile(text.split("'''", 2)[1], str(MODEL), "exec")
        self.state = {"self": SimpleNamespace(WarningLog=lambda *_: None)}
        self.call(init=True)

    def call(self, offset=0, value=0, write=False, init=False):
        request = SimpleNamespace(Offset=offset, Value=value, IsWrite=write, IsInit=init)
        self.state["request"] = request
        exec(self.script, self.state)
        return request.Value

    def test_driver_writes_and_readonly_output(self):
        self.call(0x3C, 0x2, True)
        self.assertEqual(self.call(0x3C), 2)
        self.call(0x00, 1, True)
        for value in (0, 2048, 4095):
            self.call(0x08, value, True)
            self.assertEqual(self.call(0x2C), value)
        self.call(0x2C, 0, True)
        self.assertEqual(self.call(0x2C), 4095)

    def test_disabled_triggered_and_reset(self):
        self.call(0x08, 123, True)
        self.assertEqual(self.call(0x2C), 0)
        self.call(0x00, 5, True)
        self.call(0x08, 200, True)
        self.assertEqual(self.call(0x2C), 0)
        self.call(0x00, 1, True)
        self.call(0x08, 0x1FFF, True)
        self.assertEqual(self.call(0x2C), 4095)
        self.call(init=True)
        self.assertEqual(self.call(0x2C), 0)
        self.assertEqual(self.call(0x00), 0)


if __name__ == "__main__":
    unittest.main()
