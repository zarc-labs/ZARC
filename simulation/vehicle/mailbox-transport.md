# Add bounded private mailbox IPC with epoch and ownership checks

Requirements: ZARC-NET-006; ZARC-NET-002.

Candidate scope: Bounded thread-safe mailbox reference, separate opaque producer/consumer handles, FIFO/backpressure and restart invalidation. In-process only; not a hardware mailbox driver, remote security boundary or PCIe transport.

Evidence: candidate software only; acceptance NOT RUN. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_mailbox_transport.py'`. No approved edition, independent hardware or safety claim.
