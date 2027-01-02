<!-- SPDX-License-Identifier: Apache-2.0 -->
# Offline Protobuf measurement artifact

This is a ZARC-local binary file representation of the admitted OAIF 7.0.0
measurement-document family. It is not a new OAIF binding, service, transport,
production interface or independent system qualification. The existing OAIF
admission remains the authority for values, time, units and missing observations.

`virtual_engineering_protobuf.export_protobuf_measurement` and
`import_protobuf_measurement` exchange a single binary artifact using the optional
`google.protobuf` package. Document and measurement metadata are UTF-8 JSON bytes;
four numeric rational pairs are separately represented with exact signed/unsigned
integer fields. Native Protobuf 64-bit numerators and denominators avoid floating
conversion. Each pair is explicitly present for a present observation; an
unavailable observation has no numeric pairs. A present zero is distinct from
unavailable. The file preserves measurement ordering and all admitted metadata.

## Layout version 1

The fixed, local file schema is described below. All fields are optional at the
Protobuf level; the application checks format, metadata, presence and semantic
validity before accepting a file. No bindings need to be installed in addition to
the optional library; the implementation constructs the descriptor in Python.

```proto
syntax = "proto2";
package zarc.offline.measurement;

message SignedRational {
  optional sint64 numerator = 1;
  optional uint64 denominator = 2;
}
message UnsignedRational {
  optional uint64 numerator = 1;
  optional uint64 denominator = 2;
}
message Measurement {
  optional bytes metadata_json = 1;
  optional SignedRational value = 2;
  optional UnsignedRational absolute_uncertainty = 3;
  optional SignedRational canonical_value = 4;
  optional UnsignedRational canonical_uncertainty = 5;
}
message MeasurementFile {
  optional string format = 1;
  optional bytes header_json = 2;
  repeated Measurement measurements = 3;
}
```

The required application format label is `zarc.protobuf-measurement/1`.
The JSON header carries the OAIF format, semantic library and timing. Each
measurement's JSON metadata carries its original nonnumeric keys; the four
numeric keys must appear only in the respective typed fields. Unsupported
versions, unknown fields, missing rational parts and zero denominators are
refused. Inputs must pass the existing OAIF admission after reconstruction.
This is a documented file subset, with no arbitrary Protobuf format support,
no cross-implementation canonical binary identity claim and no runtime peer
interoperability claim.

The Protobuf reference for scalar types and proto2 field presence is
https://protobuf.dev/programming-guides/proto2/ . Python uses the official
descriptor-pool and message-factory APIs, described at
https://googleapis.dev/python/protobuf/latest/google/protobuf/descriptor_pool.html .

## Local test evidence

All four `test_virtual_engineering_protobuf.py` tests passed on the staged host
with Python 3.14.10 and `google.protobuf` 7.36.2. The tests verify both existing
fictional OAIF measurement documents, a separately declared reader/producer
descriptor, signed minimum/unsigned maximum 64-bit integers, zero versus absent
observations and malformed/incompatible file refusals. This is separate schema
fixture evidence using the same installed library, not independent vendor or
runtime qualification. If the optional dependency is absent, the module refuses
the operation and tests report a skip rather than a passing artifact test. The
dependency lock and frozen OAIF contract are unchanged.
