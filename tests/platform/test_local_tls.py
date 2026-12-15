# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import shutil
import ssl
import subprocess
import tempfile
import unittest
from engineering.platform.local_tls import verify_local_peer


@unittest.skipUnless(shutil.which("openssl"), "OpenSSL fixture generator unavailable")
class LocalTlsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        root = Path(cls.temp.name)
        cls.cert, cls.key = root / "cert.pem", root / "key.pem"
        cls.other = root / "other.pem"
        for cert, key in ((cls.cert, cls.key), (cls.other, root / "other-key.pem")):
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                            "-keyout", str(key), "-out", str(cert), "-days", "1",
                            "-subj", "/CN=fixture.local", "-addext", "subjectAltName=DNS:fixture.local"],
                           check=True, timeout=15, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def test_trusted_local_peer(self):
        result = verify_local_peer(self.cert, self.key, self.cert, "fixture.local")
        self.assertIn(result["protocol"], ("TLSv1.2", "TLSv1.3"))
        self.assertEqual(result["trust_and_hostname"], "PASS")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_wrong_name_refused(self):
        with self.assertRaises(ssl.SSLCertVerificationError):
            verify_local_peer(self.cert, self.key, self.cert, "other.local")

    def test_wrong_trust_refused(self):
        with self.assertRaises(ssl.SSLCertVerificationError):
            verify_local_peer(self.cert, self.key, self.other, "fixture.local")

if __name__ == "__main__":
    unittest.main()
