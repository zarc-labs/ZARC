# SPDX-License-Identifier: Apache-2.0
"""Synthetic trace oracles; these tests do not represent a target run."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from verify_metrics import report


class BindingMetricsTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        expected = (0, 0, 5, 2, 4, 3, 1, 0)
        self.client = ''.join(f'ZARC-BIND CASE {i} RESULT {r} REPEAT {int(i == 1)} LATENCY_MS {i+1}\n'
                              for i, r in enumerate(expected)) + 'ZARC-BIND CLIENT PASS\n'
        self.receiver = ''.join(f'ZARC-BIND RX {i} RESULT {r} REPEAT {int(i == 1)}\n'
                                f'ZARC-BIND HANDLER {i} KNOWN {int(r == 0)} RESULT {0 if r == 0 else 8}\n'
                                for i, r in enumerate(expected))
        self.receiver += ('ZARC-BIND HANDLED 2 LOCAL_VALUE 25\n'
                          'ZARC-BIND AUDIT COUNT 8 HIGH_WATER 8 DROPPED 0\n'
                          'ZARC-BIND RECEIVER PASS\n')

    def read(self, receiver=None):
        (self.root / 'client.uart').write_text(self.client)
        (self.root / 'receiver.uart').write_text(self.receiver if receiver is None else receiver)
        return report(self.root)

    def test_complete(self):
        data = self.read()
        self.assertEqual(data['sample_count'], 8)
        self.assertEqual(data['max_roundtrip_virtual_ms'], 8)
        self.assertEqual(data['handler_calls'], 2)
        self.assertEqual(data['handler_final_local_value'], 25)
        self.assertEqual(data['handler_known_cases'], [0, 1, 7])
        self.assertEqual(data['acceptance'], 'NOT RUN')

    def test_missing_handler(self):
        with self.assertRaises(ValueError):
            self.read(self.receiver.replace('ZARC-BIND HANDLER 1 KNOWN 1 RESULT 0\n', ''))

    def test_contradictory_handler(self):
        for original, wrong in [('HANDLER 1 KNOWN 1 RESULT 0', 'HANDLER 1 KNOWN 0 RESULT 8'),
                                ('HANDLER 2 KNOWN 0 RESULT 8', 'HANDLER 2 KNOWN 1 RESULT 0'),
                                ('HANDLER 7 KNOWN 1 RESULT 0', 'HANDLER 7 KNOWN 1 RESULT 6')]:
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                self.read(self.receiver.replace(original, wrong))

    def test_missing_or_duplicate_or_wrong_effect_count(self):
        marker = 'ZARC-BIND HANDLED 2 LOCAL_VALUE 25\n'
        for wrong in ('', marker * 2, marker.replace('HANDLED 2', 'HANDLED 3'),
                      marker.replace('VALUE 25', 'VALUE 50')):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                self.read(self.receiver.replace(marker, wrong))

    def test_duplicate_handler(self):
        marker = 'ZARC-BIND HANDLER 0 KNOWN 1 RESULT 0\n'
        with self.assertRaises(ValueError):
            self.read(self.receiver.replace(marker, marker * 2))


if __name__ == '__main__':
    unittest.main()
