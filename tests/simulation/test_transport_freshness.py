# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.transport_freshness import Clock, Correlation, Observation, assess


class TransportFreshnessTests(unittest.TestCase):
    def setUp(self):
        self.p=Clock('producer',1)
        self.r=Clock('receiver',3)
        self.c=Correlation(self.p,self.r,7,1000,2000,2,10000,3000)

    def check(self, tick=1100, rx=2110, epoch=7, producer=None, receiver=None,
              correlation=True, quality='VALID', age=20, uncertainty=10):
        return assess(Observation(producer or self.p,epoch,tick,quality),
                      receiver or self.r,rx,self.c if correlation else None,
                      max_age_ns=age,max_uncertainty_ns=uncertainty)

    def test_independent_clocks_drift_and_bounds(self):
        valid=self.check()
        self.assertEqual((valid.state,valid.age_lower_ns,valid.age_upper_ns,valid.uncertainty_ns),
                         ('VALID',7,13,3))
        self.assertEqual(self.check(rx=2124).state,'STALE')
        self.assertEqual(self.check(rx=2120).reason,'AGE_INCONCLUSIVE')
        self.assertEqual(self.check(rx=2090).state,'INVALID')
        self.assertEqual(self.check(uncertainty=2).reason,'UNCERTAINTY_BOUND')
        self.assertEqual(self.check(tick=1099,rx=2110).uncertainty_ns,3)

    def test_restart_unknown_sync_and_expiry(self):
        for result in (self.check(producer=Clock('producer',2)),
                       self.check(receiver=Clock('receiver',4)),
                       self.check(epoch=8),self.check(correlation=False),
                       self.check(rx=3001),self.check(tick=999),
                       self.check(quality='UNAVAILABLE')):
            self.assertEqual(result.state,'UNAVAILABLE')
        self.assertEqual(self.check(rx=3001).reason,'CORRELATION_EXPIRED_OR_NOT_ESTABLISHED')
        self.assertEqual(self.check(correlation=False).reason,'NO_CORRELATION')
        self.assertEqual(self.check(producer=Clock('other',1)).reason,'CLOCK_OR_EPOCH_MISMATCH')

if __name__ == "__main__":
    unittest.main()
