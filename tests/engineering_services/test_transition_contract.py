# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.services.transition_contract import Lifecycle, Transition


class TransitionContractTests(unittest.TestCase):
    def make(self):
        return Lifecycle(('STOPPED','READY','FAULT'),(
            Transition('STOPPED','READY','owner',('resources','dependency'),5,'FAULT'),
            Transition('READY','STOPPED','owner',(),2,'FAULT'),
            Transition('FAULT','STOPPED','owner',('cleanup',),3,'FAULT'),
        ),'STOPPED')

    def test_valid_preconditions_authority_and_completion(self):
        s=self.make()
        self.assertEqual(s.begin('READY',principal='other',facts={}),('DENIED',None))
        self.assertEqual(s.begin('READY',principal='owner',facts={'resources':True}),('PRECONDITION',None))
        status,ticket=s.begin('READY',principal='owner',facts={'resources':True,'dependency':True})
        self.assertEqual(status,'ADMITTED')
        self.assertEqual(s.snapshot()['state'],'STOPPED')
        self.assertEqual(s.begin('READY',principal='owner',facts={}),('BUSY',None))
        self.assertEqual(s.observe(ticket,'COMPLETED',4,trusted=True),'OK')
        self.assertEqual(s.snapshot()['state'],'READY')
        self.assertEqual(s.begin('READY',principal='owner',facts={}),('INVALID_TRANSITION',None))
        _,ticket=s.begin('STOPPED',principal='owner',facts={})
        self.assertEqual(s.observe(ticket,'FAILED',5,trusted=True),'OK')
        self.assertEqual(s.snapshot()['state'],'FAULT')

    def test_deadline_and_stale_observation(self):
        s=self.make()
        _,first=s.begin('READY',principal='owner',facts={'resources':True,'dependency':True})
        self.assertEqual(s.observe(first,'COMPLETED',5,trusted=True),'STALE')
        self.assertEqual(s.snapshot()['state'],'FAULT')
        self.assertEqual(s.snapshot()['reason'],'TIMEOUT')
        _,second=s.begin('STOPPED',principal='owner',facts={'cleanup':True})
        self.assertEqual(s.observe(first,'COMPLETED',6,trusted=True),'STALE')
        self.assertEqual(s.snapshot()['pending']['ticket'],second)
        self.assertEqual(s.observe(second,'COMPLETED',7,trusted=True),'OK')
        self.assertEqual(s.snapshot()['state'],'STOPPED')
        with self.assertRaises(ValueError):
            s.advance(6,trusted=True)

if __name__ == "__main__":
    unittest.main()
