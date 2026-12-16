# SPDX-License-Identifier: Apache-2.0
import unittest
from unittest.mock import patch
from engineering.simulation.transport_contracts import contracts, publish, admit
from engineering.simulation.protocol_runtime import PROVIDERS
from engineering.simulation.service_ipc import MAX_FRAME


class TransportContractsTests(unittest.TestCase):
    def test_every_registered_host_provider_has_explicit_contract(self):
        values=contracts()
        self.assertEqual({(c.id,c.version) for c in values},set(PROVIDERS))
        for c in values:
            self.assertTrue(c.ordering and c.delivery and c.backpressure)
            self.assertEqual(dict(c.failure_mapping)['timeout'],'UNKNOWN_SESSION_INVALIDATED_NO_RETRY')
            self.assertEqual(admit(c.id,c.version,('discover',),MAX_FRAME),c)
        self.assertEqual(publish()['acceptance'],'NOT RUN')
        detached=publish()
        detached['contracts'].clear()
        self.assertEqual(len(publish()['contracts']),len(PROVIDERS))

    def test_unallocated_or_undeclared_provider_refusal(self):
        id,version=next(iter(PROVIDERS))
        for args in ((id,'unsupported',('discover',),1),
                     (id,version,('unsupported',),1),
                     (id,version,('discover',),MAX_FRAME+1),
                     (id,version,('discover','discover'),1),
                     (id,version,(['discover'],),1),
                     (id,version,({'discover': True},),1),
                     (id,version,(True,),1),
                     (id,version,('discover',),True),
                     ([],version,('discover',),1),
                     (id,[],('discover',),1)):
            with self.assertRaises(ValueError):
                admit(*args)
        with patch('engineering.simulation.transport_contracts.PROVIDERS',{**PROVIDERS,('unknown','1'):None}):
            with self.assertRaises(ValueError):
                contracts()

if __name__ == "__main__":
    unittest.main()
