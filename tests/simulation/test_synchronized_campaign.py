# SPDX-License-Identifier: Apache-2.0
import sys
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from engineering.simulation.synchronized_campaign import verify, digest
from engineering.simulation.synchronized_data import STEP_NS, GRANTS


class CampaignTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.commit = "a" * 40
        self.manifest = dict(schema="zarc.synchronized-replay-campaign/1", source_commit=self.commit,
                             toolchain_sha256="b" * 64, runs=[])
        self.elf = bytearray(52)
        self.elf[:7] = b"\x7fELF\x01\x01\x01"
        struct.pack_into("<HHI", self.elf, 16, 2, 40, 1)
        struct.pack_into("<H", self.elf, 40, 52)
        self.add("run-a", 1, 0)
        self.add("run-b", 2, 0)

    def add(self, name, offset, grant):
        folder = self.root / name
        folder.mkdir(exist_ok=True)
        trace = [f"ZARC-DATA GRANT {i} {i*STEP_NS} {(i+1)*STEP_NS} {i*STEP_NS}" for i in range(GRANTS)]
        sent = grant * STEP_NS
        trace += [f"ZARC-DATA REQUEST {sent+offset} {sent} {sent+STEP_NS} 321 12345678",
                  f"ZARC-DATA RESPONSE {sent+STEP_NS} {sent+2*STEP_NS} 322 34567800", "ZARC-DATA EXCHANGE PASS"]
        record = {"id": name}
        for key, filename, raw in (("trace_sha256", "trace.txt", "\n".join(trace).encode()),
                                    ("uart_sha256", "uart.txt", b"ZARC-SILKIT ECHO MATCHED\n"),
                                    ("elf_sha256", "firmware.elf", bytes(self.elf))):
            (folder / filename).write_bytes(raw)
            record[key] = digest(raw)
        self.manifest["runs"] = [r for r in self.manifest["runs"] if r["id"] != name] + [record]

    def seal(self):
        raw = json.dumps(self.manifest).encode()
        (self.root / "manifest.json").write_bytes(raw)
        return digest(raw)

    def check(self):
        return verify(self.root, self.commit, self.seal())

    def test_logical_replay_and_timestamp_variation(self):
        result = self.check()
        self.assertEqual(result["logical_replay"], "MATCH")
        self.assertEqual(result["native_request_timestamp_span_ns"], 1)
        self.assertEqual(result["exact_observed_request_timestamp"], "DIFFERENT")
        self.assertEqual(len(result["timeline"]["grants"]), GRANTS)
        self.assertFalse(result["reverse_authority"])
        self.assertEqual(result["distinct_execution_authenticity"], "NOT ASSERTED")
        self.add("run-b", 1, 0)
        self.assertEqual(self.check()["exact_observed_request_timestamp"], "MATCH")

    def test_logical_drift(self):
        self.add("run-b", 2, 1)
        with self.assertRaisesRegex(ValueError, "logical grant"):
            self.check()

    def test_firmware_drift(self):
        self.elf.append(1)
        self.add("run-b", 2, 0)
        with self.assertRaisesRegex(ValueError, "firmware differs"):
            self.check()

    def test_tampering_and_source(self):
        seal = self.seal()
        with self.assertRaisesRegex(ValueError, "campaign identity"):
            verify(self.root, "c" * 40, seal)
        with self.assertRaisesRegex(ValueError, "manifest digest"):
            verify(self.root, self.commit, "0" * 64)
        for filename in ("trace.txt", "uart.txt", "firmware.elf"):
            path = self.root / "run-b" / filename
            raw = path.read_bytes()
            path.write_bytes(raw + b"!")
            with self.assertRaisesRegex(ValueError, "artifact digest"):
                verify(self.root, self.commit, seal)
            path.write_bytes(raw)

    def test_invalid_native_trace_even_if_resealed(self):
        path = self.root / "run-b/trace.txt"
        raw = path.read_bytes().replace(b"12345678", b"ffffffff")
        path.write_bytes(raw)
        self.manifest["runs"][1]["trace_sha256"] = digest(raw)
        with self.assertRaisesRegex(ValueError, "native request identity"):
            self.check()

    def test_duplicate_and_extra_artifacts(self):
        self.manifest["runs"].append(self.manifest["runs"][0])
        with self.assertRaisesRegex(ValueError, "duplicate run"):
            self.check()
        self.manifest["runs"].pop()
        (self.root / "run-a/extra").touch()
        with self.assertRaisesRegex(ValueError, "unexpected run artifact"):
            self.check()

    @unittest.skipIf(sys.platform == 'win32', 'symlink privilege required on Windows')
    def test_reject_symlink_and_wrong_architecture(self):
        path = self.root / "run-b/firmware.elf"
        path.unlink()
        path.symlink_to(self.root / "run-a/firmware.elf")
        with self.assertRaisesRegex(ValueError, "invalid test evidence file"):
            self.check()
        path.unlink()
        struct.pack_into("<H", self.elf, 18, 243)
        self.add("run-b", 2, 0)
        with self.assertRaisesRegex(ValueError, "ARM ELF32"):
            self.check()


if __name__ == "__main__":
    unittest.main()
