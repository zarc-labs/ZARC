# SPDX-License-Identifier: Apache-2.0
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from engineering.platform import xil_native


class XilNativeContractTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.model = Path(folder.name) / "model.tse"
        self.model.write_text("test fixture only")
        self.config = Path(folder.name) / "config.xml"
        self.config.write_text(f"<root><schematic_path>{self.model}</schematic_path><vhil_device>true</vhil_device><debug>false</debug></root>")

    def test_virtual_only(self):
        self.assertEqual(xil_native._virtual_config(self.config)[0], self.config.resolve())
        self.config.write_text(self.config.read_text().replace("true", "false"))
        with self.assertRaises(ValueError):
            xil_native._virtual_config(self.config)

    def test_read_and_cleanup(self):
        bench = Mock()
        port = bench.MAPortFactory.CreateMAPort.return_value
        port.IsReadable.return_value = True
        port.Read.return_value.__raw_implementation__ = Mock(Value=12.5)
        with patch.object(xil_native, "_load_testbench", return_value=bench):
            result = xil_native.read_virtual_model("mock", self.config, "probe", 12.5)
        self.assertEqual(result["value"], 12.5)
        port.StartSimulation.assert_called_once()
        port.StopSimulation.assert_called_once()
        port.Disconnect.assert_called_once()
        port.Dispose.assert_called_once()
        port.Write.assert_not_called()

    def test_mismatch_and_cleanup(self):
        bench = Mock()
        port = bench.MAPortFactory.CreateMAPort.return_value
        port.IsReadable.return_value = True
        port.Read.return_value.__raw_implementation__ = Mock(Value=3.0)
        with self.assertRaises(ValueError):
            xil_native._exercise(bench, self.config, "probe", 4.0, 0.01)
        port.StopSimulation.assert_called_once()
        port.Dispose.assert_called_once()


if __name__ == "__main__":
    unittest.main()
