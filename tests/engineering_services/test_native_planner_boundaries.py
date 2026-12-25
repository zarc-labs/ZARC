# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from engineering.services import planner


class NativePlannerBoundaryTests(unittest.TestCase):
    def test_native_command_records_real_exit_and_output(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            log = root / 'logs' / 'native.log'
            planner._run_native_command(
                [sys.executable, '-c', 'print("synthetic fixture")'], root, os.environ.copy(), log)
            self.assertIn(b'synthetic fixture', log.read_bytes())
            with self.assertRaisesRegex(ValueError, 'failed with exit 7'):
                planner._run_native_command(
                    [sys.executable, '-c', 'raise SystemExit(7)'], root, os.environ.copy(), log)
            with self.assertRaisesRegex(ValueError, 'could not start'):
                planner._run_native_command([str(root / 'missing-executable')], root, os.environ.copy(), log)
            with patch.object(planner, 'MAX_NATIVE_LOG_BYTES', 4):
                with self.assertRaisesRegex(ValueError, 'log exceeded'):
                    planner._run_native_command(
                        [sys.executable, '-c', 'print("long output")'], root, os.environ.copy(), log)

    def test_native_command_timeout_is_reported(self):
        # TIMING-DEPENDENT: the subject is that a real child process exceeding
        # NATIVE_STEP_TIMEOUT_SECONDS is reported as timed out; the child's sleep
        # is the deadline fixture, so no event or fake clock can replace it.
        with TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.object(planner, 'NATIVE_STEP_TIMEOUT_SECONDS', 0.1):
                with self.assertRaisesRegex(ValueError, 'timed out'):
                    planner._run_native_command(
                        [sys.executable, '-c', 'import time; time.sleep(10)'],
                        root, os.environ.copy(), root / 'timeout.log')
            self.assertTrue((root / 'timeout.log').is_file())

    def test_native_admission_refuses_incomplete_setup(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source, workspace, output = (root / name for name in ('source', 'workspace', 'output'))
            provider = planner.NativeRenodeProvider()
            def execute(out=output, scenario='DEMO-LIGHT-001', variant='baseline'):
                return provider.execute_native(scenario, variant, source, workspace, out)
            with self.assertRaisesRegex(ValueError, 'cannot execute'):
                execute(scenario='unknown')
            with self.assertRaisesRegex(ValueError, 'unavailable'):
                execute()
            source.mkdir()
            workspace.mkdir()
            with self.assertRaisesRegex(ValueError, 'west manifest'):
                execute()
            (workspace / '.west').mkdir()
            zephyr = workspace / 'zephyr'
            with patch.dict(os.environ, {'ZEPHYR_BASE': str(zephyr)}):
                with self.assertRaisesRegex(ValueError, 'ZEPHYR_BASE'):
                    execute()
                zephyr.mkdir()
                with self.assertRaisesRegex(ValueError, 'outside the source'):
                    execute(source / 'output')
                with self.assertRaisesRegex(ValueError, 'outside the Zephyr'):
                    execute(workspace / 'output')
                with patch.object(planner.shutil, 'which', return_value=None):
                    with self.assertRaisesRegex(ValueError, 'must be installed'):
                        execute()
                with patch.object(planner.shutil, 'which', return_value='fixture-tool'):
                    with self.assertRaisesRegex(ValueError, 'board model is missing'):
                        execute()
                    (source / 'simulation' / 'vehicle').mkdir(parents=True)
                    board = source / 'simulation' / 'renode' / 'nucleo_h743zi.repl'
                    board.parent.mkdir()
                    board.write_text('fixture', encoding='utf-8')
                    output.mkdir()
                    with self.assertRaisesRegex(ValueError, 'already exists'):
                        execute()
            self.assertEqual(list(output.iterdir()), [])

    def test_native_plan_retains_artifact_identities_and_refuses_missing_elf(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source, workspace = root / 'source', root / 'workspace'
            vehicle = source / 'simulation' / 'vehicle'
            (vehicle / 'firmware').mkdir(parents=True)
            (vehicle / 'vehicle.robot').write_text('fixture', encoding='utf-8')
            board = source / 'simulation' / 'renode' / 'nucleo_h743zi.repl'
            board.parent.mkdir()
            board.write_text('fixture', encoding='utf-8')
            (workspace / '.west').mkdir(parents=True)
            (workspace / 'zephyr').mkdir()
            output = root / 'output'
            provider = planner.NativeRenodeProvider()
            calls = []

            def fixture_command(argv, cwd, env, log_path):
                calls.append(tuple(argv))
                log_path.write_text('synthetic process fixture', encoding='utf-8')
                if 'build' in argv:
                    elf = Path(argv[argv.index('-d') + 1]) / 'zephyr' / 'zephyr.elf'
                    elf.parent.mkdir(parents=True)
                    elf.write_bytes(b'fixture ELF')
                else:
                    for run in ('a', 'b'):
                        capture_dir = Path(cwd) / 'build' / 'vehicle-evidence' / run
                        capture_dir.mkdir(parents=True)
                        for role in planner.NATIVE_ROLES:
                            (capture_dir / (role + '.uart')).write_bytes((run + ':' + role).encode())

            with patch.dict(os.environ, {'ZEPHYR_BASE': str(workspace / 'zephyr')}), \
                    patch.object(planner.shutil, 'which', return_value='fixture-tool'), \
                    patch.object(planner, '_run_native_command', return_value=None):
                with self.assertRaisesRegex(ValueError, 'did not produce the sensor ELF'):
                    provider.execute_native('DEMO-LIGHT-001', 'baseline', source, workspace, root / 'failed')
            with patch.dict(os.environ, {'ZEPHYR_BASE': str(workspace / 'zephyr')}), \
                    patch.object(planner.shutil, 'which', return_value='fixture-tool'), \
                    patch.object(planner, '_run_native_command', side_effect=fixture_command), \
                    patch.object(planner.RenodeArtifactProvider, 'observe', return_value={'fixture': True}), \
                    patch.object(planner, 'compare_replays', return_value={'fixture': True}):
                report = planner.execute_native(provider, 'DEMO-LIGHT-001', 'baseline', source, workspace, output)
            self.assertEqual(len(calls), 5)
            self.assertEqual(report['acceptance'], 'NOT RUN')
            self.assertEqual(set(report['firmware']), set(planner.NATIVE_ROLES))
            self.assertEqual(report['firmware']['body']['sha256'], hashlib.sha256(b'fixture ELF').hexdigest())
            self.assertEqual(report['capture_sha256']['b']['sensor'], hashlib.sha256(b'b:sensor').hexdigest())
            self.assertEqual(json.loads((output / 'native-execution.json').read_text(encoding='utf-8')), report)
            unsigned = dict(report)
            digest = unsigned.pop('execution_sha256')
            self.assertEqual(digest, planner.sha256_object(unsigned))

    def test_native_dispatch_rejects_non_native_and_invalid_variant(self):
        with self.assertRaisesRegex(ValueError, 'not admitted'):
            planner.execute_native(planner.RecordedRenodeProvider(), 'DEMO-LIGHT-001', 'baseline', '.', '.', '.')
        with self.assertRaisesRegex(ValueError, 'unknown scenario variant'):
            planner.execute_native(planner.NativeRenodeProvider(), 'DEMO-LIGHT-001', 'invalid', '.', '.', '.')

if __name__ == "__main__":
    unittest.main()
