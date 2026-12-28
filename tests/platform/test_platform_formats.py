# SPDX-License-Identifier: Apache-2.0
import hashlib
import io
import tarfile
import json
from pathlib import Path
import tempfile
import unittest
from engineering.platform.oci_layout import CONFIG, MANIFEST, inspect_layout, select_image
from engineering.platform.platform_inventory import inspect_inventory
from engineering.platform.platform_report import build_report, render_report


def encoded(data):
    return json.dumps(data, sort_keys=True).encode()


def _host_allows_symlinks():
    # Windows refuses unprivileged symlink creation, which blocks building the
    # fixture rather than exercising the refusal. The guard stays inert where
    # link creation works, so the product check still runs on CI.
    with tempfile.TemporaryDirectory() as folder:
        probe = Path(folder) / "probe"
        probe.write_text("x")
        try:
            (Path(folder) / "link").symlink_to(probe)
        except (OSError, NotImplementedError):
            return False
    return True


HOST_ALLOWS_SYMLINKS = _host_allows_symlinks()


class PlatformFormatsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "blobs/sha256").mkdir(parents=True)
        (self.root / "oci-layout").write_bytes(encoded({"imageLayoutVersion": "1.0.0"}))
        config = self.blob(encoded({"architecture": "arm64", "os": "linux"}), CONFIG)
        layer = io.BytesIO()
        with tarfile.open(fileobj=layer, mode="w"):
            pass
        self.layer = self.blob(layer.getvalue(), "application/vnd.oci.image.layer.v1.tar")
        manifest = self.blob(encoded({"schemaVersion": 2, "config": config, "layers": [self.layer]}), MANIFEST)
        self.index = {"schemaVersion": 2, "manifests": [manifest]}
        self.write_index()

    def blob(self, raw, media_type):
        digest = hashlib.sha256(raw).hexdigest()
        (self.root / "blobs/sha256" / digest).write_bytes(raw)
        return {"digest": "sha256:" + digest, "size": len(raw), "mediaType": media_type}

    def write_index(self):
        (self.root / "index.json").write_bytes(encoded(self.index))

    def test_oci_integrity_and_scope(self):
        result = inspect_layout(self.root)
        self.assertEqual(result["verified_blob_count"], 3)
        self.assertEqual(result["images"][0]["architecture"], "arm64")
        self.assertEqual(result["runtime"], "NOT RUN")
        self.assertEqual(result, inspect_layout(self.root))

    def test_oci_exact_platform_selection(self):
        manifest = self.index["manifests"][0]
        manifest["platform"] = {"architecture": "arm64", "os": "linux", "variant": "v8"}
        self.write_index()
        options = {"architecture": "arm64", "os_name": "linux", "variant": "v8",
                   "expected_index_sha256": hashlib.sha256((self.root / "index.json").read_bytes()).hexdigest()}
        result = select_image(self.root, **options)
        self.assertEqual(result["image"]["manifest_digest"], manifest["digest"])
        self.assertEqual(result["runtime"], "NOT RUN")
        for replacement in ({"variant": None}, {"architecture": "amd64"},
                            {"expected_index_sha256": "0" * 64}):
            with self.assertRaises(ValueError):
                select_image(self.root, **{**options, **replacement})
        self.index["manifests"].append(manifest)
        self.write_index()
        options["expected_index_sha256"] = hashlib.sha256((self.root / "index.json").read_bytes()).hexdigest()
        with self.assertRaises(ValueError):
            select_image(self.root, **options)

    def test_oci_corruption_refused(self):
        (self.root / "blobs/sha256" / self.layer["digest"][7:]).write_bytes(b"corrupted!")
        with self.assertRaises(ValueError):
            inspect_layout(self.root)

    def test_oci_wrong_platform_refused(self):
        self.index["manifests"][0]["platform"] = {"architecture": "amd64", "os": "linux"}
        self.write_index()
        with self.assertRaises(ValueError):
            inspect_layout(self.root)

    def test_oci_invalid_descriptor_refused(self):
        self.index["manifests"][0]["mediaType"] = []
        self.write_index()
        with self.assertRaises(ValueError):
            inspect_layout(self.root)

    @unittest.skipUnless(HOST_ALLOWS_SYMLINKS, "host refuses unprivileged symlink creation")
    def test_oci_symlink_refused(self):
        path = self.root / "blobs/sha256" / self.layer["digest"][7:]
        target = self.root / "other"
        path.rename(target)
        path.symlink_to(target)
        with self.assertRaises(ValueError):
            inspect_layout(self.root)

    def test_inventory_formats(self):
        for data in ({"spdxVersion": "SPDX-2.3", "packages": [{"SPDXID": "SPDXRef-A", "name": "A"}]},
                     {"bomFormat": "CycloneDX", "specVersion": "1.6", "components": [{"bom-ref": "A", "name": "A"}]}):
            report = inspect_inventory(encoded(data))
            self.assertEqual(report["unversioned_count"], 1)
            self.assertEqual(report["schema_conformance"], "NOT RUN")

    def test_inventory_duplicate_and_unsupported_refusal(self):
        item = {"SPDXID": "SPDXRef-A", "name": "A"}
        for data in ({"spdxVersion": "SPDX-2.3", "packages": [item, item]}, {"spdxVersion": "SPDX-3.0"}):
            with self.assertRaises(ValueError):
                inspect_inventory(encoded(data))
        with self.assertRaises(ValueError):
            inspect_inventory(b'{"spdxVersion":"SPDX-2.3","spdxVersion":"SPDX-2.3"}')

    def test_report_escapes_external_content(self):
        path = self.root / "inventory.json"
        path.write_bytes(encoded({"spdxVersion": "SPDX-2.3", "packages": [{"SPDXID": "SPDXRef-A", "name": "<script>"}]}))
        result = build_report(self.root, path)
        html = render_report(result)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)
        self.assertEqual(result["native_platform_interoperability"], "NOT RUN")

if __name__ == "__main__":
    unittest.main()
