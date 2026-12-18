# Passive Linux CAN observation decoder

PROTO-02 / WP06 / IDC-11, candidate extension to the existing dedicated vcan
fixture. `engineering.simulation.can_observation.decode_observation` accepts
one recorded 16-byte Classical CAN or 72-byte CAN FD Linux native-endian ABI
record and an explicit caller-supplied timestamp and clock identity. It
preserves standard and extended identifiers, payload, DLC, remote requested
length, error-class masks, FD flags and the original record. It rejects
unsupported sizes, illegal identifier combinations, invalid lengths and unknown
FD flags. It performs no socket operations, network configuration or writes.
The existing restricted vcan exchange is unchanged. Record padding is preserved
only in the original bytes. No freshness or synchronized timing is inferred.

Reference: Linux SocketCAN documentation, selected CAN ABI structures:
https://docs.kernel.org/networking/can.html. Exact ISO edition, hardware and
independent peer profile admission remain open. Linux ABI parsing is not
physical CAN wire encoding, arbitration, error-frame interpretation, CAN XL,
link recovery, vehicle signal decoding or independent protocol interoperability.

Architecture context: ADR-0007, CMP-010, INT-025, ICD-025. Candidate evidence
context only: ZARC-ADOPT-011, ZARC-CON-010, ZARC-CON-014, ZARC-STD-024. None of
these acceptance criteria is closed by the passive decoder. No controlled
requirement, clause, assessment or interface record is modified.

Execute the scoped tests from the checkout root:

```sh
PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p test_can_observation.py -v
```

Native runtime integration, actual virtual kernel exchange, independent peer,
clock synchronization, physical timing and formal acceptance: NOT RUN.
