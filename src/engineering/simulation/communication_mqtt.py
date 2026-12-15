# SPDX-License-Identifier: Apache-2.0
"""Optional upstream MQTT 3.1.1 fixture using an isolated loopback broker."""
from importlib.metadata import version
from threading import Event
from uuid import uuid4

from .communication_ipc import decode_snapshot, fixture_bytes

PAHO_VERSION = '2.1.0'


def mqtt_dependency():
    if version('paho-mqtt') != PAHO_VERSION:
        raise RuntimeError('optional Paho version differs')
    import paho.mqtt.client as mqtt
    return mqtt


def exchange(port):
    """Publish one synthetic snapshot with QoS 1; observe through a separate client.

    Caller must provision a trusted, isolated test broker on IPv4 loopback.
    No remote host, command topic, retained message or persistent session is used.
    """
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('invalid loopback port')
    mqtt = mqtt_dependency()
    suffix = uuid4().hex
    topic = 'zarc/fixture/observations/' + suffix
    connected, subscribed, received, failed = Event(), Event(), Event(), Event()
    messages = []

    def on_connect(client, userdata, flags, reason, properties):
        if reason.is_failure:
            failed.set()
            subscribed.set()
        elif client.subscribe(topic, qos=1)[0] != mqtt.MQTT_ERR_SUCCESS:
            failed.set()
            subscribed.set()

    def on_subscribe(client, userdata, mid, reasons, properties):
        if len(reasons) != 1 or reasons[0].is_failure or reasons[0].value != 1:
            failed.set()
        subscribed.set()

    def on_message(client, userdata, message):
        if message.topic != topic or message.qos != 1 or message.retain or message.payload != fixture_bytes():
            failed.set()
        elif not messages:
            messages.append(message.payload)
        received.set()

    def publisher_connect(client, userdata, flags, reason, properties):
        if reason.is_failure:
            failed.set()
        connected.set()

    def make_client(prefix):
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=prefix + suffix[:12],
                             clean_session=True, protocol=mqtt.MQTTv311, reconnect_on_failure=False)
        client.connect_timeout = 3
        client.max_inflight_messages_set(1)
        client.max_queued_messages_set(1)
        return client

    sub, pub = make_client('zarc-sub-'), make_client('zarc-pub-')
    sub.on_connect, sub.on_subscribe, sub.on_message = on_connect, on_subscribe, on_message
    pub.on_connect = publisher_connect
    started = []
    try:
        for client, ready in ((sub, subscribed), (pub, connected)):
            if client.connect('127.0.0.1', port, keepalive=10) != mqtt.MQTT_ERR_SUCCESS:
                raise RuntimeError('broker connection refused')
            started.append(client)
            if client.loop_start() != mqtt.MQTT_ERR_SUCCESS or not ready.wait(3) or failed.is_set():
                raise RuntimeError('MQTT connection or subscription failed')
        info = pub.publish(topic, fixture_bytes(), qos=1, retain=False)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            raise RuntimeError('publish refused')
        info.wait_for_publish(timeout=3)
        if not info.is_published() or not received.wait(3) or failed.is_set() or not messages:
            raise RuntimeError('MQTT fixture observation unavailable')
        return {'protocol': 'MQTT 3.1.1', 'client_version': PAHO_VERSION,
                'qos': 1, 'source': 'SYNTHETIC_FIXTURE', 'observations': decode_snapshot(messages[0]),
                'native_execution': 'NOT RUN', 'acceptance': 'NOT RUN'}
    finally:
        for client in reversed(started):
            client.disconnect()
            client.loop_stop()
