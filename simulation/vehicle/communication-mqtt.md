# VDC MQTT fixture

IDC-11 / WP16. Optional MQTT 3.1.1 observation exchange via Eclipse Paho
Python 2.1.0 and an isolated Eclipse Mosquitto 2.0.22 test broker. The broker
release is selected for this fixture, not an approved product dependency.
No external host or vehicle is contacted. The synthetic communication
snapshot is published once at QoS 1 with no retained data, on a fresh fixture
topic. A second client validates the topic, payload and QoS. Explicit
connection, subscription and publication deadlines are applied.

Provision both exact optional dependencies through the applicable dependency
policy. Run the existing communication test discovery command. The optional
integration test starts a temporary IPv4 loopback broker, checks the exchange,
and cleans up the process; it skips explicitly if prerequisites are missing.
No production security, reconnect/replay conformance, MQTT 5 profile, native
ECU telemetry or acceptance claim. Source references:

- https://eclipse.dev/paho/clients/python/docs/
- https://mosquitto.org/man/mosquitto-conf-5.html
