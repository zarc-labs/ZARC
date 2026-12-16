# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.provider_session import ProviderSession


class LiveStimulusTests(unittest.TestCase):
    def test_live_functional_input(self):
        s=ProviderSession()
        s.configure("functional",{"ecus":[{"id":"body","isa":"arm","memory_bytes":64,
                                           "peripherals":{"lamp":"gpio"}}]})
        with self.assertRaises(ValueError):
            s.live_stimulus("body","lamp",1)
        s.start()
        self.assertEqual(s.live_stimulus("body","lamp",1)["observation"]["provider_observation"]["values"]["body"]["lamp"],1)
        with self.assertRaises(ValueError):
            s.live_stimulus("body","lamp",2)
        self.assertEqual(s.live_stimulus("body","lamp",0)["observation"]["provider_observation"]["tick"],2)
        s.stop()
        with self.assertRaises(ValueError):
            s.live_stimulus("body","lamp",1)

if __name__ == "__main__":
    unittest.main()
