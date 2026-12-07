# Add bounded CAN XL Linux ABI record codec

Requirements: ZARC-NET-005.

Candidate scope: Native-endian Linux CAN XL header and bounded payload records for an unprotected, no-VCID subset. Not an on-wire encoder or kernel send path. Controller/PHY, live transport, VCID/security, scheduling and independent evidence remain open.

Public technical reference: https://github.com/torvalds/linux/blob/master/include/uapi/linux/can.h

Evidence classification: software candidate; acceptance NOT RUN. No independent peer, physical conformance, approved standard edition or safety claim. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -p 'test_communication_canxl.py'`. For DDS only, enable ZARC_RUN_DDS_FIXTURE=1 in a dedicated SDK environment.
