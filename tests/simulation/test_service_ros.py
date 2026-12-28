# SPDX-License-Identifier: Apache-2.0
from contextlib import contextmanager
import multiprocessing as mp
import os
from pathlib import Path
import socket
import subprocess
import unittest
from uuid import uuid4

from engineering.simulation.service_ros import ROSAdapter, ros_dependency, serve_ros


@contextmanager
def endpoint(domain, service):
    ctx = mp.get_context('spawn')
    ready, stop = ctx.Event(), ctx.Event()
    process = ctx.Process(target=serve_ros, args=(domain, service, ready, stop))
    process.start()
    try:
        if not ready.wait(12):
            raise RuntimeError('ROS endpoint unavailable')
        yield
    finally:
        stop.set()
        process.join(8)
        if process.is_alive():
            process.terminate()
            process.join(3)
        if process.exitcode != 0:
            raise RuntimeError('ROS endpoint failed')


class ROSService(unittest.TestCase):
    def unavailable(self, reason):
        if os.environ.get('ZARC_REQUIRE_NATIVE') == '1':
            self.fail(str(reason))
        self.skipTest(str(reason))

    def dependency(self):
        try:
            ros_dependency()
        except (ImportError, RuntimeError) as exc:
            self.unavailable(exc)

    def test_native_ros2_service(self):
        self.dependency()
        domain = 70 + int(uuid4().hex[:2], 16) % 30
        service = '/zarc_fixture_' + uuid4().hex
        with endpoint(domain, service):
            # Independently serialized generated ROS 2 IDL client, outside the adapter.
            import json
            from engineering.simulation.service_ros import node_for
            context, node, Exchange, executor = node_for(domain)
            raw = node.create_client(Exchange, service)
            try:
                self.assertTrue(raw.wait_for_service(timeout_sec=5))
                message = Exchange.Request()
                message.request_json = json.dumps({'wire': 1, 'op': 'hello',
                                                   'epoch': None, 'incarnation': None})
                result = raw.call_async(message)
                executor.spin_until_future_complete(result, timeout_sec=4)
                self.assertTrue(result.done())
                self.assertIs(json.loads(result.result().response_json)['ok'], True)
            finally:
                node.destroy_client(raw)
                executor.shutdown(timeout_sec=2)
                node.destroy_node()
                context.shutdown()
            client = ROSAdapter(domain, service)
            try:
                self.assertTrue(client.reconnect()['ok'])
                spec = dict(service='speed', major=1, minor=2)
                self.assertTrue(client.request('register', **spec)['ok'])
                self.assertEqual(client.request('discover')['services'], [spec])
                self.assertEqual(client.request('call', **spec, method='echo', value=7)['value'], 7)
                self.assertFalse(client.request('call', **{**spec, 'major': 2}, method='echo', value=7)['ok'])
                sub = client.request('subscribe', **spec, ttl=4)['subscription']
                self.assertTrue(client.request('advance', tick=2)['ok'])
                self.assertTrue(client.request('publish', **spec, value=9)['ok'])
                event, = client.request('poll', subscription=sub)['events']
                self.assertEqual((event['value'], event['stamp']['tick']), (9, 2))
                self.assertTrue(client.request('reset')['ok'])
                self.assertFalse(client.request('discover')['ok'])
                self.assertEqual(client.reconnect()['stamp']['epoch'], 2)
            finally:
                client.close()
                client.close()
                self.assertIsNone(client.incarnation)
                with self.assertRaises(RuntimeError):
                    client.reconnect()

    def test_provider_restart(self):
        self.dependency()
        domain = 70 + int(uuid4().hex[:2], 16) % 30
        service = '/zarc_fixture_' + uuid4().hex
        client = None
        try:
            with endpoint(domain, service):
                client = ROSAdapter(domain, service)
                old = client.reconnect()['incarnation']
            with endpoint(domain, service):
                self.assertFalse(client.request('reset')['ok'])
                self.assertIsNone(client.epoch)
                self.assertNotEqual(client.reconnect()['incarnation'], old)
                self.assertEqual(client.epoch, 1)
                self.assertEqual(client.request('reset')['stamp']['epoch'], 2)
        finally:
            if client is not None:
                client.close()

    def test_native_micro_ros_peer(self):
        self.dependency()
        agent = os.environ.get('ZARC_MICRO_ROS_AGENT', '')
        peer = os.environ.get('ZARC_MICRO_ROS_PEER', '')
        if not all(Path(p).is_file() and os.access(p, os.X_OK) for p in (agent, peer)):
            self.unavailable('provision exact micro-ROS Agent and compiled peer')
        domain = 70 + int(uuid4().hex[:2], 16) % 30
        service = '/zarc_fixture_' + uuid4().hex
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        env = dict(os.environ, ROS_DOMAIN_ID=str(domain), ROS_AUTOMATIC_DISCOVERY_RANGE='LOCALHOST')
        # Agent is a dedicated trusted local fixture; require isolated test network.
        with endpoint(domain, service):
            native = subprocess.Popen([agent, 'udp4', '--port', str(port)], env=env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                run = subprocess.run([peer, str(port), str(domain), service], env=env,
                                     capture_output=True, timeout=30, check=True)
                self.assertIn(b'ZARC_MICRO_SERVICE_PASS', run.stdout)
                client = ROSAdapter(domain, service)
                try:
                    client.reconnect()
                    self.assertIn(dict(service='micro-speed', major=1, minor=0), client.request('discover')['services'])
                finally:
                    client.close()
            finally:
                native.terminate()
                try:
                    native.wait(5)
                except subprocess.TimeoutExpired:
                    native.kill()
                    native.wait(5)


if __name__ == '__main__':
    unittest.main()
