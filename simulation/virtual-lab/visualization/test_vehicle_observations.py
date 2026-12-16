# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import tempfile
import unittest
from vehicle_observations import snapshot


class VehicleObservationTests(unittest.TestCase):
    def test_missing_and_partial(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"trace.jsonl"
            self.assertEqual(snapshot(path)["capture"],"MISSING")
            path.write_bytes(b'{"grant":1')
            self.assertEqual(snapshot(path)["capture"],"WAITING")
            path.write_bytes(b'{}\n')
            self.assertEqual(snapshot(path)["capture"],"INVALID_RECORD")

    def test_native_model_distinction(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"trace.jsonl"
            roles=("body","power","safety")
            row={"grant":1,"native_status":{role:[role,1,0,0,0,1] for role in roles},
                 "native_metrics":{role:{"role":role,"sequence":1,"uptime_ms":10,
                 "elapsed_cycles":5,"stack_free_bytes":100} for role in roles},
                 "model":{"scope":"MODEL_ONLY","logical_ms":100}}
            path.write_text(json.dumps(row)+"\n{")
            result=snapshot(path)
            self.assertEqual(result["capture"],"AVAILABLE")
            self.assertEqual(result["native_roles"]["body"]["scope"],"RETAINED_NATIVE_UART_RECORD")
            self.assertEqual(result["model"]["scope"],"MODEL_ONLY")
            self.assertEqual(result["full_virtual_acceptance"],"BLOCKED")


if __name__ == "__main__":
    unittest.main()
