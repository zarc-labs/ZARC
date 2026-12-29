# SPDX-License-Identifier: Apache-2.0
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from threading import Barrier


def _load_local(name):
    """Import the sibling module next to this test, resolved by absolute path.

    A bare ``from run import ...`` resolves through sys.path and the
    sys.modules cache, so under a repository-wide pytest collection it can
    pick up a different simulation directory's ``run.py`` (which defines no
    ARTIFACTS). Deriving the path from ``__file__`` keeps the import
    deterministic whether this file is run as a script, discovered by
    unittest, or collected from the repository root. See issue #1368.
    """
    path = Path(__file__).resolve().parent / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"_target_boot_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run = _load_local("run")
ARTIFACTS, capture, marker, run_roles, verify_identity = (
    run.ARTIFACTS, run.capture, run.marker, run.run_roles, run.verify_identity)


class BootEvidenceTests(unittest.TestCase):
    def test_vehicle_campaign_loads_canonical_model_profile(self):
        import vehicle_campaign
        canonical = vehicle_campaign.ROOT / "simulation/virtual-lab/models/vehicle-plant/p01-profile.json"
        with patch.object(vehicle_campaign, "read_json", wraps=vehicle_campaign.read_json) as read:
            profile = vehicle_campaign.load_vehicle_profile()
        read.assert_called_once_with(canonical)
        self.assertIsInstance(profile, vehicle_campaign.Profile)
        self.assertFalse(Path(vehicle_campaign.__file__).with_name("vehicle-profile.json").exists())

    def test_parallel_roles_preserve_order_and_distinct_directories(self):
        roles = ["body", "power", "safety"]
        barrier = Barrier(len(roles), timeout=5)

        def fake_role(root, workspace, sdk, destination, role, commit):
            barrier.wait()
            self.assertEqual(destination, Path("out") / role)
            self.assertEqual(commit, "fixture")
            return {"role": role, "status": "FAIL" if role == "power" else "PASS_SCOPED"}

        with patch.object(run, "run_role", side_effect=fake_role):
            results = run_roles(Path("repo"), Path("workspace"), Path("sdk"),
                                Path("out"), roles, "fixture", 3)
        self.assertEqual([item["role"] for item in results], roles)
        self.assertEqual(results[1]["status"], "FAIL")

    def test_exact_native_record(self):
        good = b"*** Booting Zephyr ***\r\nZARC-VHL BOOT PASS role=power codec=1 runtime=1 timer=1\r\n"
        self.assertTrue(marker("power", good))
        self.assertFalse(marker("body", good))
        self.assertFalse(marker("power", good + good))
        self.assertFalse(marker("power", good + b"ZARC-VHL BOOT FAIL role=power\n"))
        self.assertFalse(marker("power", b"ZARC-VHL BOOT PASS role=power codec=1 runtime=0 timer=1\n"))

    def test_immutable_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for name in ARTIFACTS:
                (directory / name).write_bytes(name.encode())
            original = capture(directory)
            verify_identity(original, directory)
            (directory / "zephyr.elf").write_bytes(b"replacement")
            with self.assertRaises(ValueError):
                verify_identity(original, directory)
            (directory / "zephyr.elf").unlink()
            with self.assertRaises(ValueError):
                capture(directory)

    def test_additional_binary_changes_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for name in ARTIFACTS:
                (directory / name).write_bytes(name.encode())
            original = capture(directory)
            (directory / "zephyr.bin").write_bytes(b"new")
            with self.assertRaises(ValueError):
                verify_identity(original, directory)


class BootExitStatusTests(unittest.TestCase):
    """A boot needs the record AND a clean target exit status, never the record alone.

    ``firmware/src/main.c`` prints ``ZARC-VHL BOOT PASS`` and only afterwards
    returns ``vhl_console_session()``, and ``firmware/src/session_uart.c`` has a
    path that returns 1 emitting no record at all. So the banner can describe a
    session that failed. These tests fake the child the same way the repository's
    other subprocess-driven tests do (``patch.object(<module>.subprocess, "Popen",
    ...)`` with a ``Mock`` process, see tests/simulation/test_p01_demo.py) and
    cover the defect shape directly: banner printed, non-zero exit.
    """
    BANNER = b"ZARC-VHL BOOT PASS role=body codec=1 runtime=1 timer=1\r\n"

    def probe(self, payload, status, target_stopped_itself, timeout=0.3):
        """Run the boot probe against a faked child.

        ``target_stopped_itself`` True models the image returning from ``main()``
        with ``status``; False models a session still running when the harness
        terminated it, where ``status`` is the signal this probe sent. ``os.killpg``
        is a POSIX-only call, so the driver's whole ``os`` reference is doubled here
        rather than the platform symbol. The short ``timeout`` bounds only the
        wait-for-a-record loop; it never changes which condition is asserted.
        """
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "uart.log"
            process = Mock(pid=4242, returncode=status)
            process.poll.return_value = status if target_stopped_itself else None

            def launch(command, **kwargs):
                kwargs["stdout"].write(payload)
                kwargs["stdout"].flush()
                return process

            with patch.object(run.subprocess, "Popen", side_effect=launch), \
                    patch.object(run, "os") as fake_os, \
                    patch.object(run.time, "sleep"):
                fake_os.killpg.side_effect = (
                    ProcessLookupError() if target_stopped_itself else None)
                return run.boot(["fake-qemu"], Path(tmp), log, "body", timeout), fake_os.killpg

    def test_banner_with_nonzero_target_exit_is_refused(self):
        """The exact defect: the banner is present and the target still failed."""
        with self.assertRaises(ValueError) as caught:
            self.probe(self.BANNER, 1, True)
        message = str(caught.exception)
        self.assertIn("status 1", message)
        self.assertNotIn("record not observed", message)
        evidence = caught.exception.boot_evidence
        self.assertTrue(evidence["boot_marker_observed"])
        self.assertEqual(evidence["boot_exit_status"], 1)
        self.assertEqual(evidence["boot_exit_producer"], "TARGET")

    def test_banner_with_clean_target_exit_passes(self):
        """Positive control: both conditions hold, so the run is accepted."""
        evidence, _ = self.probe(self.BANNER, 0, True)
        self.assertTrue(evidence["boot_marker_observed"])
        self.assertEqual(evidence["boot_exit_status"], 0)
        self.assertEqual(evidence["boot_exit_producer"], "TARGET")

    def test_clean_exit_without_banner_is_refused(self):
        """The other direction: a tidy stop is no substitute for the record."""
        with self.assertRaises(ValueError) as caught:
            self.probe(b"*** Booting Zephyr ***\r\n", 0, True)
        message = str(caught.exception)
        self.assertIn("expected unique native boot record not observed", message)
        self.assertNotIn("status", message)
        evidence = caught.exception.boot_evidence
        self.assertFalse(evidence["boot_marker_observed"])
        self.assertEqual(evidence["boot_exit_status"], 0)

    def test_missing_banner_and_nonzero_target_exit_names_both_conditions(self):
        with self.assertRaises(ValueError) as caught:
            self.probe(b"ZARC-VHL BOOT FAIL role=body\n", 3, True)
        message = str(caught.exception)
        self.assertIn("expected unique native boot record not observed", message)
        self.assertIn("status 3", message)
        self.assertFalse(caught.exception.boot_evidence["boot_marker_observed"])
        self.assertEqual(caught.exception.boot_evidence["boot_exit_status"], 3)
        self.assertEqual(caught.exception.boot_evidence["boot_exit_producer"], "TARGET")

    def test_status_from_our_own_termination_is_not_a_target_verdict(self):
        """The retained session is expected to be running when this probe stops it.

        Attributing our SIGTERM status to the target would refuse every healthy
        boot, so the harness-stopped case is recorded as such instead of read as a
        target exit. The record condition still has to hold on its own.
        """
        evidence, killpg = self.probe(self.BANNER, -15, False)
        self.assertTrue(evidence["boot_marker_observed"])
        self.assertIsNone(evidence["boot_exit_status"])
        self.assertEqual(evidence["boot_exit_producer"], "HARNESS")
        killpg.assert_called_once()
        with self.assertRaises(ValueError):
            self.probe(b"", -15, False)


if __name__ == "__main__":
    unittest.main()
