# WP33 candidate: bounded typed CBOR binding

## Scope and design

Frozen ZARC 5.0.0: CON-023, CON-004, PL-011 (partial); CMP-002 / CMP-001,
INT-003 / INT-004 / INT-001, ADR-0003. This host fixture is not the native
20-byte wire codec, a generated binding, a transport, or an operation authority.
Normative format reference: RFC 8949 (December 2020), sections 3 and 4.2.1,
https://www.rfc-editor.org/rfc/rfc8949.html. No new mandatory dependency.

The candidate binding accepts exact Python types: unsigned and negative integers
in CBOR major types 0/1, bytes, UTF-8 text, arrays, text-key maps, booleans and
null. Integers and lengths use shortest network-order representation. Maps are
sorted by encoded key bytes; repeated or out-of-order keys, non-minimal heads,
trailing bytes, invalid UTF-8, indefinite lengths, tags, floats and other simple
values are refused. No normalization, numeric conversion, defaulting or loss.
The input is one immutable bytes value; decoding returns fresh containers.

## Candidate interface

- `Limits(max_bytes=4096, max_items=64, max_depth=8, max_string=1024)`:
  caller-declared fixture bounds; hard ceilings 65536/1024/32/65536 respectively.
  Root depth is zero; each map key and value or array member adds one level.
  Collection count is per collection; string limit is encoded byte length.
- `encode(value, limits)` returns deterministic bytes or raises `CborError`.
  Output length is checked before extending the buffer; key staging is bounded.
- `decode(wire, limits)` returns one typed item or raises `CborError`. Wire size
  checked first; lengths and counts checked before slicing or iteration. No
  operation or persistent state is changed on success or failure.
- `RecordSchema(version, fields, limits)` takes a tuple of `(name, Python type)`
  mandatory fields; exact version, exact field set and exact type required.
  Encodes/decodes a map with `version` and `fields`. This is a local candidate
  record, not a normative ZARC operation schema. Nested field semantics, units,
  ranges, roles, effect semantics, contract registry generation and version
  negotiation remain open. No automatic minor-version compatibility claim.

## Trace and verification

| Requirement | Source behavior | Executable tests (TypedCborTests) | Remaining gap |
| --- | --- | --- | --- |
| ZARC-CON-023 | bounded encode/decode and strict malformed refusal | test_exact_bounds, test_malformed_and_recovery, test_encode_refusals, test_limit_configuration | selected production schema limits, native memory measurement and integration |
| ZARC-CON-004 | exact mandatory fields, type and version | test_schema_version_and_types, test_schema_configuration | approved enum/range/unit/role schema and runtime admission |
| ZARC-PL-011 | deterministic endian/width golden bytes, no raw struct | test_golden_vectors, test_nested_and_map_order, test_independent_peer | native C/C++/Rust binding, cross-target ABI and independent admitted peer |

Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p test_typed_cbor.py -v`.
The optional cbor2 peer uses only the overlapping text-key subset; when missing,
that test is skipped, never counted as a pass. Pin and approve its exact version
and license before an independent conformance claim. Protobuf and existing JSON
Schema implementations are separate; complete schema generation, transport
integration and broader WP33 portfolio coverage remain open. No frozen baseline
changes, production support or acceptance inferred.
