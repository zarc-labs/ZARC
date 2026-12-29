# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.tooling.verification.branch_coverage_gate import digest, evaluate_branches


class BranchCoverageTests(unittest.TestCase):
    def setUp(self):
        self.path = 'src/example.py'
        self.revision = 'a' * 40
        self.execution = dict(schema='zarc.unit-execution/1', source_commit=self.revision,
                              requirements_manifest_sha256='b' * 64, acceptance='NOT RUN', development_verdict='PASS')
        self.file = dict(executed_lines=[1, 2], missing_lines=[], excluded_lines=[],
                         executed_branches=[[1, 2]], missing_branches=[[1, -1]],
                         summary=dict(num_branches=2, covered_branches=1, missing_branches=1))
        self.coverage = dict(meta={'branch_coverage': True}, files={self.path: self.file})
        self.statement = dict(schema='zarc.statement-coverage-plan/1', source_commit=self.revision,
                              requirements_manifest_sha256='b' * 64, configuration_sha256='c' * 64,
                              build_sha256='d' * 64, assurance_level='fixture', files={self.path: {
                                  'minimum_basis_points': 10000, 'exclusions': []}})
        self.policy = dict(minimum_basis_points=10000, exclusions=[])
        self.plan = dict(schema='zarc.branch-coverage-plan/1', statement_plan=self.statement,
                         branch_files={self.path: self.policy})

    def check(self):
        self.statement.update(execution_sha256=digest(self.execution), coverage_sha256=digest(self.coverage))
        return evaluate_branches(self.plan, self.execution, self.coverage,
                                 expected_plan_sha256=digest(self.plan), expected_source_commit=self.revision)

    def test_missing_branch_blocks_despite_complete_statements(self):
        result = self.check()
        self.assertEqual(result['statement_review']['development_verdict'], 'PASS')
        self.assertEqual(result['development_verdict'], 'BLOCKED')
        self.assertEqual(result['branch_rows'][0]['actual_basis_points'], 5000)
        self.assertEqual(result['branch_rows'][0]['unreviewed_branches'], [[1, -1]])
        self.policy['minimum_basis_points'] = 0
        self.assertEqual(self.check()['development_verdict'], 'BLOCKED')

    def test_complete_branch_inventory(self):
        self.file['executed_branches'].append([1, -1])
        self.file['missing_branches'].clear()
        self.file['summary'].update(covered_branches=2, missing_branches=0)
        result = self.check()
        self.assertEqual(result['development_verdict'], 'PASS')
        self.assertEqual(result['acceptance'], 'NOT RUN')
        self.assertEqual(result['review_authenticity'], 'NOT VERIFIED')

    def test_row_verdict_is_branch_scope_only(self):
        """A met branch scope is not a requirement verdict while a hold remains."""
        self.file['executed_branches'].append([1, -1])
        self.file['missing_branches'].clear()
        self.file['summary'].update(covered_branches=2, missing_branches=0)
        self.execution['development_verdict'] = 'BLOCKED'
        result = self.check()
        self.assertIn('UNIT_EXECUTION_NOT_PASSED', result['holds'])
        self.assertEqual(result['development_verdict'], 'BLOCKED')
        self.assertEqual(result['branch_rows'][0]['coverage_verdict'], 'COVERAGE_MET')
        self.assertNotIn('verdict', result['branch_rows'][0])
        self.assertEqual(result['statement_review']['rows'][0]['coverage_verdict'], 'COVERAGE_MET')
        self.assertEqual(result['acceptance'], 'NOT RUN')

    def test_reviewed_deficit_and_failed_execution(self):
        self.policy['exclusions'].append(dict(arc=[1, -1], rationale='fixture', reviewer='reviewer',
                                              review_sha256='e' * 64))
        # One of the two measured branches is executed, so the floor is met only at 5000 bp or below.
        self.policy['minimum_basis_points'] = 5000
        self.assertEqual(self.check()['development_verdict'], 'PASS')
        self.execution['development_verdict'] = 'FAIL'
        self.assertIn('UNIT_EXECUTION_NOT_PASSED', self.check()['holds'])
        self.policy['exclusions'][0]['arc'] = [1, 2]
        with self.assertRaisesRegex(ValueError, 'non-deficit'):
            self.check()

    def test_reviewed_arcs_do_not_satisfy_the_floor(self):
        """A reviewed arc deficit is not branch coverage: the floor is judged on measured branches."""
        self.policy['exclusions'].append(dict(arc=[1, -1], rationale='fixture', reviewer='reviewer',
                                              review_sha256='e' * 64))
        result = self.check()
        row = result['branch_rows'][0]
        self.assertEqual(row['unreviewed_branches'], [])
        self.assertEqual(row['reasons'], ['BRANCH_COVERAGE_BELOW_THRESHOLD'])
        self.assertEqual(row['measured_branches'], 2)
        self.assertEqual(row['measurable_branches'], 1)
        self.assertEqual(row['coverage_verdict'], 'BLOCKED')
        self.assertIn(self.path + ':BRANCH_COVERAGE_BELOW_THRESHOLD', result['holds'])

    def test_branch_mode_and_missing_inventory(self):
        self.coverage['meta']['branch_coverage'] = False
        with self.assertRaisesRegex(ValueError, 'not enabled'):
            self.check()
        self.coverage['meta']['branch_coverage'] = True
        del self.file['missing_branches']
        self.assertIn(self.path + ':BRANCH_COVERAGE_MISSING', self.check()['holds'])

    def test_bad_inventory_and_summary(self):
        self.file['missing_branches'] = [[1, 2]]
        with self.assertRaisesRegex(ValueError, 'overlapping'):
            self.check()
        self.file['missing_branches'] = [[1, -1], [1, -1]]
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            self.check()
        self.file['missing_branches'] = [[True, -1]]
        with self.assertRaisesRegex(ValueError, 'invalid branch'):
            self.check()
        self.file['missing_branches'] = [[1, -1]]
        self.file['summary']['num_branches'] = 3
        with self.assertRaisesRegex(ValueError, 'summary mismatch'):
            self.check()

    def test_empty_scope_and_plan_digest(self):
        self.file.update(executed_branches=[], missing_branches=[],
                         summary=dict(num_branches=0, covered_branches=0, missing_branches=0))
        self.assertIn(self.path + ':EMPTY_MEASURABLE_BRANCH_SCOPE', self.check()['holds'])
        with self.assertRaisesRegex(ValueError, 'identity mismatch'):
            evaluate_branches(self.plan, self.execution, self.coverage,
                              expected_plan_sha256='f' * 64, expected_source_commit=self.revision)

if __name__ == "__main__":
    unittest.main()
