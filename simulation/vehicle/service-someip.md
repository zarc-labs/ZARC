# Scoped SOME/IP UDP service fixture (WP13)

Candidate selected wire subset for a trusted loopback virtual endpoint. Reference:
AUTOSAR Foundation R25-11, SOME/IP Service Discovery Protocol, document 802
(https://www.autosar.org/fileadmin/standards/R25-11/FO/AUTOSAR_FO_PRS_SOMEIPServiceDiscoveryProtocol.pdf).
The 16-byte SOME/IP header uses network order, protocol version 1 and a fixed
service 0x1234, instance 1, interface 1.2, method 1, event 0x8001 and group 1.
A uint32 network-order echo triggers a notification to unexpired subscribers.
SD uses one entry, optional IPv4 UDP endpoint option, Find/Offer and
Subscribe/Ack; TTL is in seconds measured by host monotonic time. The fixture
uses ephemeral loopback SD and RPC ports, not a standardized deployment.
Maximum eight subscriptions and 256-byte datagrams; excess subscription gets
zero-TTL acknowledgment. Zero-TTL subscription removes the peer. Unknown or
malformed frames are refused. No raw device or vehicle connections.

Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_service_someip.py' -v`.
The independently packed Python peer and provider run across real UDP sockets,
with the provider in a separately spawned process. This tests a selected wire
subset, not third-party interoperability. No multicast, cyclic offers, initial
wait/repetition phases, full SD session/reboot handling, stop-offer, TCP/TP,
service reconfiguration, E2E protection, production trust, CommonAPI code
generation, vSomeIP or external AUTOSAR conformance. The fixed service is
available on process start only. Subscriber addresses must match the source.
Native library dependency provisioning and selected external peers remain open.
Host-monotonic expiry is not a shared logical-time grant; Agent03/04/06 review
and runtime bridge are pending. Partial context CON-021/HOST-006, no closure.
