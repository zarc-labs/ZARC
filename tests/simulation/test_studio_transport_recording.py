"""Direct admission tests for retained host and transport recording evidence.

The happy-path envelope is assembled from the module's own admitted reference
records (run_demo/build_demo digests and LocalRoutes hop algebra); no compiler
or provider execution is required.
"""
# SPDX-License-Identifier: MIT
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from engineering.simulation.reference_socket_campaign import LocalRoutes
from engineering.simulation.reference_twin import POSITIONS
from engineering.simulation.reference_topology import digest, fingerprint
from engineering.simulation.reference_vehicle_demo import build_demo, run_demo
from engineering.simulation.reference_topology import validate_reference_topology
from engineering.simulation.studio_transport_recording import (
    MAX_RECORDING, checked_recording, read_recording)

BINARY_SHA256 = "a" * 64


def host_run_envelope():
    """Assemble the admitted host-campaign record exactly as the checks pin it."""
    reference = run_demo()
    original = reference["record"]
    graph_record = original["graph_run"]["record"]
    frames = graph_record["frames"]
    topology, catalog, campaign, _, _ = build_demo()
    for profile in catalog["profiles"]:
        profile.update(provider="host-c-fixture", processor="unknown", os="host",
                       firmware_sha256=BINARY_SHA256)
    topology["id"] = "whole-vehicle-host-c-fixture"
    topology["catalog_sha256"] = fingerprint(catalog)
    campaign["topology_sha256"] = fingerprint(topology)
    configuration = validate_reference_topology(topology, catalog,
        expected_topology_sha256=fingerprint(topology),
        expected_catalog_sha256=fingerprint(catalog))
    host_record = {"graph_run": {"record": graph_record,
                                 "record_sha256": fingerprint(graph_record)},
                   "route_bindings": original["route_bindings"],
                   "reverse_authority": False, "conformance": "C0",
                   "native_execution": "NOT RUN", "wire_execution": "NOT RUN",
                   "physical_correlation": "NOT RUN", "acceptance": "NOT RUN",
                   "configuration": configuration,
                   "campaign_sha256": fingerprint(campaign),
                   "firmware_sha256_by_profile": dict.fromkeys(POSITIONS, BINARY_SHA256)}
    host_layer = {"record": host_record, "record_sha256": fingerprint(host_record)}
    campaign_record = {"schema": "zarc.reference-host-campaign/1",
                       "host_execution": "COMPLETED", "comparison": "MATCH",
                       "compared_frames": len(frames),
                       "executed_role_steps": len(frames) * len(POSITIONS),
                       "reference_sha256": reference["record_sha256"],
                       "host_graph": host_layer,
                       "target_emulator_execution": "NOT RUN", "wire_execution": "NOT RUN",
                       "physical_correlation": "NOT RUN", "acceptance": "NOT RUN",
                       "conformance": "C0", "host_machine": None,
                       "binary_sha256": BINARY_SHA256}
    host_run = {"record": campaign_record, "record_sha256": fingerprint(campaign_record)}
    return host_run, frames


def socket_delivery(frames):
    """Rebuild the admitted hop transcript from the retained frame inputs."""
    routes = LocalRoutes()
    records = []
    for sequence, frame in enumerate(frames):
        for link, route in routes.links.items():
            value = frame["inputs"][link[2]][link[3]]
            for hop, network in enumerate(route["networks"]):
                record = {"sequence": sequence, "connection": list(link),
                          "route": route["id"], "network": network, "hop": hop,
                          "value": value}
                raw = json.dumps(record, sort_keys=True,
                                 separators=(",", ":")).encode()
                records.append({**record, "datagram_sha256": sha256(raw).hexdigest()})
    return {"connection_deliveries": routes.steps * len(routes.links),
            "hop_deliveries": len(records), "records_sha256": fingerprint(records),
            "records": records}


def socket_envelope():
    host_run, frames = host_run_envelope()
    record = {"schema": "zarc.reference-socket-campaign/1", "host_run": host_run,
              "delivery": socket_delivery(frames),
              "transport": "AF_UNIX_LOCAL_DATAGRAM_SOCKETPAIR",
              "scope": "LOGICAL_ROUTE_HOP_DELIVERY", "target_execution": "NOT RUN",
              "wire_execution": "NOT RUN", "acceptance": "NOT RUN", "conformance": "C0"}
    return {"record": record, "record_sha256": fingerprint(record)}


def repinned(record):
    return {"record": record, "record_sha256": fingerprint(record)}


def frames_of(envelope):
    return envelope["record"]["host_run"]["record"]["host_graph"]["record"][
        "graph_run"]["record"]["frames"]


class CheckedRecordingTests(unittest.TestCase):
    def test_admitted_socket_campaign_recording(self):
        """Admission is proved against independent re-derivations, not against the input.

        This test used to be echo-shaped: `echo == envelope`, `host_sha ==
        envelope[...]["record_sha256"]`, `frames == frames_of(envelope)` and
        `delivery["records_sha256"] == fingerprint(envelope[...]["records"])` all compared a
        value `checked_recording` returned with the same field of the envelope it was handed,
        so they held for any checker that simply parroted its argument -- including one that
        verified nothing. Every expected value below is recomputed instead, from the reference
        generators (`run_demo`, `build_demo`), from the route algebra (`socket_delivery` over
        the reference frames) or from the repository's own `fingerprint`.
        """
        envelope = socket_envelope()
        pin = envelope["record_sha256"]
        frames, topology, host_sha, echo, delivery, virtual = checked_recording(envelope, pin)
        reference = run_demo()["record"]["graph_run"]["record"]
        # The returned pins are digests of the bytes they name, not copied fields.
        self.assertEqual(pin, fingerprint(envelope["record"]))
        self.assertEqual(host_sha, fingerprint(envelope["record"]["host_run"]["record"]))
        # The admitted frames are the independently regenerated reference campaign frames,
        # one per route-algebra step -- not merely the envelope's own nested list.
        self.assertEqual(frames, reference["frames"])
        self.assertEqual(len(frames), LocalRoutes().steps)
        # The topology the checker hands back is the one the admitted host campaign binds:
        # re-pinning a freshly built campaign to it reproduces the campaign digest the
        # envelope carries, so the topology cannot be swapped without breaking that pin.
        campaign = build_demo()[2]
        campaign["topology_sha256"] = fingerprint(topology)
        self.assertEqual(fingerprint(campaign), envelope["record"]["host_run"]["record"]
                         ["host_graph"]["record"]["campaign_sha256"])
        self.assertEqual(topology["id"], "whole-vehicle-host-c-fixture")
        self.assertTrue(digest(topology["catalog_sha256"]))
        self.assertEqual(set(POSITIONS), {e["id"] for e in topology["ecus"]})
        # Delivery is the reduced summary verify_delivery derives from the route algebra over
        # those frames; the full transcript is deliberately not returned.
        expected = socket_delivery(reference["frames"])
        self.assertEqual(set(delivery), {"connection_deliveries", "hop_deliveries",
                                         "records_sha256"})
        self.assertEqual(delivery, {key: expected[key] for key in delivery})
        self.assertNotIn("records", delivery)
        # Retained alongside the re-derivation: the summary is also internally consistent
        # with the transcript the envelope itself carries.
        self.assertEqual(delivery["records_sha256"],
                         fingerprint(envelope["record"]["delivery"]["records"]))
        self.assertEqual(delivery["hop_deliveries"], expected["hop_deliveries"])
        # Admission keeps the record's non-executed claims and its own identity; it can
        # neither promote the record nor mutate the caller's envelope in place.
        self.assertFalse(virtual)
        self.assertEqual(echo, envelope)
        self.assertEqual(echo["record"], envelope["record"])
        self.assertIsNot(echo["record"], envelope["record"])
        self.assertEqual(echo["record"]["schema"], "zarc.reference-socket-campaign/1")
        self.assertEqual(echo["record"]["scope"], "LOGICAL_ROUTE_HOP_DELIVERY")
        self.assertEqual([echo["record"][key] for key in
                          ("target_execution", "wire_execution", "acceptance")],
                         ["NOT RUN", "NOT RUN", "NOT RUN"])
        self.assertEqual(echo["record"]["conformance"], "C0")
        # The decisive half of "admitted": the digest gates are not the admission. A
        # transcript that is internally well-pinned -- the record digest and the envelope
        # digest both recomputed, so every structural check passes -- but records a hop the
        # retained frames never observed must be refused by the delivery reconciliation.
        # An echo-only checker that returns its argument cannot satisfy this assertion, and
        # test_tampered_record_or_wrong_pin_is_refused does not cover it either: those
        # tampers leave the envelope digest stale, so they trip the pin and never reach the
        # semantic check.
        dishonest = json.loads(json.dumps(envelope["record"]))
        dishonest["delivery"]["records"][0]["value"] += 1
        dishonest["delivery"]["records_sha256"] = fingerprint(
            dishonest["delivery"]["records"])
        with self.assertRaisesRegex(ValueError, "delivery transcript does not match"):
            checked_recording(repinned(dishonest), fingerprint(dishonest))

    def test_tampered_record_or_wrong_pin_is_refused(self):
        envelope = socket_envelope()
        tampered = json.loads(json.dumps(envelope))
        tampered["record"]["delivery"]["hop_deliveries"] += 1
        with self.assertRaisesRegex(ValueError, "recording envelope or external pin mismatch"):
            checked_recording(tampered, envelope["record_sha256"])
        with self.assertRaisesRegex(ValueError, "recording envelope or external pin mismatch"):
            checked_recording(envelope, "b" * 64)
        with self.assertRaisesRegex(ValueError, "recording envelope or external pin mismatch"):
            checked_recording(envelope, envelope["record_sha256"].upper())
        with self.assertRaisesRegex(ValueError, "recording envelope or external pin mismatch"):
            checked_recording([envelope], envelope["record_sha256"])
        with self.assertRaisesRegex(ValueError, "recording envelope or external pin mismatch"):
            checked_recording(dict(envelope, extra=1), envelope["record_sha256"])
        with self.assertRaisesRegex(ValueError, "recording envelope or external pin mismatch"):
            checked_recording({"record": [], "record_sha256": "c" * 64}, "c" * 64)

    def test_unsupported_schema_is_refused(self):
        record = dict(socket_envelope()["record"], schema="zarc.other/1")
        with self.assertRaisesRegex(ValueError, "unsupported transport recording schema"):
            checked_recording(repinned(record), fingerprint(record))

    def test_host_campaign_schema_delegates_to_frame_verification(self):
        envelope = socket_envelope()
        record = dict(envelope["record"], schema="zarc.reference-host-campaign/1")
        del record["scope"]
        with patch("engineering.simulation.studio_transport_recording.checked_frames",
                   return_value=(["frame"], {"topology": True})) as checked:
            frames, topology, pin, transport, delivery, virtual = checked_recording(
                repinned(record), fingerprint(record))
        checked.assert_called_once_with(repinned(record), fingerprint(record))
        self.assertEqual((frames, topology, pin, transport, delivery, virtual),
                         (["frame"], {"topology": True}, fingerprint(record), None, None, False))

    def test_retained_transport_scope_mismatches(self):
        base = socket_envelope()["record"]
        variants = [("wrong transport", dict(base, transport="AF_UNIX_LOCAL_STREAM_SOCKET")),
                    ("conformance", dict(base, conformance="C1")),
                    ("target execution", dict(base, target_execution="RUN")),
                    ("wire execution", dict(base, wire_execution="RUN")),
                    ("acceptance", dict(base, acceptance="PASS")),
                    ("scope", dict(base, scope="PHYSICAL_ROUTE")),
                    ("missing scope", {k: v for k, v in base.items() if k != "scope"}),
                    ("null host run", dict(base, host_run=None)),
                    ("list host run", dict(base, host_run=[1]))]
        for label, record in variants:
            with self.subTest(variant=label):
                with self.assertRaisesRegex(ValueError,
                                            "retained transport evidence scope mismatch"):
                    checked_recording(repinned(record), fingerprint(record))

    def test_virtual_graph_schema_omits_scope_but_pins_its_transport(self):
        record = {k: v for k, v in socket_envelope()["record"].items() if k != "scope"}
        record["schema"] = "zarc.virtual-graph/1"
        record["transport"] = "AF_UNIX_LOCAL_DATAGRAM_SOCKETPAIR"
        with self.assertRaisesRegex(ValueError, "retained transport evidence scope mismatch"):
            checked_recording(repinned(record), fingerprint(record))
        record["transport"] = "DEDICATED_VCAN_FD_AND_LOOPBACK_IP"
        with self.assertRaisesRegex(ValueError, "virtual graph transcript mismatch"):
            checked_recording(repinned(record), fingerprint(record))


class ReadRecordingTests(unittest.TestCase):
    def test_admitted_file_round_trip(self):
        envelope = socket_envelope()
        with TemporaryDirectory() as temp:
            path = Path(temp) / "recording.json"
            path.write_bytes(json.dumps(envelope).encode("utf-8"))
            frames, topology, host_sha, echo, delivery, virtual = read_recording(
                path, envelope["record_sha256"])
            self.assertEqual(echo, envelope)
            self.assertEqual(frames, frames_of(envelope))
            self.assertFalse(virtual)
            self.assertEqual(topology["id"], "whole-vehicle-host-c-fixture")

    def test_missing_empty_oversized_and_symlinked_files_are_refused(self):
        envelope = socket_envelope()
        raw = json.dumps(envelope).encode("utf-8")
        with TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaisesRegex(ValueError, "recording unavailable or oversized"):
                read_recording(root / "missing.json", envelope["record_sha256"])
            empty = root / "empty.json"
            empty.write_bytes(b"")
            with self.assertRaisesRegex(ValueError, "recording unavailable or oversized"):
                read_recording(empty, envelope["record_sha256"])
            oversized = root / "oversized.json"
            oversized.write_bytes(raw + b" " * (MAX_RECORDING - len(raw) + 1))
            self.assertGreater(oversized.stat().st_size, MAX_RECORDING)
            with self.assertRaisesRegex(ValueError, "recording unavailable or oversized"):
                read_recording(oversized, envelope["record_sha256"])
            link = root / "link.json"
            try:
                link.symlink_to(root / "empty.json")
            except (OSError, NotImplementedError):
                pass
            else:
                with self.assertRaisesRegex(ValueError, "recording unavailable or oversized"):
                    read_recording(link, envelope["record_sha256"])

    def test_duplicate_recording_keys_are_refused(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "duplicate.json"
            path.write_text('{"record": {}, "record": {}, "record_sha256": "' + "a" * 64 + '"}',
                            encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate recording key"):
                read_recording(path, "a" * 64)


if __name__ == "__main__":
    unittest.main()