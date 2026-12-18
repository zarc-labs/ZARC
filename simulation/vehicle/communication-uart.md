# Add bounded UART companion stream exchange on private PTY

Requirements: ZARC-CON-011; ZARC-CON-017.

Candidate scope: Private POSIX pseudo-terminal raw serial exchange using the existing service fixture framing and handshake, nonblocking I/O and bounded deadline. No native Zephyr UART driver, physical timing, hardware ownership validation, integrity profile or independent peer.

Public technical reference: https://docs.python.org/3/library/tty.html

Evidence classification: software candidate; acceptance NOT RUN. No independent peer, physical conformance, approved standard edition or safety claim. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_communication_uart.py'`.

Native host integration: compile the existing C core and C++ RequestLink into a separate process, attach only an allocated raw PTY, and exchange the existing fixed 20-byte request behind a 4-byte big-endian size. The synthetic five-byte reply records admission, repeat, completion-known, handler outcome and local observation. Tests use an independently authored Python byte encoder and exercise duplicate, conflict and authority refusal. No physical UART or independent external stack claim.
