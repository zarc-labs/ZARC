# Add bounded read-only UDS diagnostic candidate

Requirement: ZARC-ADOPT-017.

Candidate scope: Single synthetic ReadDataByIdentifier service, immutable catalog, authority refusal, unsupported services and size limits. No transport, DTC mapping, sessions, writes, security access, ODX or independent tester; ISO 14229 edition approval remains open.

Public technical reference: https://uds.readthedocs.io/en/latest/pages/knowledge_base/service.html

Evidence classification: software candidate; acceptance NOT RUN. No independent peer, physical conformance, approved standard edition or safety claim. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_diagnostic_uds.py'`.
