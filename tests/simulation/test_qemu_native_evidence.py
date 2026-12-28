# SPDX-License-Identifier: Apache-2.0
import sys
import hashlib
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from engineering.simulation.qemu_native_evidence import BOARDS, verify
from engineering.simulation.qemu_provider import ZEPHYR_COMMIT
from engineering.simulation.cross_provider import qemu_observations


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.elf = self.root / "build/zephyr/zephyr.elf"
        self.elf.parent.mkdir(parents=True)
        self.uart = self.root / "uart.txt"
        self.record = self.root / "qemu-provider.json"
        self.binary = self.root / "binary"
        self.binary.write_bytes(b"synthetic tool")
        raw = b"ZARC-QEMU 0 0 0 0\nZARC-QEMU 0 1 1 50\nZARC-QEMU 0 2 0 0\nZARC-QEMU 1 0 0 0\nZARC-QEMU 1 1 1 25\nZARC-QEMU 1 2 0 0\nZARC-QEMU STACK UNUSED 200\nZARC-QEMU DONE\n"
        self.uart.write_bytes(raw)
        self.commit = "a" * 40
        self.metadata = dict(schema="zarc.qemu-native-provider/1", source_commit=self.commit,
                             zephyr_commit=ZEPHYR_COMMIT, sdk_version="0.17.2", qemu_version="fixture",
                             qemu_sha256=digest(self.binary.read_bytes()), uart_sha256=digest(raw),
                             observations=qemu_observations(raw), native_result="PASS",
                             acceptance="NOT RUN", limitations=["synthetic test only"])
        self.target("qemu_cortex_m3")

    def target(self, board):
        provider, machine = BOARDS[board]
        header = bytearray(52)
        header[:7] = b"\x7fELF\x01\x01\x01"
        struct.pack_into("<HHI", header, 16, 2, machine, 1)
        struct.pack_into("<H", header, 40, 52)
        self.elf.write_bytes(header)
        self.metadata.update(board=board, provider=provider, elf_sha256=digest(header))

    def seal(self):
        raw = json.dumps(self.metadata).encode()
        self.record.write_bytes(raw)
        return digest(raw)

    def test_both_targets_and_binary(self):
        for board in BOARDS:
            self.target(board)
            result = verify(self.root, self.commit, self.seal(), self.binary)
            self.assertEqual(result["board"], board)
            self.assertEqual(result["binary_digest"], "MATCH")
            self.assertEqual(result["execution_authenticity"], "NOT ASSERTED")
            self.assertEqual(result["acceptance"], "NOT RUN")

    def test_resealed_unpinned_zephyr_refused(self):
        self.metadata["zephyr_commit"] = "b" * 40
        with self.assertRaisesRegex(ValueError, "identity or status"):
            verify(self.root, self.commit, self.seal())

    def test_external_identity(self):
        seal = self.seal()
        for commit, value in (("c" * 40, seal), (self.commit, "0" * 64)):
            with self.assertRaises(ValueError):
                verify(self.root, commit, value)

    def test_wrong_architecture_even_with_matching_hash(self):
        self.metadata.update(board="qemu_riscv32", provider="qemu-riscv32-native")
        with self.assertRaisesRegex(ValueError, "ELF target"):
            verify(self.root, self.commit, self.seal())

    def test_tampering(self):
        seal = self.seal()
        for path in (self.elf, self.uart, self.binary):
            original = path.read_bytes()
            path.write_bytes(original + b"!")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                verify(self.root, self.commit, seal, self.binary)
            path.write_bytes(original)

    def test_observation_type_and_status(self):
        self.metadata["observations"]["baseline"][0]["button"] = 0
        with self.assertRaisesRegex(ValueError, "observations differ"):
            verify(self.root, self.commit, self.seal())
        self.metadata["acceptance"] = "PASS"
        with self.assertRaisesRegex(ValueError, "identity or status"):
            verify(self.root, self.commit, self.seal())

    @unittest.skipIf(sys.platform == 'win32', 'symlink privilege required on Windows')
    def test_duplicate_keys_and_symlink(self):
        raw = b'{"board":"x","board":"y"}'
        self.record.write_bytes(raw)
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            verify(self.root, self.commit, digest(raw))
        seal = self.seal()
        other = self.root / "other"
        self.elf.rename(other)
        self.elf.symlink_to(other)
        with self.assertRaisesRegex(ValueError, "nonregular"):
            verify(self.root, self.commit, seal)


if __name__ == "__main__":
    unittest.main()
