import copy
import unittest
from run import verify_report


class GateTests(unittest.TestCase):
    def setUp(self):
        self.row = {'name': 'zarc.test', 'platform': 'qemu_cortex_m3', 'status': 'passed',
                    'run_id': 'a', 'runnable': True,
                    'testcases': [{'identifier': 'zarc.test.suite.test_a', 'status': 'passed'}]}

    def check(self, row, cases=('a',)):
        return verify_report({'testsuites': [row]}, 'qemu_cortex_m3', 'zarc.test', cases)

    def test_pass(self):
        self.assertEqual(self.check(self.row), ['zarc.test.suite.test_a'])
        self.check(self.row, ())

    def test_nonpassing(self):
        for status in ('filtered', 'not run', 'skipped', 'failed', 'error'):
            row = dict(self.row, status=status)
            with self.assertRaises(ValueError):
                self.check(row)
        for field, value in [('runnable', False), ('run_id', ''), ('platform', 'other'), ('name', 'other')]:
            with self.assertRaises(ValueError):
                self.check(dict(self.row, **{field: value}))

    def test_missing_duplicate_or_failed(self):
        for rows in ([], [self.row, self.row]):
            with self.assertRaises(ValueError):
                verify_report({'testsuites': rows}, 'qemu_cortex_m3', 'zarc.test', ['a'])
        for cases in ([], [self.row['testcases'][0]] * 2):
            with self.assertRaises(ValueError):
                self.check(dict(self.row, testcases=cases))
        row = copy.deepcopy(self.row)
        row['testcases'][0]['status'] = 'skipped'
        with self.assertRaises(ValueError):
            self.check(row)
        with self.assertRaises(ValueError):
            self.check(self.row, ('b',))


if __name__ == '__main__':
    unittest.main()
