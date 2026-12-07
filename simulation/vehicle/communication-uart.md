# Add bounded UART companion stream exchange on private PTY

Requirements: ZARC-CON-011; ZARC-CON-017.

Candidate scope: Private POSIX pseudo-terminal raw serial exchange using the existing service fixture framing and handshake, nonblocking I/O and bounded deadline. No native Zephyr UART driver, physical timing, hardware ownership validation, integrity profile or independent peer.

Public technical reference: https://docs.python.org/3/library/tty.html

Evidence classification: software candidate; acceptance NOT RUN. No independent peer, physical conformance, approved standard edition or safety claim. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -p 'test_communication_uart.py'`. For DDS only, enable ZARC_RUN_DDS_FIXTURE=1 in a dedicated SDK environment.
