# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import tempfile
import unittest
from verify_native_runtime import (BOARDS, PLATFORMS, QUANTUM, SUITE, clock_grants, combined_grants,
                                   twister_report, uart_markers, verify)


class NativeRuntimeEvidence(unittest.TestCase):
    def setUp(self):
        self.clock = '\n'.join([f'ZARC-RUNTIME-GRANT {i} {i*QUANTUM} {(i+1)*QUANTUM}' for i in range(10)] + ['ZARC-RUNTIME-LOCKSTEP PASS'])
        self.combined = 'ZARC-COMBINED 25000000 0 100000000 200000000\nZARC-COMBINED PASS\n'

    def test_failure_marker_anywhere_in_the_family_is_a_contradiction(self):
        passing = 'ZARC-SIL BOOT\nZARC-SIL CODEC ROUNDTRIP OK\n'
        uart_markers(passing, ('ZARC-SIL BOOT', 'ZARC-SIL CODEC ROUNDTRIP OK'), 'ZARC-SIL FAIL')
        for failure in ('ZARC-SIL CODEC FAIL', 'ZARC-SIL LENGTH FAIL'):
            with self.subTest(failure=failure):
                with self.assertRaises(ValueError):
                    uart_markers(passing + failure + '\n',
                                 ('ZARC-SIL BOOT', 'ZARC-SIL CODEC ROUNDTRIP OK'), 'ZARC-SIL FAIL')
        with self.assertRaises(ValueError):
            uart_markers('ZARC-SILKIT FAIL timeout\n', ('ZARC-SILKIT ECHO MATCHED',), 'ZARC-SILKIT FAIL')

    def report(self, board):
        return {'testsuites': [{'name': SUITE, 'platform': PLATFORMS[board], 'status': 'passed',
                                'runnable': True, 'run_id': 'example',
                                'testcases': [{'identifier': SUITE, 'status': 'passed'}]}]}

    def test_clock_exact(self):
        self.assertEqual(clock_grants(self.clock)['last_ns'], 500_000_000)
        for invalid in (self.clock.replace('500000000', '499999999'), self.clock + '\nZARC-RUNTIME-LOCKSTEP PASS', self.clock.split('\n', 1)[1]):
            with self.assertRaises(ValueError):
                clock_grants(invalid)

    def test_combined_timing(self):
        self.assertEqual(combined_grants(self.combined)['response_ns'], 200_000_000)
        for invalid in (self.combined.replace('100000000', '150000000'), self.combined.replace('25000000', '55000000'), self.combined.replace('PASS', 'FAIL')):
            with self.assertRaises(ValueError):
                combined_grants(invalid)

    def test_twister_refuses_missing_failed_or_skipped(self):
        report = self.report(BOARDS[0])
        self.assertEqual(report['testsuites'][0]['platform'], 'qemu_cortex_m3/ti_lm3s6965')
        self.assertEqual(self.report(BOARDS[1])['testsuites'][0]['platform'], 'qemu_riscv32/qemu_virt_riscv32')
        self.assertEqual(twister_report(report, BOARDS[0]), SUITE)
        self.assertEqual(twister_report(self.report(BOARDS[1]), BOARDS[1]), SUITE)
        for key, value in (('status', 'skipped'), ('runnable', False), ('run_id', ''), ('platform', PLATFORMS[BOARDS[1]]), ('platform', BOARDS[0]), ('testcases', [])):
            report = self.report(BOARDS[0]); report['testsuites'][0][key] = value
            with self.assertRaises(ValueError):
                twister_report(report, BOARDS[0])

    def test_complete_inventory_and_negative(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            evidence = 'build/runtime-native-evidence/'
            clock = 'build/runtime-lockstep-evidence/'
            combined = 'build/runtime-combined-evidence/'
            def write(path, data):
                target = root / path; target.parent.mkdir(parents=True, exist_ok=True); target.write_text(data)
            write(evidence+'source-commit.txt', 'a'*40)
            for name in ('inputs.sha256', 'tool-versions.txt', 'qemu-target.log'):
                write(evidence+name, 'fixture')
            write(evidence+'qemu-target.status', 'EXIT 0')
            write(clock+'grants.txt', self.clock)
            write(clock+'native.uart', 'ZARC-SIL BOOT\nZARC-SIL CODEC ROUNDTRIP OK\nZARC-SIL TRUNCATED REJECTED\nZARC-SIL WAKE 3\nZARC-SIL SMOKE DONE\n')
            write(combined+'grants.txt', self.combined)
            write(combined+'native.uart', 'ZARC-SILKIT ECHO MATCHED\n')
            for board in BOARDS:
                job = evidence+'native-app-'+board+'/'
                write(job+'twister.json', json.dumps(self.report(board)))
                write(job+'zephyr.elf', 'test artifact, not real ELF')
                write(job+'kernel.config', 'fixture')
                write(job+'handler.log', 'ZARC-NATIVE-APP PASS\n')
            result = verify(root, 'a'*40)
            self.assertEqual(result['selected_native_campaign'], 'PASS')
            self.assertFalse(result['full_completion'])
            self.assertEqual(result['acceptance'], 'NOT RUN')
            with self.assertRaises(ValueError): verify(root, 'b'*40)
            job = evidence+'native-app-'+BOARDS[0]+'/'
            write(job+'.config', 'changed original')
            with self.assertRaisesRegex(ValueError, 'changed original kernel config'): verify(root, 'a'*40)
            (root / (job+'.config')).unlink()
            (root / (job+'kernel.config')).unlink()
            with self.assertRaisesRegex(ValueError, 'missing regular artifact'): verify(root, 'a'*40)
            write(job+'kernel.config', 'fixture')
            write(combined+'native.uart', 'ZARC-SILKIT ECHO MATCHED\nZARC-SILKIT FAIL timeout\n')
            with self.assertRaises(ValueError): verify(root, 'a'*40)


if __name__ == '__main__':
    unittest.main()
