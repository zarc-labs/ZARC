# SPDX-License-Identifier: Apache-2.0
from dataclasses import replace
import json
import unittest

from engineering.simulation.protocol_admission import BindingProfile, BindingRegistry, BindingRequest


class BindingAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.profile = BindingProfile('p', '1', 'host', ('reader',), ('read',), 128, 'fixture')
        self.registry = BindingRegistry((self.profile,))
        self.request = BindingRequest('p', '1', 'host', 'reader', ('read',), 64)

    def test_exact_admission_and_json_inventory(self):
        self.assertEqual(self.registry.admit(self.request), self.profile)
        self.assertEqual(json.loads(json.dumps(self.registry.describe()))[0]['version'], '1')
        self.registry.describe()[0]['version'] = '2'
        self.assertEqual(self.registry.admit(self.request).version, '1')

    def test_identity_role_version_and_budget_refusal(self):
        for changes in ({'id': 'missing'}, {'version': '2'}, {'placement': 'native'},
                        {'role': 'writer'}, {'operations': ('write',)}, {'max_message_bytes': 129}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.registry.admit(replace(self.request, **changes))

    def test_bad_inventory_and_identity(self):
        for profiles in ((), (self.profile, self.profile), [self.profile], (None,)):
            with self.subTest(profiles=profiles), self.assertRaises(ValueError):
                BindingRegistry(profiles)
        for changes in ({'max_message_bytes': True}, {'id': 'p\x00'},
                        {'operations': ('read', 'read')}, {'roles': ('',)}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(self.profile, **changes)

    def test_distinct_edition_and_placement(self):
        v2 = replace(self.profile, version='2')
        native = replace(self.profile, placement='native')
        registry = BindingRegistry((native, v2, self.profile))
        self.assertEqual(registry.admit(replace(self.request, version='2')), v2)
        self.assertEqual(registry.admit(replace(self.request, placement='native')), native)
        self.assertEqual(len(registry.describe()), 3)

if __name__ == "__main__":
    unittest.main()
