# SPDX-License-Identifier: MIT
import hashlib
import json
import unittest
from engineering.tooling.governance.project_work_plan import day, parse_register, report, unique_object

RAW = ''.join(f'| {i:02} | Package {i} | Evidence |\n' for i in range(1, 19)).encode()
REV = 'a' * 40
DAY = day('2026-12-06')


def package(wp, **changes):
    return dict(wp=wp, owner='Lead', start='2026-12-06', target='2026-12-10',
                effort_hours=4, state='VERIFIED SCOPED', evidence='b' * 64) | changes


def plan(items):
    return dict(revision=REV, register_sha256=hashlib.sha256(RAW).hexdigest(), packages=items)


class ProjectPlanTests(unittest.TestCase):
    def evaluate(self, items):
        return report(RAW, plan(items), REV, DAY)

    def test_inventory_and_missing_inputs(self):
        result = self.evaluate([])
        self.assertEqual(len(result['packages']), 18)
        self.assertEqual(result['holds'], 18)
        self.assertEqual(result['acceptance'], 'NOT RUN')

    def test_dependencies_and_schedule(self):
        result = self.evaluate([package(3), package(4, start='2026-12-11', target='2026-12-12')])
        self.assertEqual(result['packages'][3]['status'], 'PLAN INPUTS PRESENT')
        self.assertIn('proposed start overlaps WP03 target', self.evaluate([package(3), package(4)])['packages'][3]['reasons'])
        self.assertEqual(self.evaluate([package(4)])['packages'][3]['missing_prerequisites'], [3])

    def test_missing_and_elapsed(self):
        row = self.evaluate([package(3, owner=None, effort_hours=None, start=None, target='2026-12-05', evidence=None)])['packages'][2]
        self.assertEqual(row['status'], 'HOLD')
        self.assertIn('claimed scoped verification lacks evidence', row['reasons'])
        self.assertIn('target elapsed; confirm status', row['reasons'])

    def test_external_gates_remain(self):
        result = self.evaluate([package(i) for i in range(1, 19)])
        for row in result['packages'][16:]:
            self.assertIn('external authorization or independent evidence required', row['reasons'])
            self.assertEqual(row['acceptance'], 'NOT RUN')

    def test_refusals(self):
        for items in ([package(3), package(3)], [package(19)], [package(3, effort_hours=True)],
                      [package(3, target='2026-12-01')], [package(3, state='ACCEPTED')], [package(3, evidence='bad')]):
            with self.subTest(items=items), self.assertRaises(ValueError):
                self.evaluate(items)
        with self.assertRaises(ValueError):
            report(RAW, plan([]) | {'revision': 'b' * 40}, REV, DAY)
        with self.assertRaises(ValueError):
            parse_register(RAW + RAW)
        with self.assertRaises(ValueError):
            json.loads('{"a":1,"a":2}', object_pairs_hook=unique_object)


if __name__ == '__main__':
    unittest.main()
