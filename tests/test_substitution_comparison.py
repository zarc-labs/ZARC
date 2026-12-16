# SPDX-License-Identifier: Apache-2.0
from hashlib import sha256
import unittest
from engineering.tooling.governance.substitution_comparison import compare, digest


class SubstitutionComparisonTests(unittest.TestCase):
    def setUp(self):
        self.contract = b'fixture contract: exact UTF-8 output'
        self.plan = dict(schema='zarc.substitution-plan/1', contract_sha256=sha256(self.contract).hexdigest(),
                         scope_sha256='a'*64, input_sha256='b'*64, cases=['case-1'], reverification=['review-1'])
        self.outputs = {'baseline': {'case-1': b'42'}, 'replacement': {'case-1': b'42'}}
        common = dict(version='1', contract_sha256=self.plan['contract_sha256'], scope_sha256='a'*64,
                      input_sha256='b'*64, cost_cents=100, cases={'case-1': sha256(b'42').hexdigest()},
                      reverification={'review-1': 'c'*64}, unsupported_semantics=[], residual_dependencies=[])
        self.old = dict(common, component='old', artifact_sha256='d'*64)
        self.new = dict(common, component='new', artifact_sha256='e'*64, cost_cents=130,
                        residual_dependencies=['adapter'])
        self.new['cases'] = dict(self.new['cases'])

    def check(self):
        return compare(self.contract, self.plan, self.old, self.new, self.outputs,
                       expected_plan_sha256=digest(self.plan))

    def test_matched_outputs_and_cost_not_acceptance(self):
        r = self.check()
        self.assertEqual(r['development_verdict'], 'MATCHED OUTPUTS')
        self.assertEqual(r['cost_difference_cents'], 30)
        self.assertEqual(r['residual_dependencies']['replacement'], ['adapter'])
        self.assertEqual(r['acceptance'], 'NOT RUN')

    def test_changed_contract_and_scope_hold(self):
        self.new.update(contract_sha256='f'*64, scope_sha256='0'*64)
        self.assertIn('replacement:CONTRACT_SHA256_MISMATCH', self.check()['holds'])
        self.assertIn('replacement:SCOPE_SHA256_MISMATCH', self.check()['holds'])

    def test_different_output_holds(self):
        self.outputs['replacement']['case-1'] = b'43'
        self.new['cases']['case-1'] = sha256(b'43').hexdigest()
        self.assertIn('case-1:DIFFERENT', self.check()['holds'])

    def test_missing_case_and_review_hold(self):
        self.new['cases'] = {}
        self.outputs['replacement'] = {}
        self.new['reverification'] = {}
        r = self.check()
        self.assertIn('case-1:MISSING', r['holds'])
        self.assertIn('replacement:REVERIFICATION_EVIDENCE_MISSING', r['holds'])

    def test_unsupported_and_identical_artifact_hold(self):
        self.new.update(artifact_sha256=self.old['artifact_sha256'], unsupported_semantics=['missing-feature'])
        r = self.check()
        self.assertIn('DISTINCT_IMPLEMENTATION_NOT_ESTABLISHED', r['holds'])
        self.assertIn('replacement:UNSUPPORTED_SEMANTICS', r['holds'])

    def test_tampered_output_refused(self):
        self.outputs['replacement']['case-1'] = b'changed'
        with self.assertRaises(ValueError):
            self.check()

    def test_wrong_plan_pin_refused(self):
        with self.assertRaises(ValueError):
            compare(self.contract, self.plan, self.old, self.new, self.outputs, expected_plan_sha256='0'*64)

if __name__ == "__main__":
    unittest.main()
