# SPDX-License-Identifier: MIT
import json
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from engineering.simulation import lockstep_native_campaign as campaign


class CampaignTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.renode = self.root / "renode"
        self.renode.mkdir()
        self.registry = self.root / "silkit" / "registry"
        self.output = self.root / "output"
        self.script(self.registry, "import time\ntime.sleep(120)\n")
        self.script(self.renode / "renode", "raise SystemExit(0)\n")
        self.script(self.source / campaign.BRIDGE, "raise SystemExit(0)\n")
        elf = bytearray(52)
        elf[:7] = b"\x7fELF\x01\x01\x01"
        struct.pack_into("<HHI", elf, 16, 2, 40, 1)
        struct.pack_into("<H", elf, 40, 52)
        self.write(self.source / campaign.IMAGE, elf)
        self.write(self.source / campaign.SUITE, b"synthetic suite")
        self.write(self.source / "simulation/renode/nucleo_h743zi.repl", b"board")
        self.write(self.renode / "platforms/cpus/stm32h743.repl", b"cpu")
        self.write(self.renode / "platforms/cpus/stm32h7.repl", b"common")
        self.worker()
        self.git("init", "-q")
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture")
        self.commit = self.git("rev-parse", "HEAD").strip()
        self.args = (self.source, self.commit, self.renode, self.registry, self.output)

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.source, text=True)

    def write(self, path, raw):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)

    def script(self, path, source):
        self.write(path, (f"#!{sys.executable}\n" + source).encode())
        path.chmod(0o700)

    def worker(self, status="PASS", corrupt=False):
        # Actual host process with a synthetic fixture; never a simulator test.
        text = f'''import sys
from pathlib import Path
out = Path(sys.argv[sys.argv.index("--variable") + 1].split(":", 1)[1])
step = 50000000
lines = [f"ZARC-DATA GRANT {{i}} {{i*step}} {{(i+1)*step}} {{i*step}}" for i in range(10)]
lines += ["ZARC-DATA REQUEST 1 0 50000000 321 12345678", "ZARC-DATA RESPONSE 50000000 100000000 322 34567800", "ZARC-DATA EXCHANGE PASS"]
(out / "data-grants.txt").write_text("\\n".join(lines))
(out / "data-native.uart").write_text({('bad' if corrupt else 'ZARC-SILKIT ECHO MATCHED')!r})
Path("robot_output.xml").write_text('<robot><suite><test name="{campaign.CASE}"><status status="{status}"/></test><status status="{status}"/></suite></robot>')
'''
        self.script(self.renode / "renode-test", text)

    def execute(self):
        # Only the actual host's namespace admission and startup delay are
        # bypassed; subprocess creation, Git checks, parser and artifacts are real.
        with patch.object(campaign, "require_loopback"), patch.object(campaign.time, "sleep"):
            return campaign.run(*self.args)

    def test_real_host_process_and_replay(self):
        report = self.execute()
        self.assertEqual(report["replay"]["logical_replay"], "MATCH")
        self.assertEqual(len(report["robot_results"]), 2)
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(json.loads((self.output / "campaign.json").read_text()), report)
        for name in ("run-01", "run-02"):
            self.assertTrue((self.output / name / "robot_output.xml").is_file())
            self.assertTrue((self.output / name / "registry.log").is_file())
            self.assertTrue((self.output / "evidence" / name / "firmware.elf").is_file())

    def test_failed_native_report_retains_logs_without_completion(self):
        self.worker(status="FAIL")
        with self.assertRaisesRegex(ValueError, "Robot test did not pass"):
            self.execute()
        self.assertTrue((self.output / "run-01/robot_output.xml").is_file())
        self.assertFalse((self.output / "campaign.json").exists())

    def test_capture_oracle_rejects_resealed_invalid_data(self):
        self.worker(corrupt=True)
        with self.assertRaisesRegex(ValueError, "native ECU did not verify"):
            self.execute()
        self.assertFalse((self.output / "campaign.json").exists())

    def test_source_drift_refused(self):
        (self.source / campaign.SUITE).write_text("changed")
        with self.assertRaisesRegex(ValueError, "tracked source is not clean"):
            self.execute()
        self.assertFalse(self.output.exists())

    def test_namespace_refusal(self):
        extra = json.dumps([{"ifname": "lo", "flags": ["LOOPBACK", "UP"]}, {"ifname": "eth0"}])
        with patch.object(campaign, "command", return_value=extra):
            with self.assertRaisesRegex(ValueError, "isolated namespace"):
                campaign.require_loopback(self.source)
        loopback = json.dumps([{"ifname": "lo", "flags": ["LOOPBACK", "UP"]}])
        with patch.object(campaign, "command", side_effect=[loopback, "default via 192.0.2.1"]):
            with self.assertRaisesRegex(ValueError, "route table"):
                campaign.require_loopback(self.source)
        with patch.object(campaign, "command", side_effect=[loopback, "", ""]):
            campaign.require_loopback(self.source)

    def test_invalid_bounds_and_missing_executable(self):
        with self.assertRaisesRegex(ValueError, "two to four"):
            campaign.run(*self.args, repeats=True)
        self.registry.unlink()
        with self.assertRaisesRegex(ValueError, "executable unavailable"):
            self.execute()
        self.assertFalse(self.output.exists())

    def test_selected_identity_drift_after_first_run(self):
        original = campaign.execute
        def changed(*args):
            result = original(*args)
            (self.renode / "platforms/cpus/stm32h7.repl").write_text("changed")
            return result
        with patch.object(campaign, "execute", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "artifact changed"):
                self.execute()
        self.assertFalse((self.output / "campaign.json").exists())


if __name__ == "__main__":
    unittest.main()
