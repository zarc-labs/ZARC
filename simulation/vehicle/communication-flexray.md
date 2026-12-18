# Add FlexRay static-slot observation admission candidate

Requirement: ZARC-NET-005.

Candidate scope: Selected static-slot schedule declaration, cycle multiplexing, channel separation, uniform static-segment payload word size, collision refusal and invalid observation handling. Caller-supplied validity is not CRC verification. No physical driver, startup, clock synchronization, dynamic segments, on-wire encoding or independent peer.

Public technical reference: https://www.mdpi.com/2073-8994/17/5/696

Evidence classification: software candidate; acceptance NOT RUN. No independent peer, physical conformance, approved standard edition or safety claim. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_communication_flexray.py'`.
