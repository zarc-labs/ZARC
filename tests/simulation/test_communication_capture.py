# SPDX-License-Identifier: Apache-2.0
import http.client
import json
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from engineering.local_exchange.serialization import sha256_object
from engineering.simulation.communication_capture import capture_report, capture_server
from engineering.simulation.provider import ROLES, VARIANTS, RenodeArtifactProvider


def create_capture(root, variant):
    for index, role in enumerate(ROLES):
        lines = [f'ZARC-VEH READY {role}']
        if role == 'gateway':
            lines.append('ZARC-VEH REJECT gateway malformed')
        for seq, button in enumerate((0, 1, 0)):
            duty = VARIANTS[variant] if role == 'body' and button else 0
            lines.append(f'ZARC-VEH {role} {seq} {100+index+seq*10} {button} {duty}')
        lines.append(f'ZARC-VEH DONE {role}')
        (root / f'{role}.uart').write_text('\n'.join(lines) + '\n')


class CaptureTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        create_capture(self.root, 'baseline')

    def test_capture_provenance(self):
        for variant in VARIANTS:
            create_capture(self.root, variant)
            result = capture_report(self.root, variant)
            report = result['report']
            self.assertEqual(result['sha256'], sha256_object(report))
            self.assertEqual(report['native_execution_here'], 'NOT RUN')
            self.assertEqual(report['cross_clock_order'], 'NOT ASSERTED')
            self.assertEqual(report['raw_network_frames'], 'UNAVAILABLE')
            self.assertEqual(report['nodes']['body']['observations'][1]['duty'], VARIANTS[variant])
            original = RenodeArtifactProvider().observe(self.root, variant)
            self.assertEqual(report['nodes']['gateway']['capture_sha256'], original['nodes']['gateway']['sha256'])

    def test_refuses_bad_or_changing_capture(self):
        with self.assertRaises(ValueError):
            capture_report(self.root, 'revised')
        original = RenodeArtifactProvider().observe(self.root, 'baseline')
        with patch.object(RenodeArtifactProvider, 'observe', side_effect=[original, {}]):
            with self.assertRaisesRegex(ValueError, 'changed'):
                capture_report(self.root, 'baseline')
        (self.root / 'sensor.uart').unlink()
        with self.assertRaises(ValueError):
            capture_report(self.root, 'baseline')

    def test_http_frozen_snapshot(self):
        expected = capture_report(self.root, 'baseline')
        with capture_server(self.root, 'baseline') as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                (self.root / 'body.uart').unlink()
                def request(method, path, headers=None):
                    conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=5)
                    try:
                        conn.request(method, path, headers=headers or {})
                        reply = conn.getresponse()
                        return reply.status, reply.read()
                    finally:
                        conn.close()
                self.assertEqual(json.loads(request('GET', '/api/v1/capture')[1]), expected)
                self.assertIn(b'Communication capture review', request('GET', '/')[1])
                self.assertEqual(request('HEAD', '/api/v1/capture'), (200, b''))
                self.assertEqual(request('GET', '/api/v1/capture?path=other')[0], 404)
                self.assertEqual(request('GET', '/', {'Host': 'example.invalid'})[0], 400)
                self.assertEqual(request('POST', '/api/v1/capture')[0], 501)
            finally:
                server.shutdown()
                worker.join(5)

if __name__ == "__main__":
    unittest.main()
