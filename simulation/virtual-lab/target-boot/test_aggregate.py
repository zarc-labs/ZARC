# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import tempfile
import unittest
from aggregate import probe, read_record
from run import ARTIFACTS, capture, digest


class AggregateTests(unittest.TestCase):
    def test_exact_probe_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifacts = root / "build/zephyr"
            artifacts.mkdir(parents=True)
            for name in ARTIFACTS:
                (artifacts / name).write_bytes(name.encode())
            uart = root / "uart.log"
            uart.write_text("ZARC-VHL BOOT PASS role=body codec=1 runtime=1 timer=1\n")
            hashes = capture(artifacts)
            result = {"ecu":"ECU-BODY-001", "role":"body", "board":"qemu_cortex_m3",
                      "source_commit":"a"*40, "status":"PASS_SCOPED",
                      "scope":"NATIVE_BOOT_PROBE", "load_contract":"DIRECT_ELF",
                      "build_artifact_sha256":hashes, "post_execution_artifact_sha256":hashes,
                      "uart_sha256":digest(uart), "qemu_sha256":"b"*64,
                      "compiler_sha256":"c"*64, "linker_sha256":"d"*64}
            record = root / "result.json"
            record.write_text(json.dumps(result))
            self.assertEqual(probe(root,"body","a"*40)["ecu"],"ECU-BODY-001")
            with self.assertRaises(ValueError):
                probe(root,"body","b"*40)
            (artifacts / "zephyr.elf").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                probe(root,"body","a"*40)

    def test_duplicate_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "record.json"
            path.write_text('{"status":"FAIL","status":"PASS"}')
            with self.assertRaises(ValueError):
                read_record(path)


if __name__ == "__main__":
    unittest.main()
