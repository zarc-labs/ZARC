# SPDX-License-Identifier: MIT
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

if __name__ == "__main__":
    unittest.main()
