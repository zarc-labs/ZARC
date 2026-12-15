# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from engineering.tooling.evidence.configuration_snapshot import BASELINE, snapshot

ARTIFACT = 'docs/requirements/5.0.0/requirements.csv'


class ConfigurationSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.git('init', '-q')
        self.git('config', 'user.name', 'Fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.write(ARTIFACT, 'id\nR1\n')
        self.historical = self.save()
        self.baseline = {'recorded_commit': self.historical, 'artifact_sha256': {
            ARTIFACT: hashlib.sha256((self.root / ARTIFACT).read_bytes()).hexdigest()}}
        self.write(BASELINE, json.dumps(self.baseline))
        self.current = self.save()

    def git(self, *args):
        # Inherited commit-signing configuration must not decide whether the fixture commits.
        return subprocess.check_output(['git', '-c', 'commit.gpgsign=false', '-C', str(self.root), *args],
                                       stderr=subprocess.PIPE).decode().strip()

    def write(self, path, value):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(value, encoding='utf-8')

    def save(self):
        self.git('add', '.')
        self.git('commit', '-qm', 'fixture')
        return self.git('rev-parse', 'HEAD')

    def test_revision_and_scope_difference(self):
        result = snapshot(self.root, self.current)
        self.assertEqual(result['controlled_artifacts'][0]['status'], 'MATCH')
        self.assertEqual(result['scope_differences'][0]['path'], BASELINE)
        self.assertEqual(result['status'], 'CONTENT MATCH')
        self.assertTrue(result['baseline_metadata_changed'])
        self.assertFalse(result['approval_verified'])

    def test_changed_artifact_and_extra_path(self):
        self.write(ARTIFACT, 'changed')
        extra = 'docs/requirements/5.0.0/extra.txt'
        self.write(extra, 'extra')
        result = snapshot(self.root, self.save())
        self.assertEqual(result['controlled_artifacts'][0]['status'], 'HOLD')
        self.assertEqual(result['undeclared_requirements_paths'], [extra])

    def test_architecture_content_change_is_held(self):
        path = 'docs/architecture/5.0.0/design.md'
        self.write(path, 'new design')
        result = snapshot(self.root, self.save())
        self.assertEqual(result['status'], 'HOLD')
        self.assertIn(path, [d['path'] for d in result['scope_differences']])

    def test_working_tree_is_not_selected_commit(self):
        self.write(ARTIFACT, 'dirty')
        self.assertEqual(snapshot(self.root, self.current)['controlled_artifacts'][0]['status'], 'MATCH')

    def test_unavailable_historical_commit(self):
        self.baseline['recorded_commit'] = 'f' * 40
        self.write(BASELINE, json.dumps(self.baseline))
        result = snapshot(self.root, self.save())
        self.assertEqual(result['historical_status'], 'UNAVAILABLE')
        self.assertIsNone(result['scope_differences'])
        self.assertEqual(result['status'], 'HOLD')

    def test_refuse_mutable_revision_and_bad_declaration(self):
        with self.assertRaises(ValueError):
            snapshot(self.root, 'HEAD')
        self.baseline['artifact_sha256']['other.txt'] = 'a' * 64
        self.write(BASELINE, json.dumps(self.baseline))
        with self.assertRaises(ValueError):
            snapshot(self.root, self.save())


if __name__ == '__main__':
    unittest.main()
