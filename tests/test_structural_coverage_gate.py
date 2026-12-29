# SPDX-License-Identifier: Apache-2.0
import copy
import unittest
from engineering.tooling.verification.structural_coverage_gate import digest, evaluate


class StructuralCoverageGateTests(unittest.TestCase):
    def setUp(self):
        self.revision = 'a' * 40
        self.execution = dict(schema='zarc.unit-execution/1', source_commit=self.revision,
                              requirements_manifest_sha256='b' * 64, acceptance='NOT RUN', development_verdict='PASS')
        self.coverage = {'files': {'src/example.py': {'executed_lines': [1, 2], 'missing_lines': [3], 'excluded_lines': [4]}}}
        self.plan = dict(schema='zarc.statement-coverage-plan/1', source_commit=self.revision,
                         requirements_manifest_sha256='b' * 64, configuration_sha256='c' * 64,
                         build_sha256='d' * 64, assurance_level='fixture', files={'src/example.py': {
                             # Two of the four measured lines are executed, so a 5000-bp floor is
                             # met on the measured scope while both deficits are individually reviewed.
                             'minimum_basis_points': 5000, 'exclusions': [
                                 dict(line=3, kind='UNREACHABLE', rationale='fixture guard', reviewer='reviewer', review_sha256='e' * 64),
                                 dict(line=4, kind='EXCLUDED', rationale='fixture exclusion', reviewer='reviewer', review_sha256='f' * 64)]}})

    def check(self):
        self.plan.update(execution_sha256=digest(self.execution), coverage_sha256=digest(self.coverage))
        return evaluate(self.plan, self.execution, self.coverage, expected_plan_sha256=digest(self.plan), expected_source_commit=self.revision)

    def test_scoped_review_does_not_authorize_acceptance(self):
        result = self.check()
        self.assertEqual(result['development_verdict'], 'PASS')
        self.assertEqual(result['rows'][0]['actual_basis_points'], 10000)
        self.assertEqual(result['acceptance'], 'NOT RUN')
        self.assertEqual(result['review_authenticity'], 'NOT VERIFIED')

    def test_row_verdict_is_coverage_scope_only(self):
        """A satisfied coverage scope must not read as a requirement verdict."""
        result = self.check()
        self.assertEqual(result['rows'][0]['coverage_verdict'], 'COVERAGE_MET')
        self.assertNotIn('verdict', result['rows'][0])
        self.execution['development_verdict'] = 'BLOCKED'
        held = self.check()
        self.assertIn('UNIT_EXECUTION_NOT_PASSED', held['holds'])
        self.assertEqual(held['development_verdict'], 'BLOCKED')
        # The unrelated hold keeps the report blocked even though coverage itself met.
        self.assertEqual(held['rows'][0]['coverage_verdict'], 'COVERAGE_MET')
        self.assertNotEqual(held['rows'][0]['coverage_verdict'], 'PASS')
        self.assertEqual(held['acceptance'], 'NOT RUN')

    def test_unreviewed_deficit_and_threshold_hold(self):
        self.plan['files']['src/example.py']['exclusions'].pop()
        self.plan['files']['src/example.py']['minimum_basis_points'] = 10000
        result = self.check()
        self.assertEqual(result['development_verdict'], 'BLOCKED')
        self.assertEqual(result['rows'][0]['unreviewed_lines'], [4])
        self.assertIn('COVERAGE_BELOW_THRESHOLD', result['rows'][0]['reasons'])
        self.assertIn('UNREVIEWED_DEFICITS', result['rows'][0]['reasons'])
        self.plan['files']['src/example.py']['minimum_basis_points'] = 0
        zero = self.check()
        self.assertEqual(zero['development_verdict'], 'BLOCKED')
        self.assertEqual(zero['rows'][0]['reasons'], ['UNREVIEWED_DEFICITS'])

    def test_reviewed_deficits_do_not_satisfy_the_floor(self):
        """Every deficit reviewed is not coverage: the floor is judged on the measured scope."""
        self.plan['files']['src/example.py']['minimum_basis_points'] = 10000
        result = self.check()
        row = result['rows'][0]
        self.assertEqual(row['unreviewed_lines'], [])
        self.assertEqual(row['reasons'], ['COVERAGE_BELOW_THRESHOLD'])
        self.assertEqual(row['measured_lines'], 4)
        self.assertEqual(row['measurable_lines'], 2)
        self.assertEqual(row['coverage_verdict'], 'BLOCKED')
        self.assertEqual(result['holds'], ['src/example.py:COVERAGE_BELOW_THRESHOLD'])

    def test_floor_holds_when_measured_scope_meets_it(self):
        """The same fixture at a floor the measured 2-of-4 scope genuinely meets still passes."""
        self.assertEqual(self.check()['development_verdict'], 'PASS')
        self.plan['files']['src/example.py']['minimum_basis_points'] = 5001
        self.assertIn('src/example.py:COVERAGE_BELOW_THRESHOLD', self.check()['holds'])

    def test_missing_coverage_and_failed_execution(self):
        self.coverage['files'].clear()
        self.execution['development_verdict'] = 'FAIL'
        self.assertEqual(self.check()['holds'], ['UNIT_EXECUTION_NOT_PASSED', 'src/example.py:COVERAGE_MISSING'])

    def test_wrong_digest_and_revision_refused(self):
        self.check()
        changed = copy.deepcopy(self.coverage)
        changed['files']['src/example.py']['executed_lines'].append(5)
        for coverage, revision in ((changed, self.revision), (self.coverage, 'b' * 40)):
            with self.assertRaises(ValueError):
                evaluate(self.plan, self.execution, coverage, expected_plan_sha256=digest(self.plan), expected_source_commit=revision)

    def test_bad_inventory_and_unreviewed_exclusion_refused(self):
        self.coverage['files']['src/example.py']['missing_lines'].append(2)
        with self.assertRaises(ValueError):
            self.check()
        self.coverage['files']['src/example.py']['missing_lines'].pop()
        self.plan['files']['src/example.py']['exclusions'][0]['line'] = 1
        with self.assertRaises(ValueError):
            self.check()

    def test_empty_measurable_scope_cannot_pass(self):
        self.coverage['files']['src/example.py']['executed_lines'] = []
        self.assertIn('EMPTY_MEASURABLE_SCOPE', self.check()['rows'][0]['reasons'])

if __name__ == "__main__":
    unittest.main()
