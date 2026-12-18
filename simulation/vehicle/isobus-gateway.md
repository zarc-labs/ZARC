# Add versioned read-only ISOBUS gateway signal mapping

Requirements: ZARC-ADOPT-021.

Candidate scope: Synthetic configured single-frame signal mapping with explicit gateway authority, version and addresses. No ISO 11783 application PGN catalog, address claim, transport, virtual terminal, task controller or independent gateway; not an ISOBUS stack.

Evidence: candidate software only; acceptance NOT RUN. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_isobus_gateway.py'`. No approved edition, independent hardware or safety claim.

Connects the selected read-only gateway to the existing J1939 decoder and Linux classical CAN ABI. A fixed synthetic proprietary PGN is exercised over real dedicated virtual SocketCAN sockets. No actual ISO 11783 application object or implement control, address claim, virtual terminal, task controller or external stack claim.
