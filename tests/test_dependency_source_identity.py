# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

@unittest.skipUnless(shutil.which("bash") and shutil.which("git") and __import__("os").name != "nt", "Bash, Git and Unix required")
class DependencySourceIdentityTests(unittest.TestCase):
    def test_checkout_identity(self):
        script = Path(__file__).resolve().parents[1] / ".github/scripts/verify-dependency-source.sh"
        with TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", tmp], check=True)
            subprocess.run(["git", "-C", tmp, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "--allow-empty", "-qm", "test"], check=True)
            commit = subprocess.check_output(["git", "-C", tmp, "rev-parse", "HEAD"], text=True).strip()
            for expected, accepted in ((commit, True), ("0" * 40, False), ("main", False)):
                result = subprocess.run(["bash", str(script), tmp, expected], capture_output=True)
                self.assertEqual(result.returncode == 0, accepted)

if __name__ == "__main__":
    unittest.main()
