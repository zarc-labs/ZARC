# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from engineering.simulation import qemu_native_campaign as campaign
from engineering.simulation.qemu_native_evidence import BOARDS
from engineering.simulation.qemu_provider import ZEPHYR_COMMIT
from engineering.simulation.cross_provider import qemu_observations


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class CampaignTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        source, workspace, sdk = (self.root / p for p in ("source", "workspace", "sdk"))
        source.mkdir(); (workspace / ".west").mkdir(parents=True); sdk.mkdir()
        self.binaries = {board: self.root / board for board in BOARDS}
        for board, path in self.binaries.items():
            path.write_bytes(board.encode()); path.chmod(0o700)
        self.output = self.root / "out"
        self.args = (source, "a" * 40, workspace, sdk, self.binaries, self.output)
        self.calls = []

    def fixture(self, **args):
        # Dispatch is mocked, but the original independent artifact verifier and
        # capture oracle run on the actual files. Never counts as native execution.
        board, folder = args["board"], args["output"]
        self.calls.append(board)
        provider, machine = BOARDS[board]
        elf = bytearray(52)
        elf[:7] = b"\x7fELF\x01\x01\x01"
        struct.pack_into("<HHI", elf, 16, 2, machine, 1)
        struct.pack_into("<H", elf, 40, 52)
        elf.extend(str(len(self.calls)).encode())
        raw = b"ZARC-QEMU 0 0 0 0\nZARC-QEMU 0 1 1 50\nZARC-QEMU 0 2 0 0\nZARC-QEMU 1 0 0 0\nZARC-QEMU 1 1 1 25\nZARC-QEMU 1 2 0 0\nZARC-QEMU STACK UNUSED 200\nZARC-QEMU DONE\n"
        image = folder / "build/zephyr/zephyr.elf"
        image.parent.mkdir(parents=True)
        image.write_bytes(elf)
        (folder / "uart.txt").write_bytes(raw)
        record = dict(schema="zarc.qemu-native-provider/1", source_commit=args["source_commit"],
                      zephyr_commit=ZEPHYR_COMMIT, sdk_version="0.17.2", qemu_version="synthetic",
                      qemu_sha256=digest(args["binary"].read_bytes()), elf_sha256=digest(elf),
                      uart_sha256=digest(raw), board=board, provider=provider,
                      observations=qemu_observations(raw), native_result="PASS", acceptance="NOT RUN",
                      limitations=["synthetic unit test only"])
        (folder / "qemu-provider.json").write_text(json.dumps(record))
        return record

    def execute(self, side_effect=None):
        with patch.object(campaign.shutil, "which", return_value="west"), \
             patch.object(campaign, "execute_run", side_effect=side_effect or self.fixture):
            return campaign.run(*self.args)

    def test_both_targets_repeated_and_evidence_retained(self):
        result = self.execute()
        self.assertEqual(self.calls, ["qemu_cortex_m3"] * 2 + ["qemu_riscv32"] * 2)
        self.assertEqual(len(result["runs"]), 4)
        self.assertEqual(result["logical_comparison"], "MATCH")
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertFalse(any(result["elf_byte_identity_by_target"].values()))
        self.assertEqual(json.loads((self.output / "campaign.json").read_text()), result)
        for record in result["runs"]:
            self.assertEqual(digest((self.output / record["id"] / "qemu-provider.json").read_bytes()),
                             record["record_sha256"])

    def test_preflight_invalid_repeat_missing_binary_and_existing_output(self):
        with self.assertRaisesRegex(ValueError, "repeats"):
            campaign.run(*self.args, repeats=True)
        self.binaries["qemu_riscv32"].unlink()
        with self.assertRaisesRegex(ValueError, "executable unavailable"):
            campaign.run(*self.args)
        self.assertFalse(self.output.exists())
        self.output.mkdir()
        with self.assertRaisesRegex(ValueError, "output must be new"):
            campaign.run(*self.args)

    def test_missing_west_no_output(self):
        with patch.object(campaign.shutil, "which", return_value=None):
            with self.assertRaisesRegex(ValueError, "west executable"):
                campaign.run(*self.args)
        self.assertFalse(self.output.exists())

    def test_native_dispatch_failure_retains_first_run_without_report(self):
        def fail(**args):
            if self.calls:
                raise RuntimeError("native failed")
            return self.fixture(**args)
        with self.assertRaisesRegex(RuntimeError, "native failed"):
            self.execute(fail)
        self.assertTrue((self.output / "qemu_cortex_m3-01/qemu-provider.json").exists())
        self.assertFalse((self.output / "campaign.json").exists())

    def test_capture_tamper_refused(self):
        def tamper(**args):
            record = self.fixture(**args)
            (args["output"] / "uart.txt").write_bytes(b"not a capture")
            return record
        with self.assertRaisesRegex(ValueError, "UART digest mismatch"):
            self.execute(tamper)
        self.assertFalse((self.output / "campaign.json").exists())

    def test_toolchain_drift_refused(self):
        def drift(**args):
            record = self.fixture(**args)
            if len(self.calls) == 2:
                record["zephyr_commit"] = "c" * 40
                (args["output"] / "qemu-provider.json").write_text(json.dumps(record))
            return record
        with self.assertRaisesRegex(ValueError, "invalid record identity or status"):
            self.execute(drift)
        self.assertFalse((self.output / "campaign.json").exists())


if __name__ == "__main__":
    unittest.main()
