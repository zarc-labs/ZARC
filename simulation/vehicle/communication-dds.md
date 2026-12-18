# Add opt-in Cyclone DDS typed publish-subscribe candidate

Requirements: ZARC-NET-001; ZARC-INT-001.

Candidate scope: Optional actual Cyclone DDS typed sample, reliable volatile depth-one QoS, loopback configuration, finite match/receive budget. Native execution explicitly opt-in in a dedicated process; version pin is a candidate, not an approved middleware decision. No independent DDS implementation, persistence, security, service mapping, restart or interoperability closure.

Public technical reference: https://cyclonedds.io/docs/cyclonedds-python/latest/

Evidence classification: software candidate; acceptance NOT RUN. No independent peer, physical conformance, approved standard edition or safety claim. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_communication_dds.py'`. For DDS only, enable ZARC_RUN_DDS_FIXTURE=1 in a dedicated SDK environment.
