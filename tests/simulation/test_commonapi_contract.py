# SPDX-License-Identifier: MIT
import unittest
from engineering.simulation.commonapi_contract import Deployment


class DeploymentTests(unittest.TestCase):
    def test_versions_and_members(self):
        d = Deployment('zarc.Fixture', 0x1234, 1, 1, 2,
                       (('echo', 1),), (('sample', 0x8001),))
        args = dict(interface='zarc.Fixture', service=0x1234, instance=1,
                    major=1, minor=2, member='echo')
        self.assertEqual(d.resolve(**args), 1)
        self.assertEqual(d.resolve(**(args | dict(member='sample', event=True))), 0x8001)
        for change in (dict(major=2), dict(minor=3), dict(instance=2),
                       dict(member='sample'), dict(event=True)):
            with self.assertRaises(ValueError):
                d.resolve(**(args | change))
        with self.assertRaises(ValueError):
            Deployment('zarc.Fixture', 1, 1, 1, 0, (('a', 1), ('b', 1)), ())
