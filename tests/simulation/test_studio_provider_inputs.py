# SPDX-License-Identifier: MIT
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from engineering.simulation.studio_provider_inputs import dbc_database, decode_dbc, ldf_observations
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

if __name__ == "__main__":
    unittest.main()
