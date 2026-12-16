"""Synthetic report-boundary regressions; no native evidence or acceptance claims."""
# SPDX-License-Identifier: Apache-2.0
from contextlib import contextmanager, redirect_stderr
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from engineering.local_exchange.serialization import sha256_file, sha256_object, write_json
from engineering.simulation import cross_provider as cross, ecu_resources as resources, ecu_coverage as coverage
from engineering.simulation.provider import ROLES, VARIANTS

COMMIT = "a" * 40


def uart():
    lines = [f"ZARC-QEMU {v} {i} {b} {d if b else 0}"
             for v, d in enumerate(VARIANTS.values()) for i, b in enumerate((0, 1, 0))]
    return ("boot message\n" + "\n".join(lines + ["ZARC-QEMU STACK UNUSED 128", "ZARC-QEMU DONE"]) + "\n").encode()


def image():
    ident = b"\x7fELF\x01\x01\x01" + bytes(9)
    header = resources.HEADER.pack(ident, 2, 40, 1, 0, resources.HEADER.size, 0, 0,
                                   resources.HEADER.size, resources.PROGRAM.size, 1, 0, 0, 0)
    return (header + resources.PROGRAM.pack(1, 256, 0x20000000, 0x08000000,
                                            32, 64, 6, 1)).ljust(512, b"\0")


@contextmanager
def cwd(root):
    previous = Path.cwd()
    os.chdir(root)
    try:
        yield
    finally:
        os.chdir(previous)


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, text=True, stderr=subprocess.PIPE).strip()


def clean_checkout(root):
    git(root, "init", "-q")
    (root / "tracked.txt").write_text("revision\n", encoding="utf-8")
    git(root, "add", "tracked.txt")
    git(root, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
        "-c", "commit.gpgsign=false", "commit", "-qm", "fixture")
    return git(root, "rev-parse", "HEAD")


def invoke(module, *args):
    with patch.object(sys, "argv", [module.__name__, *map(str, args)]):
        return module.main()


def refused(case, module, *args, message):
    stderr = io.StringIO()
    with redirect_stderr(stderr), case.assertRaises(SystemExit) as failure:
        invoke(module, *args)
    case.assertEqual(failure.exception.code, 2)
    case.assertIn(message, stderr.getvalue())


class CrossProviderReportBoundaryTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bundle = self.root / "vehicle"
        self.bundle.mkdir()
        self.manifest = self.bundle / "manifest.json"
        self.capture = self.root / "uart.txt"
        self.capture.write_bytes(uart())
        self.record = self.root / "record.json"
        observations = cross.qemu_observations(self.capture.read_bytes())
        self.data = {"provenance": {v: {"source_commit": COMMIT} for v in VARIANTS},
                     "provider_observations": {v: {run: {"nodes": {"body": {"events": [
                         dict(row, device_uptime_ms=100 + i) for i, row in enumerate(rows)]}}}
                         for run in ("first", "second")} for v, rows in observations.items()}}
        self.metadata = {"schema": "zarc.qemu-logical-capture/1", "source_commit": COMMIT,
                         "uart_sha256": sha256_file(self.capture), "elf_sha256": "b" * 64}
        write_json(self.manifest, self.data)
        write_json(self.record, self.metadata)

    def report(self, expected=None, record_digest=None):
        return cross.make_report(self.bundle, expected or sha256_file(self.manifest),
                                 self.capture, self.record, record_digest or sha256_file(self.record))

    def test_pinned_report_and_cli(self):
        output = self.root / "report.json"
        with patch.object(cross, "verify") as verify:
            report = self.report()
            self.assertEqual(report["source_commit"], COMMIT)
            self.assertEqual(report["acceptance"], "NOT RUN")
            self.assertEqual(report["exact_timing"], "NOT ASSERTED")
            self.assertTrue(all(v["logical_state"] == "MATCH" for v in report["comparisons"].values()))
            self.assertEqual(report["qemu_uart_sha256"], sha256_file(self.capture))
            verify.assert_called_once_with(self.bundle, sha256_file(self.manifest))
            args = ("--bundle", self.bundle, "--expected-digest", sha256_file(self.manifest),
                    "--qemu-uart", self.capture, "--qemu-record", self.record,
                    "--expected-record-digest", sha256_file(self.record), "--output", output)
            invoke(cross, *args)
            self.assertEqual(json.loads(output.read_text()), report)
            with self.assertRaises(FileExistsError):
                invoke(cross, *args)

    def test_invalid_provenance_and_capture_refused(self):
        with patch.object(cross, "verify") as verify:
            for pin, message in [("bad", "invalid expected record digest"), ("0" * 64, "provenance digest mismatch")]:
                with self.subTest(pin=pin), self.assertRaisesRegex(ValueError, message):
                    self.report(record_digest=pin)
            for field, invalid in [("schema", "wrong"), ("source_commit", "not-a-commit"),
                                   ("uart_sha256", "bad"), ("elf_sha256", "bad")]:
                write_json(self.record, dict(self.metadata, **{field: invalid}))
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, "invalid QEMU provenance"):
                    self.report()
            write_json(self.record, self.metadata)
            self.capture.write_bytes(b"changed capture")
            with self.assertRaisesRegex(ValueError, "capture digest mismatch"):
                self.report()
            verify.assert_not_called()

    def test_changed_manifest_and_source_revision_refused(self):
        with patch.object(cross, "verify"):
            with self.assertRaisesRegex(ValueError, "manifest changed"):
                self.report(expected="0" * 64)
            self.data["provenance"]["revised"]["source_commit"] = "c" * 40
            write_json(self.manifest, self.data)
            with self.assertRaisesRegex(ValueError, "source revisions differ"):
                self.report()
        with patch.object(cross, "verify", side_effect=ValueError("upstream verification refused")):
            with self.assertRaisesRegex(ValueError, "upstream verification refused"):
                self.report()

    def test_bounded_input_and_marker_refusal(self):
        missing = self.root / "missing"
        with self.assertRaisesRegex(ValueError, "invalid input file"):
            cross.read_bounded(missing)
        with patch.object(cross, "MAX_BYTES", 4):
            with self.assertRaisesRegex(ValueError, "size limit"):
                cross.read_bounded(self.capture)
            with self.assertRaisesRegex(ValueError, "oversized QEMU capture"):
                cross.qemu_observations(uart())
        with self.assertRaisesRegex(ValueError, "stack marker ordering"):
            cross.qemu_observations(b"ZARC-QEMU STACK UNUSED 1\n" + uart())
        with self.assertRaisesRegex(ValueError, "duty outside bounds"):
            cross.qemu_observations(uart().replace(b"0 1 1 50", b"0 1 1 101"))
        with self.assertRaisesRegex(ValueError, "variant inventory mismatch"):
            cross.compare_logical({}, cross.qemu_observations(uart()))


class ResourceReportBoundaryTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bundle = self.root / "vehicle"
        self.bundle.mkdir()
        self.manifest = self.bundle / "manifest.json"
        self.raw = image()
        self.pin = hashlib.sha256(self.raw).hexdigest()
        self.data = {"provenance": {v: {"source_commit": COMMIT,
                                       "elfs": {role: self.pin for role in ROLES}} for v in VARIANTS}}
        for variant in VARIANTS:
            folder = self.bundle / variant / "elfs"
            folder.mkdir(parents=True)
            for role in ROLES:
                (folder / f"{role}.elf").write_bytes(self.raw)
        write_json(self.manifest, self.data)

    def measure(self, expected=None, commit=COMMIT):
        return resources.measure_bundle(self.bundle, expected or sha256_file(self.manifest), commit)

    def test_all_images_measured_and_pinned(self):
        with patch("engineering.simulation.verification_package.verify") as verify:
            report = self.measure()
            self.assertEqual(verify.call_count, 2)
            self.assertEqual(report["record_sha256"], sha256_object(report["record"]))
            self.assertEqual(report["record"]["acceptance"], "NOT RUN")
            rows = report["record"]["rows"]
            self.assertEqual(len(rows), len(ROLES) * len(VARIANTS))
            self.assertEqual({(r["variant"], r["ecu_role"]) for r in rows},
                             {(v, r) for v in VARIANTS for r in ROLES})
            self.assertTrue(all(r["elf_sha256"] == self.pin and r["unique_virtual_load_memory_bytes"] == 64 for r in rows))

    def test_revision_role_pin_and_manifest_refusal(self):
        with patch("engineering.simulation.verification_package.verify"):
            with self.assertRaisesRegex(ValueError, "source or role inventory mismatch"):
                self.measure(commit="c" * 40)
            changed = copy.deepcopy(self.data)
            del changed["provenance"]["baseline"]["elfs"][ROLES[0]]
            write_json(self.manifest, changed)
            with self.assertRaisesRegex(ValueError, "source or role inventory mismatch"):
                self.measure()
            write_json(self.manifest, self.data)
            with self.assertRaisesRegex(ValueError, "manifest changed"):
                self.measure(expected="0" * 64)
            path = self.bundle / "baseline" / "elfs" / f"{ROLES[0]}.elf"
            path.write_bytes(self.raw[:-1] + b"x")
            with self.assertRaisesRegex(ValueError, "image differs"):
                self.measure()
            path.unlink()
            with self.assertRaisesRegex(ValueError, "image unavailable"):
                self.measure()

    def test_cli_build_report_and_refuse_dirty_or_existing_output(self):
        with cwd(self.root), patch("engineering.simulation.verification_package.verify"):
            commit = clean_checkout(self.root)
            for record in self.data["provenance"].values():
                record["source_commit"] = commit
            write_json(self.manifest, self.data)
            output = self.root / "build" / "resources.json"
            args = ("--bundle", self.bundle, "--expected-digest", sha256_file(self.manifest))
            self.assertEqual(invoke(resources, *args, "--output", output), 0)
            self.assertEqual(json.loads(output.read_text())["record"]["source_commit"], commit)
            refused(self, resources, *args, "--output", output, message="new build record")
            refused(self, resources, *args, "--output", self.root / "elsewhere.json", message="new build record")
            (self.root / "tracked.txt").write_text("dirty\n")
            refused(self, resources, *args, "--output", self.root / "build" / "dirty.json", message="tracked checkout changes")
            self.assertFalse((self.root / "build" / "dirty.json").exists())

    def test_cli_refuses_changed_revision(self):
        with cwd(self.root):
            output = self.root / "build" / "changed.json"
            with patch.object(resources.subprocess, "check_output", side_effect=["", COMMIT, "c" * 40]), \
                    patch.object(resources, "measure_bundle", return_value={"record": {}}):
                refused(self, resources, "--bundle", self.bundle, "--expected-digest", "b" * 64,
                        "--output", output, message="checkout changed")
            self.assertFalse(output.exists())


class EcuCoverageCliBoundaryTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.commit = clean_checkout(self.root)
        catalog = {"schema": "zarc.fixture-ecu-coverage/1", "scenario": "DEMO-LIGHT-001",
                   "target": "fixture", "provider": "fixture", "firmware": "fixture", "model": "fixture",
                   "scope": "synthetic host test only", "capabilities": [
                       {"capability": f"cap-{i}", "roles": [ROLES[0]] if i == 0 else [],
                        "model_boundary": "fixture", "board_cases": [], "remaining": "not assessed"}
                       for i in range(24)]}
        scenario = {"id": "DEMO-LIGHT-001", "roles": list(ROLES), "variants": list(VARIANTS)}
        write_json(self.root / coverage.CATALOG, catalog)
        write_json(self.root / coverage.SCENARIO, scenario)

    def test_cli_build_report_and_input_refusals(self):
        with cwd(self.root):
            output = self.root / "build" / "matrix.json"
            self.assertEqual(invoke(coverage, "--output", output), 0)
            report = json.loads(output.read_text())
            self.assertEqual(report["record_sha256"], sha256_object(report["record"]))
            self.assertEqual(report["record"]["row_count"], 192)
            self.assertEqual(report["record"]["observed_fixture_rows"], 0)
            refused(self, coverage, "--output", output, message="new build record")
            refused(self, coverage, "--output", "outside.json", message="new build record")
            refused(self, coverage, "--output", "build/pair.json", "--bundle", "vehicle", message="supplied together")
            refused(self, coverage, "--output", "build/vehicle/inside.json", "--bundle", "build/vehicle",
                    "--expected-digest", "b" * 64, message="within evidence source")
            (self.root / "tracked.txt").write_text("dirty\n")
            refused(self, coverage, "--output", "build/dirty.json", message="checkout is not clean")
            self.assertFalse((self.root / "build" / "dirty.json").exists())

    def test_cli_rejects_upstream_failure_and_revision_change(self):
        with cwd(self.root), patch.object(coverage, "presentation", side_effect=ValueError("upstream refused")):
            refused(self, coverage, "--output", "build/refused.json", "--bundle", "vehicle",
                    "--expected-digest", "b" * 64, message="upstream refused")
        with cwd(self.root), patch.object(coverage.subprocess, "check_output", side_effect=["", self.commit, "", "c" * 40]):
            refused(self, coverage, "--output", "build/changed.json", message="checkout changed")
        self.assertFalse((self.root / "build" / "changed.json").exists())

if __name__ == "__main__":
    unittest.main()
