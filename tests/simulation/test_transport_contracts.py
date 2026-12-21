# SPDX-License-Identifier: Apache-2.0
import unittest
from unittest.mock import patch
from engineering.simulation import transport_contracts as tc
from engineering.simulation.transport_contracts import contracts, publish, admit, conformance
from engineering.simulation.protocol_runtime import PROVIDERS, OPERATIONS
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

    def test_conformance_covers_every_selected_binding(self):
        result=conformance()
        self.assertEqual(result['schema'],'zarc.host-transport-conformance/1')
        self.assertEqual({(c['id'],c['version']) for c in result['contracts']},set(PROVIDERS))
        for c in result['contracts']:
            self.assertEqual(c['status'],'DECLARED_CONFORMANT')
            self.assertEqual(c['operations'],sorted(OPERATIONS))
            self.assertEqual(c['failure_mapping']['timeout'],
                             'UNKNOWN_SESSION_INVALIDATED_NO_RETRY')
            self.assertEqual(c['max_logical_bytes'],MAX_FRAME)
        self.assertEqual(result['measured_provider_resource_bounds'],'NOT RUN')
        self.assertEqual(result['production_transport_conformance'],'NOT RUN')
        self.assertEqual(result['acceptance'],'NOT RUN')

    def test_corrupted_declarations_fail_conformance(self):
        good=dict(tc.DETAILS)
        for index in (0,1,2):
            broken=dict(good)
            entry=list(good['unix-stream'])
            entry[index]='CORRUPTED_DECLARATION'
            broken['unix-stream']=tuple(entry)
            with self.subTest(index=index), patch('engineering.simulation.transport_contracts.DETAILS',broken):
                with self.assertRaises(ValueError):
                    conformance()
        duplicate=tc.FAILURES+(('timeout','REFUSED_BEFORE_OPEN'),)
        with patch('engineering.simulation.transport_contracts.FAILURES',duplicate):
            with self.assertRaisesRegex(ValueError,'duplicate failure mapping'):
                conformance()
        invented=tuple((name,'INVENTED_OUTCOME' if name=='reset' else outcome)
                       for name,outcome in tc.FAILURES)
        with patch('engineering.simulation.transport_contracts.FAILURES',invented):
            with self.assertRaisesRegex(ValueError,'bounded outcome vocabulary'):
                conformance()

if __name__ == "__main__":
    unittest.main()
