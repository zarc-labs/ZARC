# SPDX-License-Identifier: Apache-2.0
import socket
import ssl
import unittest
from unittest.mock import patch
from engineering.simulation.tls_protection import client_context, server_context, admitted


class TLSTests(unittest.TestCase):
    def test_context_policy(self):
        with patch.object(ssl.SSLContext, 'load_verify_locations'), patch.object(
                ssl.SSLContext, 'load_cert_chain'):
            client = client_context('fixture-ca')
            server = server_context('fixture-ca', 'fixture-cert', 'fixture-key')
            for context in (client, server):
                self.assertEqual(context.minimum_version, ssl.TLSVersion.TLSv1_3)
                self.assertEqual(context.maximum_version, ssl.TLSVersion.TLSv1_3)
                self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(client.check_hostname)
            with self.assertRaises(ValueError):
                client_context('fixture-ca', certfile='only-cert')

    def test_plain_socket_refused(self):
        with socket.socket() as sock, self.assertRaises(ValueError):
            admitted(sock)

    def test_native_mutual_tls(self):
        from concurrent.futures import ThreadPoolExecutor
        from pathlib import Path
        import shutil
        import subprocess
        from tempfile import TemporaryDirectory

        openssl = shutil.which('openssl')
        if not openssl:
            self.skipTest('OpenSSL command unavailable')
        with TemporaryDirectory() as root:
            root = Path(root)
            def run(*args):
                subprocess.run([openssl, *args], cwd=root, check=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=15)

            run('req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                '-keyout', 'ca.key', '-out', 'ca.pem', '-days', '1',
                '-subj', '/CN=ZARC synthetic test CA',
                '-addext', 'basicConstraints=critical,CA:TRUE',
                '-addext', 'keyUsage=critical,keyCertSign,cRLSign')
            for role, ext in (('server', 'subjectAltName=DNS:localhost\nextendedKeyUsage=serverAuth'),
                              ('client', 'extendedKeyUsage=clientAuth')):
                run('req', '-new', '-newkey', 'rsa:2048', '-nodes',
                    '-keyout', role + '.key', '-out', role + '.csr',
                    '-subj', '/CN=zarc-fixture-' + role)
                (root / (role + '.ext')).write_text(
                    'basicConstraints=CA:FALSE\nkeyUsage=digitalSignature\n' + ext + '\n',
                    encoding='ascii')
                run('x509', '-req', '-in', role + '.csr',
                    '-CA', 'ca.pem', '-CAkey', 'ca.key', '-CAcreateserial',
                    '-out', role + '.pem', '-days', '1', '-extfile', role + '.ext')

            server = server_context(root / 'ca.pem', root / 'server.pem', root / 'server.key')
            client = client_context(root / 'ca.pem', certfile=root / 'client.pem',
                                    keyfile=root / 'client.key')

            def peer(sock):
                try:
                    with server.wrap_socket(sock, server_side=True) as tls:
                        admitted(tls)
                        tls.sendall(b'ZARC')
                        return True
                except (ssl.SSLError, OSError):
                    return False

            def attempt(context, hostname, expected):
                left, right = socket.socketpair()
                with left, right, ThreadPoolExecutor(max_workers=1) as pool:
                    left.settimeout(3)
                    right.settimeout(3)
                    future = pool.submit(peer, left)
                    try:
                        with context.wrap_socket(right, server_hostname=hostname) as tls:
                            admitted(tls)
                            data = bytearray()
                            while len(data) < 4:
                                chunk = tls.recv(4 - len(data))
                                if not chunk:
                                    break
                                data.extend(chunk)
                            outcome = bytes(data) == b'ZARC'
                    except (ssl.SSLError, OSError, ValueError):
                        outcome = False
                    self.assertEqual(outcome, expected)
                    self.assertEqual(future.result(timeout=5), expected)

            attempt(client, 'localhost', True)
            attempt(client, 'wrong.invalid', False)
            attempt(client_context(root / 'ca.pem'), 'localhost', False)

if __name__ == "__main__":
    unittest.main()
