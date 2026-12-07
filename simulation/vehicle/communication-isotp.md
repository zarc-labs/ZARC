# Add Linux ISO-TP isolated virtual transport candidate

Requirement: ZARC-CON-019.

Candidate scope: Uses Linux CAN_ISOTP datagram sockets on the pre-provisioned vcan-zarc only. Exercises fixed short/segmented payloads, bounded application payload and socket timeout. No physical bus, independent implementation, explicit flow-control tuning or edition closure. Native test skips only if the prerequisite is unavailable.

Public technical reference: https://docs.kernel.org/networking/iso15765-2.html

Evidence classification: software candidate; acceptance NOT RUN. No independent peer, physical conformance, approved standard edition or safety claim. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -p 'test_communication_isotp.py'`.
