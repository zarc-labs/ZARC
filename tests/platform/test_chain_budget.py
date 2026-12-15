# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.platform.chain_budget import Chain,Stage,Point,Span


class ChainBudgetTests(unittest.TestCase):
    def setUp(self):
        self.chain=Chain('lighting','r1',(Stage('sensor','execution',20,30),
            Stage('network','communication',20,55),Stage('service','service',20,80)),
            response_ns=70,freshness_ns=80)

    def point(self,n,epoch=1,u=1):
        return Point('sim-clock',epoch,n,u)

    def trace(self,end=155,epoch=1):
        p=self.point
        return (Span('sensor','run',p(100),p(110),'VALID'),
                Span('network','run',p(115),p(130),'VALID'),
                Span('service','run',p(135),p(end,epoch),'VALID'))

    def test_nominal_and_degraded_chain(self):
        result=self.chain.evaluate('run',self.point(95),self.trace())
        self.assertEqual(result['status'],'UNAVAILABLE') # 20 +/- 2 straddles the stage limit
        result=self.chain.evaluate('run',self.point(95),self.trace(end=152))
        self.assertEqual(result['status'],'WITHIN_BUDGET')
        self.assertEqual(result['response_bounds_ns'],(50,54))
        self.assertEqual(self.chain.evaluate('run',self.point(95),self.trace(end=170))['status'],'EXCEEDED')
        self.assertEqual(self.chain.evaluate('run',self.point(95),self.trace(epoch=2))['status'],'UNAVAILABLE')
        self.assertEqual(self.chain.evaluate('run',self.point(95),self.trace()[:2])['status'],'UNAVAILABLE')

    def test_allocation_and_correlation_refusals(self):
        with self.assertRaises(ValueError):
            Chain('bad','r1',(Stage('a','execution',10,10),),response_ns=9,freshness_ns=10)
        with self.assertRaises(ValueError):
            self.chain.evaluate('other',self.point(95),self.trace())
        with self.assertRaises(ValueError):
            self.chain.evaluate('run',self.point(95),self.trace()+self.trace()[:1])

    def test_causality_is_not_inferred_from_overlapping_uncertainty(self):
        p=self.point
        original=self.trace(end=152)
        overlap=(original[0],Span('network','run',p(111),p(125),'VALID'),original[2])
        result=self.chain.evaluate('run',p(95),overlap)
        self.assertEqual(result['status'],'UNAVAILABLE')
        self.assertEqual(result['stages'][1]['predecessor_order'],'UNAVAILABLE')
        reversed_trace=(original[0],Span('network','run',p(107),p(125),'VALID'),original[2])
        result=self.chain.evaluate('run',p(95),reversed_trace)
        self.assertEqual(result['status'],'INVALID')

    def test_source_must_precede_execution(self):
        result=self.chain.evaluate('run',self.point(101),self.trace(end=152))
        self.assertEqual(result['status'],'UNAVAILABLE')
        self.assertEqual(result['stages'][0]['source_order'],'UNAVAILABLE')
        result=self.chain.evaluate('run',self.point(104),self.trace(end=152))
        self.assertEqual(result['status'],'INVALID')

    def test_uncertain_internal_order_and_exact_boundary(self):
        p=self.point
        trace=self.trace(end=152)
        uncertain=(Span('sensor','run',p(100),p(101),'VALID'),*trace[1:])
        self.assertEqual(self.chain.evaluate('run',p(95),uncertain)['status'],'UNAVAILABLE')
        exact=(Span('sensor','run',p(100,u=0),p(110,u=0),'VALID'),
               Span('network','run',p(110,u=0),p(130,u=0),'VALID'),
               Span('service','run',p(130,u=0),p(150,u=0),'VALID'))
        self.assertEqual(self.chain.evaluate('run',p(100,u=0),exact)['status'],'WITHIN_BUDGET')

if __name__ == "__main__":
    unittest.main()
