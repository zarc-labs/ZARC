# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from engineering.simulation.studio_provider_inputs import (
    dbc_database, decode_dbc, recorded_can_observations, graph_dbc_observations)
from engineering.simulation.studio_communication import summarize_routes
from engineering.simulation.studio_virtual_graph import PAYLOAD

DBC = b'''VERSION ""
BU_: Fixture Observer
BO_ 801 Graph: 8 Fixture
 SG_ sequence : 7|16@0+ (1,0) [0|65535] "" Observer
 SG_ connection_id : 23|16@0+ (1,0) [0|65535] "" Observer
 SG_ value : 39|32@0- (1,0) [-2147483648|2147483647] "" Observer
'''


class StudioRecordedCanTests(unittest.TestCase):
    def test_graph_motorola_and_capture_decode(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "fixture.dbc"
            path.write_bytes(DBC)
            pin = hashlib.sha256(DBC).hexdigest()
            messages = dbc_database(path, pin)
            payload = PAYLOAD.pack(2, 4, -123)
            expected = {"sequence": 2, "connection_id": 4, "value": -123}
            self.assertEqual(decode_dbc(messages, 801, payload), expected)
            capture = {"schema": "zarc.recorded-can/1", "database_sha256": pin,
                       "clock": "fixture-local", "records": [
                           {"timestamp_ns": 10, "protocol": "canfd", "identifier": 801,
                            "payload_hex": payload.hex()}]}
            trace = Path(root) / "capture.json"
            raw = json.dumps(capture).encode()
            trace.write_bytes(raw)
            result = recorded_can_observations(trace, hashlib.sha256(raw).hexdigest(), messages, pin)
            self.assertEqual(result["observations"][0]["signals"], expected)
            self.assertEqual(result["wire_execution_here"], "NOT RUN")
            row = {"actual_transport": "LINUX_VCAN_FD", "payload_hex": payload.hex(),
                   "route": "a-b", "network": "front", "hop": 0,
                   "source": "a", "destination": "b", "signal": "speed"}
            self.assertEqual(graph_dbc_observations([row], messages)[0]["value"], -123)
            with self.assertRaises(ValueError):
                graph_dbc_observations([dict(row, actual_transport="NOT OBSERVED")], messages)
            with self.assertRaises(ValueError):
                recorded_can_observations(trace, "0"*64, messages, pin)
            capture["records"].append(dict(capture["records"][0], timestamp_ns=9))
            raw = json.dumps(capture).encode()
            trace.write_bytes(raw)
            with self.assertRaises(ValueError):
                recorded_can_observations(trace, hashlib.sha256(raw).hexdigest(), messages, pin)

    def test_host_timing_scope(self):
        rows = [{"route": "a-b", "network": "front", "actual_transport": "LINUX_VCAN_FD",
                 "host_elapsed_ns": n} for n in range(1, 21)]
        result, = summarize_routes(rows)
        self.assertEqual(result["p95_ns"], 19)
        self.assertEqual(result["physical_timing"], "NOT ASSERTED")
        result, = summarize_routes([{"route": "a-b", "network": "front", "actual_transport": "NOT OBSERVED"}])
        self.assertIsNone(result["minimum_ns"])
        self.assertEqual(result["timed_count"], 0)

    def test_dbc_byte_order_flag_mapping(self):
        # Golden vectors locking the Vector DBC text byte-order flag end-to-end:
        # @1 = Intel/little-endian, @0 = Motorola/big-endian. Regression guard
        # against MD-D1-01's inverted "adjacent finding" (it claimed @1 was
        # Motorola); see estate-waves/ag4-adjudication.md. Inverting the parser
        # flag would break this test and wp06-graph.dbc's @0 big-endian decode.
        order_dbc = (b'VERSION ""\n'
                     b'BU_: Fixture Observer\n'
                     b'BO_ 900 OrderMsg: 8 Fixture\n'
                     b' SG_ intel_le : 0|16@1+ (1,0) [0|65535] "" Observer\n'
                     b' SG_ motorola_be : 23|16@0+ (1,0) [0|65535] "" Observer\n')
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "order.dbc"
            path.write_bytes(order_dbc)
            messages = dbc_database(path, hashlib.sha256(order_dbc).hexdigest())
            signals = messages[900]["signals"]
            # The disputed flag -> byte-order mapping itself.
            self.assertTrue(signals["intel_le"]["little_endian"])       # @1 -> Intel
            self.assertFalse(signals["motorola_be"]["little_endian"])   # @0 -> Motorola
            # Parse -> layout over a crafted payload with distinct byte orders.
            values = decode_dbc(messages, 900, bytes([0x78, 0x56, 0x12, 0x34, 0, 0, 0, 0]))
            self.assertEqual(values["intel_le"], 0x5678)     # bytes 0-1 little-endian
            self.assertEqual(values["motorola_be"], 0x1234)  # bytes 2-3 big-endian
            # A flipped interpretation would yield the byte-swapped values.
            self.assertNotEqual(values["intel_le"], 0x7856)
            self.assertNotEqual(values["motorola_be"], 0x3412)

if __name__ == "__main__":
    unittest.main()
