# SPDX-License-Identifier: MIT
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

@unittest.skipUnless(shutil.which("bash") and shutil.which("sha256sum") and shutil.which("diff"), "POSIX tools required")
class DependencyHostLockTests(unittest.TestCase):
    def test_inventory_identity_and_drift(self):
        script = Path(__file__).resolve().parents[1] / "tools/verify_host_package_lock.sh"
        with TemporaryDirectory() as tmp:
            expected, observed = Path(tmp) / "expected", Path(tmp) / "observed"
            expected.write_bytes(b"demo\t1\tamd64\tinstalled\n")
            observed.write_bytes(expected.read_bytes())
            digest = sha256(expected.read_bytes()).hexdigest()
            def check(value):
                return subprocess.run(["bash", str(script), str(expected), value, str(observed)], capture_output=True).returncode
            self.assertEqual(check(digest), 0)
            self.assertNotEqual(check("0" * 64), 0)
            observed.write_bytes(b"demo\t2\tamd64\tinstalled\n")
            self.assertNotEqual(check(digest), 0)
