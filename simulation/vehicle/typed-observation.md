# WP33 candidate: generated typed observation bindings

Scope: CON-004, CON-009, CON-023, PL-011 (partial); CMP-002/009/001,
INT-003/004/001 and ADR-0003. This standalone host fixture is read-only and
separate from the production contract registry, native wire codec, transport
and authoritative telemetry. It does not authenticate a producer or admit a
physical operation. No approved product signal or resource limit is implied.

## Candidate interface

One field table generates a fresh JSON Schema draft 2020-12 document and a
Protobuf proto2 descriptor (`zarc.fixture.Observation`, eight required scalar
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
| origin | 8 | ASCII token from the closed provenance vocabulary below |

### Provenance origin

`origin` states how the record came to exist. The vocabulary is closed and the
codec enforces it, so a hand-built record cannot carry a token the generated
schema does not declare, and the native table cannot drop one.

| Token | Admitted when | Strongest claim it supports |
| --- | --- | --- |
| `runtime` | The bytes were produced by a compiled native runtime observation path during the session that reports them. | A runtime observation was emitted; not that any physical quantity was measured. |
| `simulated` | A model or provider produced the value, including a virtual-lab or replayer source. | Model output exists; no hardware, timing or fidelity inference. |
| `fixture` | The record was written by a test, example or synthetic corpus, including the host fixture peer. | The codec processed a known record; nothing about a vehicle. |
| `demo` | The record was produced to demonstrate a path rather than to answer a requirement. | A path ran visibly; no evidence value. |

Absence is a refusal, never a default. A payload serialized before field 8
existed is rejected as `ORIGIN_ABSENT`, and a zero-initialized native record is
rejected because origin identities are 1-based; neither is silently read as a
live observation. `quality` describes measurement validity and is orthogonal:
`quality=1` with `origin=fixture` is still a fixture. Consumers that publish or
count observations have to carry the token forward, and a stronger token is
never derived from a weaker one.

Scope of the change: the token exists in this host fixture binding, the
generated `observation.proto` / `observation.schema.json` /
`observation_contract.h` artifacts and the handwritten native peer under
`simulation/typed-observation-native/`. The delivered runtime codec
`src/runtime/core/include/zarc/native_observation.h` keeps its own seven-field
observation record and has **no** provenance field, so runtime observations are
still not self-labelled. Extending the token to the runtime wire contract would
change a delivered interface and is not done here; it is an open item, and no
runtime-path provenance claim should be read into this table.

No link session is encoded as boot identity. No monotonicity or time authority
is inferred from one observation. Consumers must not treat invalid or unknown
quality as a valid measurement. Units and actual signal authority are not
allocated by this fixture. All fields are required; extra fields, unknown
quality, unknown origin and incompatible version are refused. No default or
lossy conversion.
The selected closed profile rejects otherwise legal alternate Protobuf field
ordering, unknown fields and non-minimal varints; it is not a general-purpose
Protobuf decoder. JSON and CBOR also require exact canonical output; JSON
Schema alone does not impose canonical lexical encoding or exact Python type.

Wire input is immutable bytes, 1–512 bytes. JSON is flat and rejects nested
containers before parsing; CBOR depth 1, eight items per map, strings at most
32 bytes. Protobuf prechecks the eight scalar tags, string length and 32-bit
varints before invoking the runtime. Decode returns a fresh validated record;
no persistent or operational state is mutated. Refusals raise ObservationError.
The optional runtime must be available to use the Protobuf binding.

## Trace and test selectors

| Requirement | Candidate evidence (TypedObservationTests) | Open |
| --- | --- | --- |
| ZARC-CON-004 | test_bounds_and_types, test_bad_cbor_and_bindings, test_generated_json_schema, test_origin_is_required_and_closed | approved operation contracts and enums |
| ZARC-CON-009 | test_json_cbor_cross_binding, test_actual_protobuf_golden_and_cross_binding, test_origin_claim_is_the_admission_boundary | actual producer restart, stale detection, link separation |
| ZARC-CON-023 | test_bad_json_recovery, test_protobuf_refusals, test_bounds_and_types, test_pre_origin_records_are_refused_not_defaulted | native resource measurement and selected production limits |
| ZARC-PL-011 | test_actual_protobuf_golden_and_cross_binding, test_generated_json_schema | generated native bindings and cross-target ABI |

Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_typed*.py' -v`.
The origin tests above are selected from `tests/simulation/test_typed_observation.py`
and `tests/simulation/test_observation_native.py`; `test_no_call_site_claims_an_unearned_origin`
censuses the repository call sites that build a record, so a new producer cannot omit
the token or claim a stronger one than its source.
Local optional runtime versions: protobuf 7.37.1 and jsonschema 4.26.0. No new
mandatory dependency or dependency admission decision. No independent product
conformance, transport integration, physical tests or acceptance is claimed.
The generated descriptor is a host binding, not protoc-generated native code.

## CSV host table exchange

The selected host observation table uses the existing eight fields in contract
order, one header, 1–256 data rows, ASCII within UTF-8, and a 64 KiB limit.
`typed_observation.export_csv` emits CRLF-separated records; 
`typed_observation.import_csv` reads conventional CSV quoting and exact field
names, validates every row against the existing typed observation contract, and
rejects missing provenance, invalid numbers, unsupported fields and oversized
tables. This is a read-only host exchange projection, not a native transport,
an actuation authority, or a full CSV dialect claim. The typed observation test
suite exercises exchange through Python's CSV reader and writer, independent
of the ZARC projection logic. Independent organization and physical acceptance
remain NOT RUN.
