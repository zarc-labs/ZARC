# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.tooling.governance.change_history_migration import digest, migrate, rollback


class ChangeHistoryMigrationTests(unittest.TestCase):
    def setUp(self):
        self.history = {'schema': 'zarc.change-history/1', 'version': '1', 'decisions': [
            {'id': 'decision-1', 'evidence': ['a' * 64], 'applicability': 'config-a',
             'fields': {'old': 12, 'unsupported': 'legacy'}}]}
        self.plan = {'schema': 'zarc.change-history-migration/1', 'source_version': '1',
                     'target_version': '2', 'mappings': {
                         'old': {'target': 'new', 'impact': None, 'owner': None},
                         'unsupported': {'target': None, 'impact': 'not representable', 'owner': 'quality'}}}

    def run_migration(self):
        self.plan['history_sha256'] = digest(self.history)
        return migrate(self.history, self.plan, history_sha256=digest(self.history), plan_sha256=digest(self.plan))

    def test_loss_and_original_trace_preserved(self):
        result = self.run_migration()['record']
        row = result['decisions'][0]
        self.assertEqual(row['fields'], {'new': 12})
        self.assertEqual(row['evidence'], ['a' * 64])
        self.assertEqual(row['applicability'], 'config-a')
        self.assertEqual(row['original_decision_sha256'], digest(self.history['decisions'][0]))
        self.assertEqual(result['losses'][0]['owner'], 'quality')
        self.assertEqual(result['development_verdict'], 'HOLD')

    def test_lossless_and_no_acceptance(self):
        self.plan['mappings']['unsupported'] = {'target': 'retained', 'impact': None, 'owner': None}
        result = self.run_migration()['record']
        self.assertEqual(result['development_verdict'], 'READY FOR REVIEW')
        self.assertEqual(result['acceptance'], 'NOT RUN')

    def test_rollback_and_tamper_refusal(self):
        result = self.run_migration()
        pins = dict(expected_record_sha256=result['record_sha256'], expected_history_sha256=digest(self.history))
        self.assertEqual(rollback(result, **pins)['history'], self.history)
        result['original']['version'] = 'changed'
        with self.assertRaises(ValueError):
            rollback(result, **pins)

    def test_unknown_field_or_missing_loss_owner_refused(self):
        self.plan['mappings'].pop('unsupported')
        with self.assertRaises(ValueError):
            self.run_migration()
        self.plan['mappings']['unsupported'] = {'target': None, 'impact': 'loss', 'owner': None}
        with self.assertRaises(ValueError):
            self.run_migration()

    def test_duplicate_target_and_stale_pin_refused(self):
        self.plan['mappings']['unsupported'] = {'target': 'new', 'impact': None, 'owner': None}
        with self.assertRaises(ValueError):
            self.run_migration()
        with self.assertRaises(ValueError):
            migrate(self.history, self.plan, history_sha256='0' * 64, plan_sha256=digest(self.plan))

    def test_duplicate_decision_refused(self):
        self.history['decisions'].append(self.history['decisions'][0])
        with self.assertRaises(ValueError):
            self.run_migration()

if __name__ == "__main__":
    unittest.main()
