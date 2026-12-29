# Optional native service bindings (WP14/15/16)

Candidate selected host-only profiles using actual upstream APIs, not replacement
implementations. These bindings have NOT RUN natively at authoring: the sandbox
cannot provision the dependencies. Python syntax and common payload refusal were
verified only. The version selection is for an isolated fixture, not a release
approval or a security/maintenance recommendation.

| Binding | Selected package | Profile |
| --- | --- | --- |
| DDS/RTPS | cyclonedds==11.0.1 | CDR bounded strings, correlated request/reply on two topics, reliable QoS and bounded history |
| Zenoh | eclipse-zenoh==1.6.2 | explicit loopback TCP peer/queryable, query/reply, bounded application registry |
| QUIC | aioquic==1.3.0 | loopback TLS stream, explicit fixture ALPN, server certificate validation, frame size and stream-handler bounds |

References: https://cyclonedds.io/docs/cyclonedds-python/11.0.1/ ;
https://zenoh-python.readthedocs.io/en/1.6.228-gf7a9dff/api_reference.html ;
https://aioquic.readthedocs.io/en/latest/asyncio.html .

Provision exact packages and their approved transitive dependencies in an isolated
host environment with Python 3.13, Linux loopback and OpenSSL. Review versions,
licenses and dependency provenance before use. Execute:

    ZARC_REQUIRE_NATIVE=1 PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_service_native.py' -v

A missing package is an explicit skip that names the probe; a package that is
installed at a version other than the table above fails the test, with or without
ZARC_REQUIRE_NATIVE=1, because a provider that is present and unusable is not an
absent toolchain. ZARC_REQUIRE_NATIVE=1 additionally turns the missing-package skip
into a failure, for a run that claims to have exercised native middleware. No
workflow in this repository sets that variable, and none of the three packages
above is in any `.github/dependencies/` lock, so in CI this leg reports skips; it
is not evidence that a native provider ran. Actual separate-process test endpoints
must pass the service lifecycle oracle. No fake backend or simulated success.
The request/reply payload is ZARC's proposed fixture schema; event delivery is
poll-based at this layer. No native DDS service standard, Zenoh advanced pub/sub,
ROS2/micro-ROS, uProtocol, CommonAPI/vSomeIP, MQTT broker, third-party peer or
production interoperability is inferred. Native resource admission, peer identity,
reliable delivery, physical time, reconnection after process restart and complete
QoS remain open. Local ephemeral port selection has a bind race; isolated test
execution is required. Do not retry unknown outcomes automatically.
