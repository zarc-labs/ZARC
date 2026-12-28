# SPDX-License-Identifier: Apache-2.0
import hashlib
from pathlib import Path
import tempfile
import unittest

from engineering.simulation.studio_provider_inputs import dbc_database, decode_dbc
from engineering.simulation.studio_virtual_graph import VirtualGraphRoutes, verify_virtual_graph, PAYLOAD
from engineering.simulation.reference_vehicle_demo import run_demo
from engineering.simulation.reference_topology import fingerprint


class ProviderInputsTests(unittest.TestCase):
    def test_selected_dbc(self):
        raw = b'VERSION ""\nBU_: A B\nBO_ 42 Sample: 1 A\n SG_ Reading : 0|8@1+ (1,0) [0|255] "" B\n'
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "fixture.dbc"
            path.write_bytes(raw)
            db = dbc_database(path, hashlib.sha256(raw).hexdigest())
            self.assertEqual(decode_dbc(db, 42, b"\x05"), {"Reading": 5})
            with self.assertRaises(ValueError):
                decode_dbc(db, 42, b"")
            with self.assertRaises(ValueError):
                dbc_database(path, "0"*64)

    def test_virtual_transcript_refuses_resealed_wrong_payload(self):
        routes = VirtualGraphRoutes()
        frames = run_demo()["record"]["graph_run"]["record"]["frames"]
        records = []
        for i, frame in enumerate(frames):
            for link, route in routes.links.items():
                value = frame["inputs"][link[2]][link[3]]
                for hop, network in enumerate(route["networks"]):
                    records.append({"sequence": i, "connection": list(link), "route": route["id"],
                                    "network": network, "hop": hop, "value": value,
                                    "payload_hex": PAYLOAD.pack(i, routes.ids[link], value).hex(),
                                    "transport": "LINUX_VCAN_FD" if routes.protocols[network] == "canfd"
                                    else "IPV4_LOOPBACK_UDP_NOT_ETHERNET_WIRE",
                                    "host_elapsed_ns": 1})
        report = {"connection_deliveries": routes.steps * len(routes.links),
                  "hop_deliveries": len(records), "records_sha256": fingerprint(records), "records": records}
        self.assertEqual(verify_virtual_graph(report, frames)["hop_deliveries"], len(records))
        original = bytes.fromhex(records[0]["payload_hex"])
        changed = original[:-1] + bytes([original[-1] ^ 1])
        self.assertNotEqual(changed, original)
        records[0]["payload_hex"] = changed.hex()
        report["records_sha256"] = fingerprint(records)
        with self.assertRaises(ValueError):
            verify_virtual_graph(report, frames)

class DbcOfflineInteroperability(unittest.TestCase):
    def test_independent_big_endian_graph_payload(self):
        import struct
        from engineering.simulation.studio_provider_inputs import encode_dbc
        source = b'VERSION ""\nBU_: Fixture Observer\nBO_ 801 Graph: 8 Fixture\n SG_ sequence : 7|16@0+ (1,0) [0|65535] "" Observer\n SG_ connection_id : 23|16@0+ (1,0) [0|65535] "" Observer\n SG_ value : 39|32@0- (1,0) [-2147483648|2147483647] "" Observer\n'
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "fixture.dbc"
            path.write_bytes(source)
            database = dbc_database(path, hashlib.sha256(source).hexdigest())
            for value in (-2147483648, -1, 0, 2147483647):
                fields = dict(sequence=65535, connection_id=17, value=value)
                raw = struct.pack("!HHi", 65535, 17, value)
                self.assertEqual(encode_dbc(database, 801, fields), raw)
                self.assertEqual(decode_dbc(database, 801, raw), fields)
            with self.assertRaises(ValueError):
                encode_dbc(database, 801, dict(sequence=1, connection_id=2, value=True))
            with self.assertRaises(ValueError):
                encode_dbc(database, 801, dict(sequence=1, connection_id=2))


if __name__ == "__main__":
    unittest.main()
