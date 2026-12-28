# SPDX-License-Identifier: Apache-2.0
"""Optional MQTT 3.1.1 QoS1 binding for the isolated service fixture."""
from collections import OrderedDict
from hashlib import sha256
from importlib.metadata import version
from threading import Event
from uuid import uuid4

from .service_ipc import Client, Registry, MAX_FRAME, encode, decode, integer
from .service_native import apply

CACHE = 16


def mqtt_dependency():
    if version('paho-mqtt') != '2.1.0':
        raise RuntimeError('selected Paho version unavailable')
    import paho.mqtt.client as mqtt
    return mqtt


def prefix(namespace):
    if type(namespace) is not str or len(namespace) != 32 or any(c not in '0123456789abcdef' for c in namespace):
        raise ValueError('namespace')
    return 'zarc/fixture/service/' + namespace


def token_body(raw):
    if type(raw) is not bytes or not 33 <= len(raw) <= 32 + MAX_FRAME:
        raise ValueError('MQTT payload size')
    token = raw[:32].decode('ascii')
    if any(c not in '0123456789abcdef' for c in token):
        raise ValueError('correlation token')
    return token, raw[32:]


def request_payload(token, request):
    """Public selected MQTT envelope; exact lowercase correlation identity."""
    if type(token) is not str or len(token) != 32 or any(
            c not in "0123456789abcdef" for c in token):
        raise ValueError("MQTT: invalid correlation identity")
    return token.encode("ascii") + encode(request)[4:]


def response_topic(namespace, token):
    if type(token) is not str or len(token) != 32 or any(
            c not in "0123456789abcdef" for c in token):
        raise ValueError("MQTT: invalid correlation identity")
    return prefix(namespace) + "/reply/" + token


class Dedup:
    """Finite replay window, not durable exactly-once semantics."""
    def __init__(self):
        self.registry = Registry()
        self.cache = OrderedDict()

    def reply(self, raw):
        token, body = token_body(raw)
        digest = sha256(body).digest()
        if token in self.cache:
            previous, result = self.cache[token]
            if previous != digest:
                return token, encode({'ok': False, 'error': 'correlation conflict'})[4:]
            return token, result
        result = encode(apply(self.registry, body))[4:]
        self.cache[token] = digest, result
        if len(self.cache) > CACHE:
            self.cache.popitem(last=False)
        return token, result


class ProviderDedup(Dedup):
    """Bind all non-handshake requests to this provider process incarnation."""
    def __init__(self):
        super().__init__()
        self.incarnation = uuid4().hex

    def reply(self, raw):
        token, body = token_body(raw)
        request = decode(body)
        if request.get('op') != 'hello' and request.get('incarnation') != self.incarnation:
            return token, encode({'ok': False, 'error': 'stale provider incarnation'})[4:]
        token, response = super().reply(raw)
        return token, encode({**decode(response), 'incarnation': self.incarnation})[4:]


def make_client(mqtt):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='zarc-' + uuid4().hex[:16],
                         clean_session=True, protocol=mqtt.MQTTv311, reconnect_on_failure=False)
    client.connect_timeout = 3
    client.max_inflight_messages_set(2)
    client.max_queued_messages_set(8)
    return client


def start(mqtt, client, port, topic, ready, failed):
    def connected(c, userdata, flags, reason, properties):
        if reason.is_failure or c.subscribe(topic, qos=1)[0] != mqtt.MQTT_ERR_SUCCESS:
            failed.set()
            ready.set()
    def subscribed(c, userdata, mid, reasons, properties):
        if len(reasons) != 1 or reasons[0].is_failure or reasons[0].value != 1:
            failed.set()
        ready.set()
    client.on_connect, client.on_subscribe = connected, subscribed
    if client.connect('127.0.0.1', integer(port, 1, 65535), keepalive=10) != mqtt.MQTT_ERR_SUCCESS:
        raise RuntimeError('MQTT connect refused')
    if client.loop_start() != mqtt.MQTT_ERR_SUCCESS or not ready.wait(3) or failed.is_set():
        raise RuntimeError('MQTT subscription refused')


def serve_mqtt(port, namespace, ready, stop):
    mqtt = mqtt_dependency()
    base, state = prefix(namespace), ProviderDedup()
    client = make_client(mqtt)
    failed, subscribed = Event(), Event()
    def on_message(c, userdata, message):
        if message.topic != base + '/request' or message.qos != 1 or message.retain:
            return
        try:
            token, response = state.reply(message.payload)
        except (ValueError, UnicodeError, RecursionError):
            return
        if c.publish(base + '/reply/' + token, response, qos=1, retain=False).rc != mqtt.MQTT_ERR_SUCCESS:
            failed.set()
    client.on_message = on_message
    try:
        start(mqtt, client, port, base + '/request', subscribed, failed)
        ready.set()
        for _ in range(600):
            if stop.wait(.1):
                break
            if failed.is_set():
                raise RuntimeError('MQTT provider failure')
    finally:
        client.disconnect()
        client.loop_stop()


class MQTTAdapter(Client):
    def __init__(self, port, namespace):
        super().__init__()
        self.port = integer(port, 1, 65535)
        self.namespace = namespace
        self.base = prefix(namespace)
        self.incarnation = None

    def exchange(self, request):
        hello = request.get('op') == 'hello'
        if not hello and self.incarnation is None:
            raise RuntimeError('MQTT handshake required')
        request = {**request, 'incarnation': self.incarnation}
        mqtt = mqtt_dependency()
        token = uuid4().hex
        client = make_client(mqtt)
        topic = response_topic(self.namespace, token)
        response, failed, ready = Event(), Event(), Event()
        results = []
        def on_message(c, userdata, message):
            if message.topic != topic or message.qos != 1 or message.retain:
                return
            if not results:
                try:
                    results.append(decode(message.payload))
                except (ValueError, UnicodeError, RecursionError):
                    failed.set()
            response.set()
        client.on_message = on_message
        try:
            start(mqtt, client, self.port, topic, ready, failed)
            info = client.publish(self.base + '/request', request_payload(token, request), qos=1, retain=False)
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                raise RuntimeError('MQTT request refused')
            info.wait_for_publish(timeout=3)
            if not info.is_published() or not response.wait(3) or failed.is_set() or not results:
                raise TimeoutError('MQTT authority outcome unknown; no retry')
            result = results[0]
            incarnation = result.get('incarnation')
            if (type(incarnation) is not str or len(incarnation) != 32
                    or any(c not in '0123456789abcdef' for c in incarnation)
                    or (not hello and incarnation != self.incarnation)):
                raise RuntimeError('MQTT provider incarnation changed; handshake required')
            if hello and result.get('ok') is True:
                self.incarnation = incarnation
            return result
        except BaseException:
            self.incarnation = None
            self.epoch = None
            raise
        finally:
            client.disconnect()
            client.loop_stop()
