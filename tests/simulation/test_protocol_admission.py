# SPDX-License-Identifier: Apache-2.0
from dataclasses import replace
import json
import unittest

from engineering.simulation.protocol_admission import (
    BindingProfile, BindingRegistry, BindingRequest, advertise, core_declarations, verify_peer)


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


class AdapterPeerTests(unittest.TestCase):
    """ZARC-CON-027: advertised adapter declaration and independent peer fixtures."""

    def setUp(self):
        self.core = BindingProfile('core.can', 'CORE-v1', 'host-native',
                                   ('reader',), ('read',), 128, 'mandatory-core')
        self.adapter = BindingProfile('canopen.local', 'CANopen-v2', 'host-loopback',
                                      ('client',), ('read', 'write'), 256, 'selected-sector')
        self.registry = BindingRegistry((self.core, self.adapter))

    def request(self, **changes):
        base = dict(id='canopen.local', version='CANopen-v2', placement='host-loopback',
                    role='client', operations=('read',), max_message_bytes=64)
        return BindingRequest(**{**base, **changes})

    def test_advertised_adapter_declaration_is_detached(self):
        declaration = advertise(self.adapter)
        self.assertEqual(declaration['schema'], 'zarc.binding-adapter-declaration/1')
        self.assertEqual((declaration['protocol'], declaration['protocol_version'],
                          declaration['placement']),
                         ('canopen.local', 'CANopen-v2', 'host-loopback'))
        self.assertEqual(declaration['operations'], ['read', 'write'])
        self.assertEqual(declaration['roles'], ['client'])
        self.assertEqual(declaration['authority'], 'CALLER_DECLARED_NOT_AUTHENTICATED')
        self.assertFalse(declaration['execution_authority'])
        self.assertEqual(declaration['acceptance'], 'NOT RUN')
        declaration['operations'].append('calibrate')
        self.assertEqual(advertise(self.adapter)['operations'], ['read', 'write'])
        with self.assertRaises(ValueError):
            advertise(None)

    def test_peer_normal_unavailable_and_mismatch_fixtures(self):
        before = self.registry.describe()
        cases = ((self.request(), 'NORMAL'),
                 (self.request(version='CANopen-v3'), 'VERSION_MISMATCH'),
                 (self.request(placement='native'), 'PLACEMENT_MISMATCH'),
                 (self.request(id='ros2.local'), 'UNAVAILABLE'),
                 (self.request(role='writer'), 'CAPABILITY_REFUSED'),
                 (self.request(max_message_bytes=512), 'CAPABILITY_REFUSED'))
        for request, outcome in cases:
            with self.subTest(outcome=outcome):
                report = verify_peer(self.registry, request)
                self.assertEqual(report['outcome'], outcome)
                self.assertEqual(report['authority'], 'CALLER_DECLARED_NOT_AUTHENTICATED')
                self.assertFalse(report['execution_authority'])
                self.assertEqual(report['acceptance'], 'NOT RUN')
                self.assertEqual(len(report['limitations']), 1)
        normal = verify_peer(self.registry, self.request())
        self.assertEqual(normal['profile']['protocol'], 'canopen.local')
        self.assertEqual(normal['advertised_placements'], ('host-loopback',))
        self.assertIsNone(verify_peer(self.registry, self.request(id='ros2.local'))['profile'])
        self.assertEqual(verify_peer(self.registry, self.request(version='CANopen-v3'))
                         ['advertised_versions'], ('CANopen-v2',))
        self.assertEqual(self.registry.describe(), before)
        with self.assertRaises(ValueError):
            verify_peer(self.registry, object())
        with self.assertRaises(ValueError):
            verify_peer(object(), self.request())

    def test_mandatory_core_is_unchanged_by_selected_adapter(self):
        before = core_declarations(BindingRegistry((self.core,)), core_ids=('core.can',))
        after = core_declarations(self.registry, core_ids=('core.can',))
        self.assertEqual(before, after)
        self.assertEqual(len(after), 1)
        self.assertEqual(after[0]['id'], 'core.can')
        self.assertEqual(verify_peer(self.registry, self.request())['outcome'], 'NORMAL')
        self.assertEqual(core_declarations(self.registry, core_ids=('core.can',)), before)
        for bad in ((), ('missing',), ('core.can', 3), 'core.can'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                core_declarations(self.registry, core_ids=bad)

if __name__ == "__main__":
    unittest.main()
