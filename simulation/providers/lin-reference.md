# Functional LIN reference

WP-07 (#408), candidate precursor to ZARC-ADOPT-012 and ZARC-INT-001.
The reference is an engineering-side, in-process model, not an actual LIN driver
or a new transport protocol. It implements configured frame identifiers, parity,
classic/enhanced checksums, payload length and ordered schedule-slot outcomes.
It rejects reserved identifiers 62 and 63 and requires the classic checksum
and eight data bytes for identifiers 60 and 61. These are frame-level checks,
not implementation of diagnostic services.

Reference: [LIN Specification Package 2.2A, sections 2.3.1.3–2.3.1.5](https://www.lin-cia.org/fileadmin/microsites/lin-cia.org/resources/documents/LIN_2.2A.pdf).
The selected model subset is not a claim of ISO 17987 conformity.

Run from repository root:

```sh
PYTHONPATH=src:. python -m unittest tests.simulation.test_lin -v
```

The scheduler accepts externally supplied response bytes and relative offsets.
It preserves the slot period on missing/invalid/late responses and does not
publish payload data for such responses. Its time units are logical nanoseconds,
not measured bus timing. It does not model UART break/sync waveforms, collisions,
event-triggered/sporadic schedules, wake/sleep, LDF import, physical transceivers,
native controller/responder firmware, or SIL Kit integration. Those remain open
for the coordinated native workstream. Independent peer verification and physical
acceptance remain NOT RUN. The frozen requirements and C0 are unchanged.

Selected functional model capacity: 1024 slots per call, with at most one
response entry per admitted slot. Iterable admission reads at most the limit
plus one before refusing excess input; it never silently truncates. These
are fixture resource limits, not LIN standard limits.
