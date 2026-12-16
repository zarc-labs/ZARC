# SPDX-License-Identifier: Apache-2.0
import http.client
import shutil
import ssl
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from engineering.simulation.communication_ipc import decode_snapshot, fixture_bytes
from engineering.simulation.communication_rest import RESOURCE, https_fixture


class CommunicationRESTTests(unittest.TestCase):
    def setUp(self):
        if not shutil.which('openssl'):
            self.skipTest('fixture certificate tool unavailable')
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.cert = Path(directory.name) / 'cert.pem'
        self.key = Path(directory.name) / 'key.pem'
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                        '-days', '1', '-subj', '/CN=localhost', '-addext',
                        'subjectAltName=IP:127.0.0.1', '-keyout', str(self.key),
                        '-out', str(self.cert)], check=True, capture_output=True, timeout=10)
        self.context = ssl.create_default_context(cafile=str(self.cert))
        fixture = https_fixture(self.cert, self.key)
        self.server = fixture.__enter__()
        self.addCleanup(fixture.__exit__, None, None, None)
        self.port = self.server.server_port
        self.worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.worker.start()
        self.addCleanup(self.stop_server)

    def stop_server(self):
        self.server.shutdown()
        self.worker.join(5)

    def request(self, method, path, headers=None, context=None):
        connection = http.client.HTTPSConnection('127.0.0.1', self.port,
                                                 context=context or self.context, timeout=5)
        try:
            connection.request(method, path, headers=headers or {})
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def test_https_resource(self):
        status, headers, body = self.request('GET', RESOURCE)
        self.assertEqual(status, 200)
        self.assertEqual(body, fixture_bytes())
        self.assertTrue(decode_snapshot(body))
        self.assertEqual(headers['Cache-Control'], 'no-store')
        self.assertEqual(self.request('HEAD', RESOURCE)[2], b'')
        self.assertEqual(self.request('GET', '/unknown')[0], 404)
        self.assertEqual(self.request('GET', RESOURCE, {'Host': 'example.invalid'})[0], 400)
        for method in ('POST', 'PUT', 'PATCH', 'DELETE'):
            self.assertEqual(self.request(method, RESOURCE)[0], 405)

    def test_untrusted_certificate_refused(self):
        with self.assertRaises(ssl.SSLCertVerificationError):
            self.request('GET', RESOURCE, context=ssl.create_default_context())

    def test_independent_curl_peer(self):
        if not shutil.which('curl'):
            self.skipTest('independent curl peer unavailable')
        result = subprocess.run(['curl', '--fail', '--silent', '--show-error',
                                 '--noproxy', '*', '--cacert', str(self.cert),
                                 f'https://127.0.0.1:{self.port}{RESOURCE}'],
                                check=True, capture_output=True, timeout=10)
        self.assertEqual(result.stdout, fixture_bytes())


if __name__ == '__main__':
    unittest.main()
