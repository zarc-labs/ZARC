# VDC communication — local IPC and gRPC

IDC-11 / WP16–17. Candidate scope: ZARC-CON-010/012/014/018, ZARC-NET-007.
The existing communication fixture now has two additional real transports:

- OS shared memory with a fixed header, bounded immutable snapshot, SHA-256
  consistency check and owner-scoped lifetime. A separately spawned process
  reads the snapshot before the owner unlinks it. The caller must supply a
  trusted local handle. No concurrency protocol, authenticity or native ECU
  shared memory is claimed.
- Optional upstream gRPC (`grpcio==1.80.0`, `protobuf==7.37.1`): one unary
  `zarc.communication.v1.ObservationService/ReadFixture` method, using
  `google.protobuf.Empty` and `google.protobuf.BytesValue` containing the
  canonical synthetic JSON. Bounded request/response, loopback-only ephemeral
  server, deadline and explicit unknown method handling. No production service
  discovery, TLS, independent automotive peer or native telemetry claim.
  Provision optional dependencies separately; no required dependency change.

Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_communication*.py' -v`.
The gRPC test skips if the pinned dependencies are unavailable. All observations
remain synthetic; no physical, independent automotive interoperability or
acceptance claim. See communication-session.md and communication-console.md.
