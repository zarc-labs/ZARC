# VDC communication capture review

IDC-11 / WP17. Reuses the existing Renode artifact provider to read a complete,
caller-supplied four-role UART capture. The projection preserves per-role
clock domains, markers, observations, source digests and variant. A canonical
report digest records the projection. Two validations must agree; the
HTTP server freezes the report at startup. No input path is accepted from
HTTP clients. No global clock ordering, raw network frames, freshness or
native execution provenance is inferred from capture-format validity.

From the repository root, with an existing capture directory:

```sh
PYTHONPATH=src python -m engineering.simulation.communication_capture /path/to/capture baseline
```

Open `http://127.0.0.1:8768/` for the historical ECU view or
`/api/v1/capture` for JSON. This is a separate local read-only review interface,
not the public Pages dashboard or live capture source. Tests exercise generated
capture-format records, mismatch refusal, snapshot isolation and HTTP reads.
Actual native execution and browser interaction are separate evidence gates.
