# Add CANopen passive heartbeat and boot-up monitor

Requirement: ZARC-CON-027.

Candidate scope: Passive CANopen CC heartbeat/boot-up observations, admitted node set, logical-time timeout and observed restart generations. No NMT transmission, SDO/PDO, LSS, physical network, independent peer or approved CiA edition claim.

Public technical reference: https://www.can-cia.org/can-knowledge/error-control-protocols

Evidence classification: software candidate; acceptance NOT RUN. No independent peer, physical conformance, approved standard edition or safety claim. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_communication_canopen.py'`.
