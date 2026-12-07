# Add J1939 passive identifier and PGN mapping candidate

Requirements: ZARC-ADOPT-021.

Candidate scope: Passive single-frame J1939 PDU1/PDU2 identifier, PGN, source and destination interpretation. No network transmission, address claiming, transport protocol, SPN database or ISOBUS conformance; version and independent gateway admission remain open.

Public technical reference: https://www.kernel.org/doc/html/v6.10/networking/j1939.html

Evidence classification: software candidate; acceptance NOT RUN. No independent peer, physical conformance, approved standard edition or safety claim. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -p 'test_communication_j1939.py'`. For DDS only, enable ZARC_RUN_DDS_FIXTURE=1 in a dedicated SDK environment.
