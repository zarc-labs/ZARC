# SPDX-License-Identifier: Apache-2.0
"""Versioned read-only HTTPS resource for the local VDC synthetic fixture."""
import ssl
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer

from .communication_ipc import fixture_bytes

RESOURCE = '/api/v1/observations'


class LocalHTTPS(HTTPServer):
    def __init__(self, context, port):
        self.context = context
        super().__init__(('127.0.0.1', port), ObservationHandler)

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(3)
        try:
            return self.context.wrap_socket(connection, server_side=True), address
        except OSError:
            connection.close()
            raise


class ObservationHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, payload=b'', extra=()):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        for name, value in extra:
            self.send_header(name, value)
        self.end_headers()
        if payload and self.command != 'HEAD':
            self.wfile.write(payload)

    def do_GET(self):
        if self.headers.get_all('Host') != [f'127.0.0.1:{self.server.server_port}']:
            self.reply(400, b'{"error":"invalid authority"}')
        elif self.path != RESOURCE:
            self.reply(404, b'{"error":"unknown resource"}')
        else:
            self.reply(200, fixture_bytes())

    do_HEAD = do_GET

    def refuse_write(self):
        self.reply(405, b'{"error":"read only"}', (('Allow', 'GET, HEAD'),))

    do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = refuse_write


@contextmanager
def https_fixture(certfile, keyfile, port=0):
    """Use caller-provisioned fixture certificate; never generate or store a key here."""
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError('invalid loopback port')
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(certfile, keyfile)
    with LocalHTTPS(context, port) as server:
        yield server
