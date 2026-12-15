"""Exercise bounded platform admission, refusal and local report entry points."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

from engineering.platform import oci_layout as oci
from engineering.platform.arxml_inventory import inspect_arxml
from engineering.platform.coordinated_update import CoordinatedUpdate, UpdateNode
from engineering.platform.interoperability import Binding, FieldMapping, FixtureAdapter
from engineering.platform.mobility_formats import inspect_charging_status, inspect_position
from engineering.platform.platform_inventory import inspect_inventory
from engineering.platform.supply_chain_statement import inspect_statement
from engineering.platform.update_review import VirtualUpdate, review_image
from engineering.platform.virtual_mobility import ChargingFixture, evaluate_model, mobility_observation
from engineering.platform.vhal_observation import AOSP_TAG, inspect_observation
from engineering.platform.signed_update_review import verify_signed_update


def encoded(data):
    return json.dumps(data).encode()


def rmc(body):
    checksum = 0
    for char in body:
        checksum ^= ord(char)
    return f"${body}*{checksum:02X}"


class PlatformAdmissionRegression(unittest.TestCase):
    def test_layout_metadata_and_local_file_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "blobs/sha256").mkdir(parents=True)
            def blob(data, media):
                raw = encoded(data)
                digest = hashlib.sha256(raw).hexdigest()
                (root / "blobs/sha256" / digest).write_bytes(raw)
                return {"mediaType": media, "size": len(raw), "digest": "sha256:" + digest}
            config = blob({"architecture": "arm64", "os": "linux"}, oci.CONFIG)
            manifest = {"schemaVersion": 2, "config": config, "layers": []}
            entry = blob(manifest, oci.MANIFEST)
            (root / "oci-layout").write_bytes(encoded({"imageLayoutVersion": "1.0.0"}))
            index = root / "index.json"
            def write(entries, version=2):
                index.write_bytes(encoded({"schemaVersion": version, "manifests": entries}))
            write([entry, entry])
            self.assertEqual(oci.inspect_layout(root)["verified_blob_count"], 2)
            write([entry, dict(entry, size=entry["size"] + 1)])
            with self.assertRaisesRegex(ValueError, "inconsistent"):
                oci.inspect_layout(root)
            for entries, version in (([], 2), ([entry], True), ([dict(entry, digest="sha1:0")], 2), ([dict(entry, size=-1)], 2)):
                write(entries, version)
                with self.assertRaises(ValueError):
                    oci.inspect_layout(root)
            for altered in (dict(manifest, schemaVersion=1), dict(manifest, layers=None), dict(manifest, config=blob({"architecture": "", "os": "linux"}, oci.CONFIG))):
                write([blob(altered, oci.MANIFEST)])
                with self.assertRaises(ValueError):
                    oci.inspect_layout(root)
            write([entry])
            with patch.object(oci, "MAX_ITEMS", 1), self.assertRaisesRegex(ValueError, "budget"):
                oci.inspect_layout(root)
            (root / "oci-layout").write_bytes(encoded({"imageLayoutVersion": "2.0.0"}))
            with self.assertRaisesRegex(ValueError, "layout version"):
                oci.inspect_layout(root)
            for name in ("../outside", "missing"):
                with self.assertRaises(ValueError):
                    oci.read_local(root, name)
            with patch.object(oci, "MAX_BYTES", 2), self.assertRaisesRegex(ValueError, "limit"):
                oci.read_local(root, "index.json")
        for raw in (b"[]", b'{"x":NaN}', b"\xff"):
            with self.assertRaises(ValueError):
                oci.json_object(raw)

    def test_cli_report_and_dashboard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "blobs/sha256").mkdir(parents=True)
            def blob(data, media):
                raw = encoded(data)
                digest = hashlib.sha256(raw).hexdigest()
                (root / "blobs/sha256" / digest).write_bytes(raw)
                return {"mediaType": media, "size": len(raw), "digest": "sha256:" + digest}
            config = blob({"architecture": "arm64", "os": "linux"}, oci.CONFIG)
            entry = blob({"schemaVersion": 2, "config": config, "layers": []}, oci.MANIFEST)
            (root / "oci-layout").write_bytes(encoded({"imageLayoutVersion": "1.0.0"}))
            (root / "index.json").write_bytes(encoded({"schemaVersion": 2, "manifests": [entry]}))
            inventory = root / "inventory.json"
            inventory.write_bytes(encoded({"spdxVersion": "SPDX-2.3", "packages": [{"SPDXID": "SPDXRef-A", "name": "<local>", "versionInfo": "1"}]}))
            charging, position = root / "charging.json", root / "position.txt"
            charging.write_bytes(encoded([2, "id", "StatusNotification", {"connectorId": 1, "errorCode": "NoError", "status": "Available"}]))
            position.write_text(rmc("GPRMC,123519,A,4807.038,S,01131.000,W,022.4,084.4,230394,003.1,W"))
            for module, name, extra in (("platform_report", "platform-report", []), ("platform_dashboard", "platform-dashboard", ["--charging", str(charging), "--position", str(position)])):
                out = root / name
                args = [module, "--oci", str(root), "--inventory", str(inventory), "--output", str(out)] + extra
                with patch("sys.argv", args):
                    # Execute the real module entry point without launching a separate process.
                    runpy.run_module("engineering.platform." + module, run_name="__main__")
                result = json.loads((out / (name + ".json")).read_text())
                self.assertEqual(result["acceptance"], "NOT RUN")
                self.assertIn("&lt;local&gt;", (out / (name + ".html")).read_text())
                with patch("sys.argv", args), self.assertRaises(FileExistsError):
                    runpy.run_module("engineering.platform." + module, run_name="__main__")

    def test_arxml_refusals(self):
        start = '<AUTOSAR xmlns="http://autosar.org/schema/r4.0">'
        end = '</AUTOSAR>'
        pkg = '<AR-PACKAGE><SHORT-NAME>A</SHORT-NAME>'
        for raw in (b"", (start + end).encode(), (start + '<AR-PACKAGES><UNIT/></AR-PACKAGES>' + end).encode(),
                    (start + '<AR-PACKAGES><AR-PACKAGE><SHORT-NAME>0bad</SHORT-NAME></AR-PACKAGE></AR-PACKAGES>' + end).encode(),
                    (start + '<AR-PACKAGES>' + pkg + '<ELEMENTS><X xmlns="other"/></ELEMENTS></AR-PACKAGE></AR-PACKAGES>' + end).encode(),
                    (start + ('<AR-PACKAGES>' + pkg) * 17 + '</AR-PACKAGE></AR-PACKAGES>' * 17 + end).encode(),
                    (start + '<X/>' * 8193 + end).encode()):
            with self.assertRaises(ValueError):
                inspect_arxml(raw)

    def test_inventory_and_statement_refusals(self):
        for raw in (None, encoded({"spdxVersion": "SPDX-2.3", "packages": None}), encoded({"spdxVersion": "SPDX-2.3", "packages": [1]}), encoded({"spdxVersion": "SPDX-2.3", "packages": [{"name": "A"}]}), encoded({"spdxVersion": "SPDX-2.3", "packages": [{"SPDXID": "A", "name": "B", "versionInfo": 1}]})):
            with self.assertRaises(ValueError):
                inspect_inventory(raw)
        base = {"_type": "https://in-toto.io/Statement/v1", "predicateType": "https://slsa.dev/provenance/v1", "predicate": {"buildDefinition": {"buildType": "test"}, "runDetails": {"builder": {"id": "test"}}}, "subject": [{"name": "item", "digest": {"sha256": hashlib.sha256(b"a").hexdigest()}}]}
        def inspect(raw, subjects, builder="test"):
            return inspect_statement(raw, subjects, expected_builder=builder, expected_build_type="test")
        for raw, subjects, builder in ((None, {"item": b"a"}, "test"), (encoded(base), {}, "test"), (encoded(base), {"item": "a"}, "test"), (encoded({}), {"item": b"a"}, "test"), (encoded(dict(base, predicate=None)), {"item": b"a"}, "test"), (encoded(dict(base, predicate={})), {"item": b"a"}, "test"), (encoded(base), {"item": b"a"}, ""), (encoded(dict(base, subject=[])), {"item": b"a"}, "test"), (encoded(dict(base, subject=[None])), {"item": b"a"}, "test")):
            with self.assertRaises(ValueError):
                inspect(raw, subjects, builder)
        with patch("engineering.platform.supply_chain_statement.MAX_BYTES", 1024), self.assertRaisesRegex(ValueError, "budget"):
            inspect(encoded(base), {"a": b"a" * 600, "b": b"b" * 600})

    def test_binding_and_update_refusals(self):
        field = FieldMapping("speed", "Speed", "m/s")
        for args in (("unknown", "1", "c", "a", (field,)), ("SOAFEE", "", "c", "a", (field,)), ("SOAFEE", "1", "c", "a", ()), ("SOAFEE", "1", "c", "a", (None,)), ("SOAFEE", "1", "c", "a", (FieldMapping("", "Speed", "m/s"),))):
            with self.assertRaises(ValueError):
                Binding(*args)
        with self.assertRaises(ValueError):
            FixtureAdapter(None)
        adapter = FixtureAdapter(Binding("SOAFEE", "1", "c", "a", (field,)))
        adapter.connect(version="1", configuration="c", authority="a")
        for records in ([], {"": {}}, {"speed": {}}, {"speed": {"value": 2**63, "unit": "m/s", "quality": "valid"}}):
            with self.assertRaises(ValueError):
                adapter.import_observation(records, authority="a", timestamp_ns=1)
        image = b"local"
        digest = hashlib.sha256(image).hexdigest()
        decl = {"sha256": digest, "target": "a", "revision": 2}
        for payload, declaration, approved in ((b"", decl, digest), (image, {}, digest), (image, decl, "invalid")):
            with self.assertRaises(ValueError):
                review_image(payload, declaration, approved, "a", 1)
        for target, rev in (("", 1), ("a", True)):
            with self.assertRaises(ValueError):
                VirtualUpdate(target, rev)
        model = VirtualUpdate("a", 1)
        with self.assertRaises(ValueError):
            model.interrupt()
        model.stage(image, decl, digest)
        with self.assertRaises(ValueError):
            model.stage(image, decl, digest)
        for declaration, signature, key in ((b"", b"x" * 64, b"x" * 32), (b"{}", b"x", b"x" * 32), (b"{}", b"x" * 64, b"x")):
            with self.assertRaises(ValueError):
                verify_signed_update(image, declaration, signature, key, target="a", current_revision=1)

    def test_coordinated_admission_and_event_budget(self):
        a, b = UpdateNode("a", 1, 2), UpdateNode("b", 1, 2, ("a",))
        valid = {("a", "b"): frozenset({(1, 1), (2, 1), (2, 2)})}
        for nodes, order, compatibility in (((), (), {}), ((UpdateNode("a", True, 2),), ("a",), {}), ((a,), ["a"], {}), ((a, b), ("a", "b"), {}), ((a, b), ("a", "b"), {("a", "b"): set()}), ((a, b), ("a", "b"), {("a", "b"): frozenset({(True, 1)})})):
            with self.assertRaises(ValueError):
                CoordinatedUpdate(nodes, order, compatibility)
        model = CoordinatedUpdate((a, b), ("a", "b"), valid)
        with self.assertRaises(ValueError):
            model.resume()
        with self.assertRaises(ValueError):
            model.advance("a", available=1, healthy=True)
        for _ in range(256):
            model.advance("a", available=False, healthy=True)
            model.resume()
        with self.assertRaisesRegex(ValueError, "budget"):
            model.advance("a", available=True, healthy=True)
        self.assertEqual(model.observe()["versions"], {"a": 1, "b": 1})

    def test_mobility_and_inference_admission(self):
        payload = {"connectorId": 1, "errorCode": "NoError", "status": "Available"}
        for raw in (b"", b"\xff", b"[]", encoded([2, "", "StatusNotification", payload]), encoded([2, "id", "StatusNotification", {}]), encoded([2, "id", "StatusNotification", dict(payload, errorCode="unknown")]), encoded([2, "id", "StatusNotification", dict(payload, timestamp="unknown")])):
            with self.assertRaises(ValueError):
                inspect_charging_status(raw)
        body = "GPRMC,123519,A,4807.038,N,01131.000,E,0,0,230394,003.1,W"
        for sentence in (None, "invalid", rmc("X,1"), rmc(body.replace("123519", "bad")), rmc(body + ",X"), rmc(body.replace(",N,", ",Q,"))):
            with self.assertRaises(ValueError):
                inspect_position(sentence)
        fixture = ChargingFixture(100, 100, 10)
        fixture.connect()
        with self.assertRaises(ValueError):
            fixture.connect()
        with self.assertRaises(ValueError):
            fixture.start()
        observation = {"time_ms": 1, "latitude_e7": None, "longitude_e7": None, "accuracy_mm": None, "medium": "BLE", "available": False}
        for record in ({}, dict(observation, medium="unknown"), dict(observation, available=1)):
            with self.assertRaises(ValueError):
                mobility_observation(record)
        model = {"version": "1", "weights": [1], "bias": 0}
        for m, samples in (({}, []), (dict(model, version=""), []), (dict(model, weights=[]), []), (model, []), (model, [None]), (model, [{"input": [], "expected": 0}])):
            with self.assertRaises(ValueError):
                evaluate_model(m, samples)
        with self.assertRaises(ValueError):
            inspect_observation({}, release=AOSP_TAG)

if __name__ == "__main__":
    unittest.main()
