# Add versioned read-only ISOBUS gateway signal mapping

Requirements: ZARC-ADOPT-021.

Candidate scope: Synthetic configured single-frame signal mapping with explicit gateway authority, version and addresses. No ISO 11783 application PGN catalog, address claim, transport, virtual terminal, task controller or independent gateway; not an ISOBUS stack.

Evidence: candidate software only; acceptance NOT RUN. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -p 'test_isobus_gateway.py'`. No approved edition, independent hardware or safety claim.
