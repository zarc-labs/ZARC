# WP33 candidate: generated typed observation bindings

Scope: CON-004, CON-009, CON-023, PL-011 (partial); CMP-002/009/001,
INT-003/004/001 and ADR-0003. This standalone host fixture is read-only and
separate from the production contract registry, native wire codec, transport
and authoritative telemetry. It does not authenticate a producer or admit a
physical operation. No approved product signal or resource limit is implied.

## Candidate interface

One field table generates a fresh JSON Schema draft 2020-12 document and a
Protobuf proto2 descriptor (`zarc.fixture.Observation`, seven required scalar
fields). `encode(record, binding)`, `decode(bytes, binding)` and
`transcode(bytes, source, target)` accept `json`, `cbor` or `protobuf`.
The latter uses the upstream Google Protobuf runtime, not a simulated codec.
The CBOR binding uses the previous bounded deterministic candidate.

| Field | Tag | Type and candidate meaning |
| --- | --- | --- |
| version | 1 | uint32, exactly 1 |
| producer | 2 | ASCII identifier, 1–32 bytes, letters, digits, underscore or hyphen |
| epoch | 3 | uint32, nonzero producer boot epoch |
| generation | 4 | uint32, producer observation generation |
| tick | 5 | uint32, logical fixture tick, not wall-clock time |
| value | 6 | sint32, signed synthetic unitless measurement |
| quality | 7 | uint32, 0 unknown, 1 available, 2 invalid |

No link session is encoded as boot identity. No monotonicity or time authority
is inferred from one observation. Consumers must not treat invalid or unknown
quality as a valid measurement. Units and actual signal authority are not
allocated by this fixture. All fields are required; extra fields, unknown
quality and incompatible version are refused. No default or lossy conversion.
The selected closed profile rejects otherwise legal alternate Protobuf field
ordering, unknown fields and non-minimal varints; it is not a general-purpose
Protobuf decoder. JSON and CBOR also require exact canonical output; JSON
Schema alone does not impose canonical lexical encoding or exact Python type.

Wire input is immutable bytes, 1–512 bytes. JSON is flat and rejects nested
containers before parsing; CBOR depth 1, seven items per map, strings at most
32 bytes. Protobuf prechecks the seven scalar tags, string length and 32-bit
varints before invoking the runtime. Decode returns a fresh validated record;
no persistent or operational state is mutated. Refusals raise ObservationError.
The optional runtime must be available to use the Protobuf binding.

## Trace and test selectors

| Requirement | Candidate evidence (TypedObservationTests) | Open |
| --- | --- | --- |
| ZARC-CON-004 | test_bounds_and_types, test_bad_cbor_and_bindings, test_generated_json_schema | approved operation contracts and enums |
| ZARC-CON-009 | test_json_cbor_cross_binding, test_actual_protobuf_golden_and_cross_binding | actual producer restart, stale detection, link separation |
| ZARC-CON-023 | test_bad_json_recovery, test_protobuf_refusals, test_bounds_and_types | native resource measurement and selected production limits |
| ZARC-PL-011 | test_actual_protobuf_golden_and_cross_binding, test_generated_json_schema | generated native bindings and cross-target ABI |

Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -p 'test_typed*.py' -v`.
Local optional runtime versions: protobuf 6.33.6 and jsonschema 4.26.0. No new
mandatory dependency or dependency admission decision. No independent product
conformance, transport integration, physical tests or acceptance is claimed.
The generated descriptor is a host binding, not protoc-generated native code.
