# SPDX-License-Identifier: Apache-2.0
"""Boundaries of the Renode recorded and native providers after Z1-001.

These cases were measured against `engineering.services.planner` before the provider family moved
to `engineering.simulation.renode_provider`; the assertions are unchanged, only the module that
owns the symbols. The bounded runner stays in `engineering.services.planner` and is exercised by
`tests/engineering_services/test_native_planner_boundaries.py`.
"""
import hashlib
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from engineering.simulation import renode_provider


class NativeProviderBoundaryTests(unittest.TestCase):
    def test_native_admission_refuses_incomplete_setup(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source, workspace, output = (root / name for name in ('source', 'workspace', 'output'))
            provider = renode_provider.NativeRenodeProvider()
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
                with patch.object(renode_provider.shutil, 'which', return_value=None):
                    with self.assertRaisesRegex(ValueError, 'must be installed'):
                        execute()
                with patch.object(renode_provider.shutil, 'which', return_value='fixture-tool'):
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
            provider = renode_provider.NativeRenodeProvider()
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
                        for role in renode_provider.NATIVE_ROLES:
                            (capture_dir / (role + '.uart')).write_bytes((run + ':' + role).encode())

            with patch.dict(os.environ, {'ZEPHYR_BASE': str(workspace / 'zephyr')}), \
                    patch.object(renode_provider.shutil, 'which', return_value='fixture-tool'), \
                    patch.object(renode_provider, 'run_native_command', return_value=None):
                with self.assertRaisesRegex(ValueError, 'did not produce the sensor ELF'):
                    provider.execute_native('DEMO-LIGHT-001', 'baseline', source, workspace, root / 'failed')
            def observed(directory, variant):
                return {"nodes": {role: {"sha256": hashlib.sha256(
                    (directory / (role + ".uart")).read_bytes()).hexdigest()}
                    for role in renode_provider.NATIVE_ROLES}}

            with patch.dict(os.environ, {'ZEPHYR_BASE': str(workspace / 'zephyr')}), \
                    patch.object(renode_provider.shutil, 'which', return_value='fixture-tool'), \
                    patch.object(renode_provider, 'run_native_command', side_effect=fixture_command), \
                    patch.object(renode_provider.RenodeArtifactProvider, 'observe', side_effect=observed), \
                    patch.object(renode_provider, 'compare_replays', return_value={'fixture': True}):
                report = renode_provider.execute_native(
                    provider, 'DEMO-LIGHT-001', 'baseline', source, workspace, output)
            self.assertEqual(len(calls), 5)
            self.assertEqual(report['acceptance'], 'NOT RUN')
            self.assertEqual(set(report['firmware']), set(renode_provider.NATIVE_ROLES))
            self.assertEqual(report['firmware']['body']['sha256'], hashlib.sha256(b'fixture ELF').hexdigest())
            self.assertEqual(report['capture_sha256']['b']['sensor'], hashlib.sha256(b'b:sensor').hexdigest())
            self.assertEqual(json.loads((output / 'native-execution.json').read_text(encoding='utf-8')), report)
            unsigned = dict(report)
            digest = unsigned.pop('execution_sha256')
            self.assertEqual(digest, renode_provider.sha256_object(unsigned))

            def stale(directory, variant):
                result = observed(directory, variant)
                (directory / "sensor.uart").write_bytes(b"changed")
                return result

            with patch.dict(os.environ, {'ZEPHYR_BASE': str(workspace / 'zephyr')}), \
                    patch.object(renode_provider.shutil, 'which', return_value='fixture-tool'), \
                    patch.object(renode_provider, 'run_native_command', side_effect=fixture_command), \
                    patch.object(renode_provider.RenodeArtifactProvider, 'observe', side_effect=stale):
                with self.assertRaisesRegex(ValueError, "capture changed after observation"):
                    provider.execute_native('DEMO-LIGHT-001', 'baseline', source, workspace, root / 'stale')
            self.assertFalse((root / 'stale' / 'native-execution.json').exists())

    def test_native_dispatch_rejects_non_native_and_invalid_variant(self):
        with self.assertRaisesRegex(ValueError, 'not admitted'):
            renode_provider.execute_native(
                renode_provider.RecordedRenodeProvider(), 'DEMO-LIGHT-001', 'baseline', '.', '.', '.')
        with self.assertRaisesRegex(ValueError, 'unknown scenario variant'):
            renode_provider.execute_native(
                renode_provider.NativeRenodeProvider(), 'DEMO-LIGHT-001', 'invalid', '.', '.', '.')


if __name__ == "__main__":
    unittest.main()
