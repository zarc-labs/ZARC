# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import re
import unittest

from engineering.simulation.service_someip import SERVICE, INSTANCE, MAJOR, MINOR, METHOD


class DeploymentFiles(unittest.TestCase):
    def test_consistent_local_fixture_allocation(self):
        root = Path(__file__).resolve().parents[2] / 'src/runtime/core/bindings/commonapi'
        idl = (root / 'Fixture.fidl').read_text(encoding='utf-8')
        depl = (root / 'Fixture.fdepl').read_text(encoding='utf-8')
        config = json.loads((root / 'vsomeip.json').read_text(encoding='utf-8'))
        self.assertRegex(idl, rf'version\s*\{{\s*major {MAJOR} minor {MINOR}\s*\}}')
        self.assertIn(f'SomeIpServiceID = {SERVICE}', depl)
        self.assertIn(f'SomeIpMethodID = {METHOD}', depl)
        instance = re.search(r'instance zarc\.protocol\.Fixture\s*\{([^{}]*)\}', depl)
        self.assertIsNotNone(instance)
        self.assertIn(f'SomeIpInstanceID = {INSTANCE}', instance[1])
        self.assertIn('SomeIpUnicastAddress = "127.0.0.1"', instance[1])
        self.assertIn('SomeIpUnreliableUnicastPort = 30591', instance[1])
        self.assertEqual(config['unicast'], '127.0.0.1')
        service, = config['services']
        self.assertEqual(int(service['service'], 16), SERVICE)
        self.assertEqual(int(service['instance'], 16), INSTANCE)
        self.assertEqual(int(service['unreliable']), 30591)
        self.assertEqual(config['service-discovery']['enable'], 'false')

if __name__ == "__main__":
    unittest.main()
