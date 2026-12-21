# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.platform.processor_domains import Composition,Domain,Resource,KINDS


class ProcessorDomainTests(unittest.TestCase):
    def setUp(self):
        self.a=Domain('a','1','a'*64,())
        self.b=Domain('b','2','b'*64,(('a','1'),))
        self.c=Domain('c','3','c'*64,())
        self.resources=tuple(Resource(k,k+'-'+d.id,d.id) for d in (self.a,self.b,self.c) for k in KINDS)

    def make(self):
        return Composition('r1',(self.a,self.b,self.c),self.resources)

    def boot(self,p,d):
        return p.initialize(d.id,version=d.firmware_version,image_sha256=d.image_sha256,
                            evidence_sha256='e'*64,trusted=True)

    def test_independent_restart_and_compatibility(self):
        p=self.make()
        with self.assertRaises(ValueError):
            self.boot(p,self.b)
        a,b,c=self.boot(p,self.a),self.boot(p,self.b),self.boot(p,self.c)
        self.assertTrue(p.available('b',b))
        self.assertTrue(p.lose('a',a,trusted=True))
        self.assertFalse(p.available('b',b))
        self.assertTrue(p.available('c',c))
        a2=self.boot(p,self.a)
        self.assertFalse(p.available('a',a))
        self.assertTrue(p.available('a',a2))
        self.assertFalse(p.available('b',b))
        self.assertFalse(p.lose('a',a,trusted=True))
        with self.assertRaises(ValueError):
            p.initialize('b',version='wrong',image_sha256='b'*64,evidence_sha256='e'*64,trusted=True)
        b2=self.boot(p,self.b)
        self.assertEqual(b2,b+1)
        self.assertFalse(p.available('b',b))
        self.assertTrue(p.available('b',b2))
        self.assertTrue(p.available('c',c))
        p.manifest['domains'].clear()
        p.report()['domains']['b']['dependency_epochs'].clear()
        self.assertTrue(p.available('b',b2))
        self.assertEqual(self.make().manifest_sha256,p.manifest_sha256)

    def test_unresolved_ownership_and_dependencies(self):
        for domains,resources in (
            ((self.a,Domain('b','2','b'*64,(('a','2'),)),self.c),self.resources),
            ((self.a,self.b,self.c),self.resources[:-1]),
            ((self.a,self.b,self.c),self.resources+(Resource('dma','dma-a','c'),))):
            with self.assertRaises(ValueError):
                Composition('r1',domains,resources)

    def test_transitive_dependency_reinitialization(self):
        c=Domain('c','3','c'*64,(('b','2'),))
        p=Composition('r1',(self.a,self.b,c),self.resources)
        a,b,ce=self.boot(p,self.a),self.boot(p,self.b),self.boot(p,c)
        self.assertTrue(p.available('c',ce))
        self.assertTrue(p.lose('a',a,trusted=True))
        self.assertFalse(p.available('b',b))
        self.assertFalse(p.available('c',ce))
        a2=self.boot(p,self.a)
        self.assertTrue(p.available('a',a2))
        with self.assertRaises(ValueError):
            self.boot(p,c)
        b2=self.boot(p,self.b)
        self.assertTrue(p.available('b',b2))
        self.assertFalse(p.available('c',ce))
        ce2=self.boot(p,c)
        self.assertEqual(ce2,ce+1)
        self.assertFalse(p.available('c',ce))
        self.assertTrue(p.available('c',ce2))

    def test_cycle_and_canonical_manifest(self):
        a=Domain('a','1','a'*64,(('b','2'),))
        with self.assertRaisesRegex(ValueError,'cyclic initialization dependency'):
            Composition('r1',(a,self.b,self.c),self.resources)
        reordered=Composition('r1',(self.c,self.b,self.a),tuple(reversed(self.resources)))
        self.assertEqual(self.make().manifest,reordered.manifest)
        self.assertEqual(self.make().manifest_sha256,reordered.manifest_sha256)
        self.assertNotEqual(self.make().manifest_sha256,
                            Composition('r2',(self.a,self.b,self.c),self.resources).manifest_sha256)

    def failover_composition(self):
        return Composition('r1',(self.a,self.b,self.c),self.resources,standbys=(('a','c'),))

    def test_failover_transfers_ownership_and_leaves_state_non_actuating(self):
        p=self.failover_composition()
        a,b,c=self.boot(p,self.a),self.boot(p,self.b),self.boot(p,self.c)
        self.assertTrue(p.available('c',c))
        self.assertTrue(p.lose('a',a,trusted=True))
        result=p.failover('a',trusted=True)
        self.assertEqual(result['primary'],'a')
        self.assertEqual(result['standby'],'c')
        self.assertEqual(result['transferred_resources'],len(KINDS))
        self.assertEqual(result['standby_state'],'NON_ACTUATING')
        self.assertEqual(result['acceptance'],'NOT RUN')
        self.assertFalse(p.available('c',c))
        ownership={(row['kind'],row['id']):row['owner'] for row in p.report()['current_ownership']}
        self.assertEqual(ownership[('dma','dma-a')],'c')
        self.assertEqual(ownership[('dma','dma-c')],'c')
        self.assertEqual(ownership[('dma','dma-b')],'b')
        self.assertEqual(p.report()['failovers'],1)
        c2=self.boot(p,self.c)
        self.assertTrue(p.available('c',c2))
        report=p.report()
        report['current_ownership'].clear()
        self.assertEqual(len(p.report()['current_ownership']),3*len(KINDS))

    def test_failover_requires_trusted_declared_and_lost_primary(self):
        p=self.failover_composition()
        a,b,c=self.boot(p,self.a),self.boot(p,self.b),self.boot(p,self.c)
        with self.assertRaises(ValueError):
            p.failover('a',trusted=False)
        with self.assertRaises(ValueError):
            p.failover('b',trusted=True)
        with self.assertRaises(ValueError):
            p.failover('missing',trusted=True)
        with self.assertRaises(ValueError):
            p.failover('a',trusted=True)
        self.assertTrue(p.lose('a',a,trusted=True))
        p.failover('a',trusted=True)
        with self.assertRaises(ValueError):
            p.failover('a',trusted=True)
        self.assertEqual(p.report()['failovers'],1)

    def test_failover_allocation_validation(self):
        for standbys in (
            (('a','a'),), (('a','missing'),), (('missing','c'),),
            (('a','c'),('a','b')), (('a','c'),('b','c')),
            (('a','b'),('b','a')), (('a','b'),('b','c'),('c','a')),
            [('a','c')], 'ac', (None,),
        ):
            with self.subTest(standbys=standbys):
                with self.assertRaises(ValueError):
                    Composition('r1',(self.a,self.b,self.c),self.resources,standbys=standbys)
        chained=Composition('r1',(self.a,self.b,self.c),self.resources,
                            standbys=(('a','b'),('b','c')))
        self.assertEqual(chained.report()['failovers'],0)

    def test_failover_without_declaration_is_refused(self):
        p=self.make()
        a=self.boot(p,self.a)
        self.assertTrue(p.lose('a',a,trusted=True))
        with self.assertRaises(ValueError):
            p.failover('a',trusted=True)
        self.assertEqual(p.report()['failovers'],0)

if __name__ == "__main__":
    unittest.main()
