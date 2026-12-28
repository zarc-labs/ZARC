# SPDX-License-Identifier: Apache-2.0
from importlib.metadata import PackageNotFoundError
import multiprocessing as mp
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
from time import monotonic, sleep
import unittest
from uuid import uuid4

from engineering.simulation.service_mqtt import CACHE, Dedup, ProviderDedup, MQTTAdapter, mqtt_dependency, serve_mqtt
from engineering.simulation.service_ipc import decode, encode


class MQTTService(unittest.TestCase):
    def test_duplicate_window(self):
        state = Dedup()
        token = uuid4().hex.encode()
        raw = token + encode(dict(wire=1, op='reset', epoch=1))[4:]
        result = state.reply(raw)[1]
        self.assertEqual(decode(result)['stamp']['epoch'], 2)
        self.assertEqual(state.reply(raw)[1], result)
        self.assertFalse(decode(state.reply(token + encode(dict(wire=1, op='reset', epoch=2))[4:])[1])['ok'])
        self.assertEqual(state.registry.epoch, 2)
        for _ in range(CACHE + 1):
            state.reply(uuid4().hex.encode() + encode(dict(wire=1, op='hello', epoch=None))[4:])
        self.assertEqual(len(state.cache), CACHE)

    def test_provider_restart_refuses_stale_incarnation(self):
        old, new = ProviderDedup(), ProviderDedup()
        def request(provider, **fields):
            return decode(provider.reply(uuid4().hex.encode() + encode(fields)[4:])[1])
        handshake = request(old, wire=1, op='hello', epoch=None)
        self.assertTrue(handshake['ok'])
        stale = request(new, wire=1, op='reset', epoch=1,
                        incarnation=handshake['incarnation'])
        self.assertFalse(stale['ok'])
        self.assertEqual(new.registry.epoch, 1)
        fresh = request(new, wire=1, op='hello', epoch=None)
        self.assertNotEqual(handshake['incarnation'], fresh['incarnation'])
        self.assertTrue(request(new, wire=1, op='reset', epoch=1,
                                incarnation=fresh['incarnation'])['ok'])

    def test_native_broker_service(self):
        try:
            mqtt_dependency()
            broker = shutil.which('mosquitto')
            if not broker:
                raise RuntimeError('Mosquitto absent')
            help_text = subprocess.run([broker, '-h'], capture_output=True, text=True, timeout=5).stdout
            if 'mosquitto version 2.0.22' not in help_text:
                raise RuntimeError('selected Mosquitto version unavailable')
        except (PackageNotFoundError, RuntimeError) as exc:
            if os.environ.get('ZARC_REQUIRE_NATIVE') == '1':
                self.fail(str(exc))
            self.skipTest(str(exc))
        with tempfile.TemporaryDirectory() as root:
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            config = Path(root) / 'mosquitto.conf'
            config.write_text(f'listener {port} 127.0.0.1\nallow_anonymous true\npersistence false\nmax_packet_size 16384\nmax_queued_messages 8\n')
            native = subprocess.Popen([broker, '-c', str(config)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            process = None
            try:
                # TIMING-DEPENDENT: the sleep below is the retry back-off of a condition-driven wait
                # for an external Mosquitto process to bind its port, and monotonic() is that wait's
                # bound. No fake clock can make a real broker start listening.
                deadline = monotonic() + 5
                while monotonic() < deadline:
                    if native.poll() is not None:
                        self.fail('broker exited')
                    try:
                        with socket.create_connection(('127.0.0.1', port), timeout=.2):
                            break
                    except OSError:
                        sleep(.05)
                else:
                    self.fail('broker did not listen')
                ctx = mp.get_context('spawn')
                ready, stop = ctx.Event(), ctx.Event()
                namespace = uuid4().hex
                process = ctx.Process(target=serve_mqtt, args=(port, namespace, ready, stop))
                process.start()
                self.assertTrue(ready.wait(8))
                producer, consumer = MQTTAdapter(port, namespace), MQTTAdapter(port, namespace)
                producer.reconnect()
                consumer.reconnect()
                spec = dict(service='speed', major=1, minor=2)
                self.assertTrue(producer.request('register', **spec)['ok'])
                self.assertEqual(consumer.request('discover')['services'], [spec])
                self.assertEqual(consumer.request('call', **spec, method='echo', value=7)['value'], 7)
                self.assertFalse(consumer.request('call', **{**spec, 'major': 2}, method='echo', value=7)['ok'])
                sub = consumer.request('subscribe', **spec, ttl=4)['subscription']
                self.assertTrue(producer.request('advance', tick=2)['ok'])
                self.assertTrue(producer.request('publish', **spec, value=9)['ok'])
                event, = consumer.request('poll', subscription=sub)['events']
                self.assertEqual((event['value'], event['stamp']['tick']), (9, 2))
                self.assertTrue(consumer.request('reset')['ok'])
                self.assertFalse(producer.request('discover')['ok'])
                self.assertEqual(producer.reconnect()['stamp']['epoch'], 2)
            finally:
                if process is not None:
                    stop.set()
                    process.join(6)
                    if process.is_alive():
                        process.terminate()
                        process.join(3)
                native.terminate()
                try:
                    native.wait(5)
                except subprocess.TimeoutExpired:
                    native.kill()
                    native.wait(5)
            self.assertEqual(process.exitcode, 0)


class MqttEnvelopeInteroperability(unittest.TestCase):
    def test_reference_envelope_and_replay_conflict(self):
        from engineering.simulation.service_mqtt import request_payload, response_topic, token_body
        token = "1" * 32
        namespace = "2" * 32
        raw = b'1' * 32 + b'{"wire":1,"op":"hello","epoch":null}'
        self.assertEqual(request_payload(token, dict(wire=1, op="hello", epoch=None)), raw)
        self.assertEqual(response_topic(namespace, token),
                         "zarc/fixture/service/" + namespace + "/reply/" + token)
        self.assertEqual(token_body(raw), (token, raw[32:]))
        peer = ProviderDedup()
        _, first = peer.reply(raw)
        self.assertTrue(decode(first)["ok"])
        self.assertEqual(peer.reply(raw)[1], first)
        other = raw.replace(b'"epoch":null', b'"epoch":1')
        self.assertFalse(decode(peer.reply(other)[1])["ok"])
        for bad in (None, "A" * 32, "1" * 31, "+" * 32):
            with self.assertRaises(ValueError):
                request_payload(bad, {})
            with self.assertRaises(ValueError):
                response_topic(namespace, bad)


if __name__ == '__main__':
    unittest.main()
