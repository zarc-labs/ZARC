# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import unittest
from engineering.tooling.governance.project_work_plan import day, parse_register, parse_sequence, report, unique_object

RAW = ''.join(f'| {i:02} | Package {i} | Evidence |\n' for i in range(1, 19)).encode()
DEPS = {1: tuple(range(2, 17)), 2: (), 3: (), 4: (3,), 5: (4,), 6: (3, 7, 9), 7: (3,),
        8: (4, 7), 9: (3,), 10: (5, 8), 11: (4, 8), 12: (8, 10), 13: (4, 7),
        14: (3, 5, 9), 15: (5, 9, 14), 16: (5, 7, 8), 17: (1,), 18: (1,)}
ROLES = {1: 'C', 2: 'C', 3: 'C', 4: 'A', 5: 'A', 6: 'B', 7: 'A', 8: 'A', 9: 'C',
         10: 'A', 11: 'A', 12: 'B', 13: 'B', 14: 'C', 15: 'C', 16: 'A',
         17: 'External', 18: 'External'}
REV = 'a' * 40
DAY = day('2026-12-06')


def sequence_text(deps=None, roles=None):
    deps = DEPS if deps is None else deps
    roles = ROLES if roles is None else roles
    return ('wp,dependencies,proposed_role\n' + ''.join(
        f'{i:02},{";".join(f"{d:02}" for d in deps[i]) or "-"},{roles[i]}\n'
        for i in sorted(deps))).encode()


SEQUENCE = sequence_text()


def evidence(*entries):
    return dict(revision=REV, entries=list(entries))


def validated(wp, **changes):
    return dict(wp=wp, digest='b' * 64, verified_by='Reviewer', verified_on='2026-12-05') | changes


def package(wp, **changes):
    return dict(wp=wp, owner='Lead', start='2026-12-06', target='2026-12-10',
                effort_hours=4, state='VERIFIED SCOPED', evidence='b' * 64) | changes


def plan(items):
    return dict(revision=REV, register_sha256=hashlib.sha256(RAW).hexdigest(), packages=items)


class ProjectPlanTests(unittest.TestCase):
    def evaluate(self, items, register=None, sequence=SEQUENCE):
        return report(RAW, sequence, plan(items), register or evidence(), REV, DAY)

    def test_inventory_and_missing_inputs(self):
        result = self.evaluate([])
        self.assertEqual(len(result['packages']), 18)
        self.assertEqual(result['holds'], 18)
        self.assertEqual(result['acceptance'], 'NOT RUN')

    def test_dependencies_and_schedule(self):
        result = self.evaluate([package(3), package(4, start='2026-12-11', target='2026-12-12')],
                               evidence(validated(3)))
        self.assertEqual(result['packages'][3]['status'], 'PLAN INPUTS PRESENT')
        self.assertEqual(result['packages'][3]['proposed_dependencies'], [3])
        overlap = self.evaluate([package(3), package(4)], evidence(validated(3)))
        self.assertIn('proposed start overlaps WP03 target', overlap['packages'][3]['reasons'])
        self.assertEqual(self.evaluate([package(4)])['packages'][3]['missing_prerequisites'], [3])

    def test_missing_and_elapsed(self):
        row = self.evaluate([package(3, owner=None, effort_hours=None, start=None,
                                     target='2026-12-05', evidence=None)])['packages'][2]
        self.assertEqual(row['status'], 'HOLD')
        self.assertIn('claimed scoped verification lacks evidence', row['reasons'])
        self.assertIn('target elapsed; confirm status', row['reasons'])

    def test_external_gates_remain(self):
        result = self.evaluate([package(i) for i in range(1, 19)],
                               evidence(*[validated(i) for i in range(1, 19)]))
        for row in result['packages'][16:]:
            self.assertIn('external authorization or independent evidence required', row['reasons'])
            self.assertEqual(row['acceptance'], 'NOT RUN')

    def test_prerequisite_evidence_must_be_independently_validated(self):
        unmet = self.evaluate([package(3), package(4)])['packages'][3]
        self.assertEqual(unmet['status'], 'HOLD')
        self.assertEqual(unmet['prerequisite_readiness'][0]['reason'],
                         'prerequisite evidence not independently validated')
        self_verified = self.evaluate([package(3), package(4)], evidence(validated(3, verified_by='Lead')))
        self.assertEqual(self_verified['packages'][3]['prerequisite_readiness'][0]['reason'],
                         'prerequisite evidence verified by its own owner')
        unnamed = self.evaluate([package(3, owner=None), package(4)], evidence(validated(3)))
        self.assertEqual(unnamed['packages'][3]['prerequisite_readiness'][0]['reason'],
                         'prerequisite owner not recorded')
        mismatched = self.evaluate([package(3), package(4)], evidence(validated(3, digest='c' * 64)))
        self.assertEqual(mismatched['packages'][3]['prerequisite_readiness'][0]['reason'],
                         'validated digest differs from declared digest')
        unverified = self.evaluate([package(3, state='IN PROGRESS'), package(4)], evidence(validated(3)))
        self.assertEqual(unverified['packages'][3]['prerequisite_readiness'][0]['reason'],
                         'prerequisite not verified: IN PROGRESS')

    def test_sequence_register_controls_the_graph(self):
        with self.assertRaisesRegex(ValueError, 'dependency cycle'):
            parse_sequence(sequence_text(DEPS | {3: (5,)}))
        with self.assertRaisesRegex(ValueError, 'outside the register'):
            parse_sequence(sequence_text(DEPS | {3: (99,)}))
        with self.assertRaisesRegex(ValueError, 'depends on itself'):
            parse_sequence(sequence_text(DEPS | {3: (3,)}))
        with self.assertRaisesRegex(ValueError, 'proposed role'):
            parse_sequence(sequence_text(roles=ROLES | {3: 'D'}))
        with self.assertRaisesRegex(ValueError, 'duplicate sequence package'):
            parse_sequence(SEQUENCE + b'03,-,C\n')
        with self.assertRaisesRegex(ValueError, 'sequence header'):
            parse_sequence(b'wp,deps,role\n01,-,C\n')
        partial = {key: value for key, value in DEPS.items() if key != 18}
        with self.assertRaisesRegex(ValueError, 'inventory changed'):
            self.evaluate([], sequence=sequence_text(
                partial, {key: value for key, value in ROLES.items() if key != 18}))

    def test_refusals(self):
        for items in ([package(3), package(3)], [package(19)], [package(3, effort_hours=True)],
                      [package(3, target='2026-12-01')], [package(3, state='ACCEPTED')],
                      [package(3, evidence='bad')]):
            with self.subTest(items=items), self.assertRaises(ValueError):
                self.evaluate(items)
        with self.assertRaises(ValueError):
            report(RAW, SEQUENCE, plan([]) | {'revision': 'b' * 40}, evidence(), REV, DAY)
        with self.assertRaises(ValueError):
            report(RAW, SEQUENCE, plan([]), evidence() | {'revision': 'b' * 40}, REV, DAY)
        with self.assertRaisesRegex(ValueError, 'after the report date'):
            self.evaluate([package(3, evidence='b' * 64)], evidence(validated(3, verified_on='2026-12-07')))
        with self.assertRaises(ValueError):
            self.evaluate([package(3)], evidence(validated(19)))
        with self.assertRaises(ValueError):
            self.evaluate([package(3)], evidence(validated(3), validated(3)))
        with self.assertRaises(ValueError):
            parse_register(RAW + RAW)
        with self.assertRaises(ValueError):
            json.loads('{"a":1,"a":2}', object_pairs_hook=unique_object)


if __name__ == '__main__':
    unittest.main()
