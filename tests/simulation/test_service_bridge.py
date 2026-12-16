# SPDX-License-Identifier: Apache-2.0
import sys
import multiprocessing as mp
from multiprocessing.shared_memory import SharedMemory
import unittest
from engineering.simulation.service_bridge import MailboxAdapter, SIZE, SLOT, read_slot, serve_mailbox, write_slot
from engineering.simulation.service_web import HTTPAdapter, serve_http


class SharedMemoryService(unittest.TestCase):
    @unittest.skipIf(sys.platform == 'win32', 'Unix socket IPC not available on Windows')
    def test_cross_transport_authority(self):
        ctx = mp.get_context('spawn')
        ready, send = ctx.Pipe(False)
        http_stop, bridge_stop = ctx.Event(), ctx.Event()
        request, response, bridge_ready = ctx.Event(), ctx.Event(), ctx.Event()
        memory = SharedMemory(create=True, size=SIZE)
        http = ctx.Process(target=serve_http, args=(send, http_stop))
        bridge = None
        http.start()
        send.close()
        try:
            self.assertTrue(ready.poll(5))
            port = ready.recv()
            bridge = ctx.Process(target=serve_mailbox, args=(memory.name, port, request, response, bridge_ready, bridge_stop))
            bridge.start()
            self.assertTrue(bridge_ready.wait(5))
            producer = HTTPAdapter(port)
            consumer = MailboxAdapter(memory, request, response, timeout=2)
            producer.reconnect()
            consumer.reconnect()
            spec = dict(service='speed', major=1, minor=2)
            self.assertTrue(producer.request('register', **spec)['ok'])
            self.assertEqual(consumer.request('discover')['services'], [spec])
            self.assertFalse(consumer.exchange(dict(wire=2, op='reset', epoch=1))['ok'])
            self.assertEqual(consumer.request('discover')['services'], [spec])
            self.assertEqual(consumer.request('call', **spec, method='echo', value=71)['value'], 71)
            sub = consumer.request('subscribe', **spec, ttl=4)['subscription']
            self.assertTrue(producer.request('advance', tick=2)['ok'])
            self.assertTrue(producer.request('publish', **spec, value=13)['ok'])
            event, = consumer.request('poll', subscription=sub)['events']
            self.assertEqual(event['value'], 13)
            self.assertEqual(event['stamp']['tick'], 2)
            self.assertTrue(consumer.request('reset')['ok'])
            self.assertFalse(producer.request('discover')['ok'])
            self.assertEqual(producer.reconnect()['stamp']['epoch'], 2)
            self.assertEqual(consumer.reconnect()['stamp']['epoch'], 2)
            bridge_stop.set()
            request.set()
            bridge.join(5)
            self.assertEqual(bridge.exitcode, 0)
            consumer.timeout = .1
            with self.assertRaises(TimeoutError):
                consumer.request('discover')
            with self.assertRaises(RuntimeError):
                consumer.reconnect()
        finally:
            ready.close()
            http_stop.set()
            bridge_stop.set()
            request.set()
            for proc in (bridge, http):
                if proc is None:
                    continue
                proc.join(5)
                if proc.is_alive():
                    proc.terminate()
                    proc.join(3)
            memory.close()
            memory.unlink()
        self.assertEqual(http.exitcode, 0)
        with self.assertRaises(FileNotFoundError):
            SharedMemory(name=memory.name)

    def test_slot_bounds_and_sequence(self):
        memory = SharedMemory(create=True, size=SIZE)
        try:
            write_slot(memory, SLOT, 1, {'ok': True})
            self.assertEqual(read_slot(memory, SLOT, 1), {'ok': True})
            with self.assertRaises(ValueError):
                read_slot(memory, SLOT, 2)
            with self.assertRaises(ValueError):
                write_slot(memory, SLOT, 2, {'value': 'x' * 8192})
            self.assertEqual(read_slot(memory, SLOT, 1), {'ok': True})
        finally:
            memory.close()
            memory.unlink()


if __name__ == '__main__':
    unittest.main()
