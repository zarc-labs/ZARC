# SPDX-License-Identifier: MIT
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
