# Add CANopen passive heartbeat and boot-up monitor

Requirement: ZARC-CON-027.

Candidate scope: Passive CANopen CC heartbeat/boot-up observations, admitted node set, logical-time timeout and observed restart generations. No NMT transmission, SDO/PDO, LSS, physical network, independent peer or approved CiA edition claim.

Public technical reference: https://www.can-cia.org/can-knowledge/error-control-protocols

Evidence classification: software candidate; acceptance NOT RUN. No independent peer, physical conformance, approved standard edition or safety claim. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_communication_canopen.py'`.

Set ZARC_REQUIRE_CANOPEN=1 on an explicitly provisioned 72-byte-MTU vcan-zarc virtual bus to require native execution instead of a prerequisite skip. Without it, test_native_virtual_heartbeat_and_pdo skips when the bus or the SocketCAN prerequisites are absent, and a skip is not native execution evidence; the pure-Python monitor cases need no provisioning. The dedicated gate provisions the bus and sets the variable together.
