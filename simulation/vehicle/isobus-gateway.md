# Add versioned read-only ISOBUS gateway signal mapping

Requirements: ZARC-ADOPT-021.

Candidate scope: Synthetic configured single-frame signal mapping with explicit gateway authority, version and addresses. No ISO 11783 application PGN catalog, address claim, transport, virtual terminal, task controller or independent gateway; not an ISOBUS stack.

Evidence: candidate software only; acceptance NOT RUN. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_isobus_gateway.py'`. No approved edition, independent hardware or safety claim.

Connects the selected read-only gateway to the existing J1939 decoder and Linux classical CAN ABI. A fixed synthetic proprietary PGN is exercised over real dedicated virtual SocketCAN sockets when the bus is provisioned. No actual ISO 11783 application object or implement control, address claim, virtual terminal, task controller or external stack claim.

Set `ZARC_REQUIRE_ISOBUS=1` on an explicitly provisioned 72-byte-MTU `vcan-zarc` virtual bus to require native execution instead of a prerequisite skip. Without it, `test_native_virtual_gateway` skips when the bus or the SocketCAN prerequisites are absent, and a skip is not native execution evidence; the pure-Python authority and versioning cases need no provisioning. The dedicated gate `verify-isobus-virtual.yml` provisions the bus and sets the variable together, so the native limb runs there and nowhere else.
