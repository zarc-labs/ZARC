# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.commonapi_contract import Deployment


class DeploymentTests(unittest.TestCase):
    def test_versions_and_members(self):
        d = Deployment('zarc.Fixture', 0x1234, 1, 1, 2,
                       (('echo', 1),), (('sample', 0x8001),))
        args = dict(interface='zarc.Fixture', service=0x1234, instance=1,
                    major=1, minor=2, member='echo')
        self.assertEqual(d.resolve(**args), 1)
        self.assertEqual(d.resolve(**(args | dict(member='sample', event=True))), 0x8001)
        for change in (dict(major=2), dict(minor=3), dict(instance=2),
                       dict(member='sample'), dict(event=True)):
            with self.assertRaises(ValueError):
                d.resolve(**(args | change))
        with self.assertRaises(ValueError):
            Deployment('zarc.Fixture', 1, 1, 1, 0, (('a', 1), ('b', 1)), ())


    def test_deployment_proxy_actual_someip_socket(self):
        import multiprocessing as mp
        from engineering.simulation.commonapi_contract import FixtureProxy
        from engineering.simulation.service_someip import endpoint
        ctx = mp.get_context('spawn')
        ready, send = ctx.Pipe(False)
        stop = ctx.Event()
        peer = ctx.Process(target=endpoint, args=(send, stop))
        peer.start()
        send.close()
        try:
            self.assertTrue(ready.poll(4))
            _, rpcport = ready.recv()
            proxy = FixtureProxy(Deployment('zarc.Fixture', 0x1234, 1, 1, 2,
                                            (('echo', 1),), (('sample', 0x8001),)), rpcport)
            self.assertEqual(proxy.echo(42, minor=2), 42)
            self.assertEqual(proxy.echo(0xffffffff, minor=1), 0xffffffff)
            with self.assertRaises(ValueError):
                proxy.echo(42, minor=3)
            with self.assertRaises(ValueError):
                FixtureProxy(Deployment('zarc.Fixture', 0x1234, 2, 1, 2,
                                        (('echo', 1),), ()), rpcport)
        finally:
            ready.close()
            stop.set()
            peer.join(5)
            if peer.is_alive():
                peer.terminate()
                peer.join(3)
        self.assertEqual(peer.exitcode, 0)

if __name__ == "__main__":
    unittest.main()
