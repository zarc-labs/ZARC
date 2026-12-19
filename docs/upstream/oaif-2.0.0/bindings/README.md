# Global binding program — OAIF 2.0.0 candidate

**Goal:** every admitted binding is implemented, exercised against independent native peers, verified in both directions where meaningful, and qualified for its stated scope. A technology name in a catalog is not a working binding. No unrestricted remote endpoints, control of vehicles, proprietary artifacts or approval are implied.

## Single global register

[Catalog](catalog.json) is a versioned, machine-readable evaluation backlog. Its 103 entries (48 executable reference slices, 55 planned/not-tested) cover global standards, regional automotive initiatives and deployment domains. It is intentionally open-ended. Region tags describe evaluation scope, not market share, legal applicability or an exhaustive map of countries. Links are publisher/evaluation entry points; confirm exact current editions, native implementations, licenses and rights before a qualification campaign. No proprietary mappings are asserted.

States:

- **EXECUTABLE_SLICE** — a limited reference profile is implemented and the repository includes mandatory executable tests. The label is not a test result or full protocol conformance.
- **PLANNED_NOT_TESTED** — a technology target still needs an implementation and test campaign; no executable compatibility is claimed.
- Full qualification is separate evidence and approval. The candidate does not admit a fully qualified binding yet. The gate refuses unsupported future catalog states rather than trusting a label.

`python -m oaif binding-catalog` returns the coverage summary. `python -m oaif binding-catalog --require-complete` intentionally exits 2 while any entry lacks independently approved qualification. This is a release-readiness gate, not a way to bypass normal candidate CI. Use `python -m oaif binding-catalog --remaining` to retrieve each of the 55 specific outstanding target actions, not a generic placeholder. The offline evidence intake below verifies artifact identities and completeness, but independent approval must still verify claims, signatures, applicable editions, exact target stacks and rights. Changing a status string is not approval.

## Executable wire slices (version 1.0.0)

Each profile admits **one read-only uint32 property or event**, in a validated, exact-pinned OAIF contract, WITHOUT specialized profiles or facets. HTTP, Modbus and CoAP read profiles strictly require a read property; CloudEvents and MQTT strictly require an event. Data-only profiles may carry a property value or event payload, but cannot prove delivery. The choice of uint32 is deliberate: it gives a common exact semantic domain across a broad initial technology set with no loss of precision. The other types, multi-member operations, actions, write effects, streaming behavior, errors, state, trust and real-time guarantees are unimplemented in these wire exercises.

| Profile ID | Implemented representation | Executable scope |
| --- | --- | --- |
| json_u32 | RFC 8259 canonical unsigned decimal token | Python/Node data |
| xml_u32 | XML 1.0 exact value element (no attributes, DTD, external entities) | Python/Node data |
| cbor_u32 | RFC 8949 unsigned major type 0, shortest encoding | Python/Node data |
| protobuf_u32 | Proto2 required uint32 field 1, varint; [schema](../examples/bindings/observation.proto) | Python/Node data; not a protoc or generated SDK check |
| msgpack_u32 | MessagePack positive fixint/uint8/uint16/uint32 minimal encoding | Python/Node data |
| can_payload_u32_le | Four-byte low-to-high unsigned signal payload | Python/Node data; no DBC importer, actual frame, network ID, bus or timing |
| modbus_read_u32 | Modbus V1.1b3 function 03 two-register response PDU; each word big-endian, high word first by explicit OAIF profile choice | Python/Node data and fixed synthetic localhost TCP request/response |
| http_openapi_u32 | HTTP/1.1 GET with application/json and generated OpenAPI 3.1.1 exact integer response schema | Python/Node data plus actual localhost GET |
| cloudevents_u32 | CloudEvents 1.0 structured JSON, explicit occurrence ID/source/type/schema pin and data | Python/Node data and actual localhost HTTP POST |
| tcp_u32_be | Four-byte big-endian scalar OAIF frame | Actual fragmented local TCP stream exchange; no application session semantics |
| udp_u32_be | Four-byte big-endian scalar OAIF datagram | Actual local UDP exchange; no delivery guarantee |
| websocket_json_u32 | Canonical uint32 JSON text message | Actual Python websockets / Node native WebSocket local exchange |
| avro_long_u32 | Avro signed-long binary zig-zag, restricted to uint32; [schema](../examples/bindings/observation.avsc) | Cross-language data; no native Avro SDK or schema-evolution claim |
| mqtt_publish_u32 | MQTT 3.1.1 one QoS 0 PUBLISH with synthetic topic and canonical integer data | Python/Node packet only; no broker/session or delivery |
| coap_read_u32 | RFC 7252 fixed synthetic confirmable GET / piggybacked 2.05 JSON response | Actual fixed local UDP request/response; not a native CoAP stack |

These narrow profiles specify strict producer/consumer representations. Binary and simple text decoders reject noncanonical encodings, unknown/trailing data and out-of-domain values even if a general standard reader could accept them. CloudEvents JSON object ordering and whitespace are not semantic; unknown context attributes are outside this subset. The event source is the synthetic contract context; the producer must ensure unique source/id pairs for distinct occurrences. The source pin is NOT an authentication mechanism. No codec is a product-grade runtime or a complete native protocol implementation.

CAN bytes are not a CAN frame or an imported DBC; Modbus word order across registers is the explicitly selected profile, not a universally specified 32-bit register order. The Modbus test fixture contains a single fixed read request at address zero and an exact response from a local synthetic server. There is no remote target, scanning, writing, or transport deployment feature. HTTP/OpenAPI validates the generated payload schema and an actual GET, not independent OpenAPI generator/importer certification. CloudEvents exchanges actual structured JSON through a local HTTP receiver, not an actual broker or deduplication guarantee.

## Restricted model and native API slices

The catalog classifies each executable slice as WIRE, MODEL or NATIVE. **An exact model projection is not a native toolchain qualification**, and a native API exercise is not comprehensive behavioral conformance.

| Model profile | Tested model scope |
| --- | --- |
| vss_sensor_u32 | VSS synthetic read-only scalar signal / vspec |
| ifex_event_u32 | IFEX event with single uint32 input |
| wot_property_u32 | W3C TD 1.1 read-only bounded property and synthetic non-routable form |
| asyncapi_event_u32 | AsyncAPI 3.0 single outbound event channel and message |
| dbc_signal_u32 | Synthetic DBC frame/signal definition, exact bit layout/range |
| omg_idl_property_u32 | OMG IDL readonly unsigned long attribute |
| yang_leaf_u32 | YANG 1.1 config false bounded leaf |
| wit_property_u32 | WIT interface + world read function; no Wasm execution |

The original native model files and matching pinned plans are in [examples/bindings/models](../examples/bindings/models). The exporter and restricted assessor check exact projection, type and domain. Arbitrary foreign model imports, units, optional availability, complex types and required specialized semantics are refused. The published native schema/compilers are **not run** for these model targets; native tooling must be part of the future qualification. WoT nosec and the non-routable example address are synthetic model placeholders, not approved zero-trust configuration.

| Native profile | Actual native API exercised |
| --- | --- |
| c_abi_u32 | Compiled C fixture via ctypes, exact uint32_t call/return |
| hdf5_u32 | Native HDF5 C library create/write/reopen/read, one U32LE file dataset with shape/type checks |
| dlpack_cpu_u32 | Actual NumPy DLPack provider and consumer, shared non-writeable one-element CPU view |
| mpi_openmpi_u32 | Native Open MPI two local ranks, typed uint32 send and return; exact version-specific Open MPI C ABI |
| mcp_resource_u32 | MCP SDK client/server memory transport, initialize, list and read a typed synthetic resource; no tools exposed |
| onnx_cpu_identity_u32 | ONNX Runtime 1.21 CPU C API inference of original fixed IR 8 / opset 13 Identity graph, one uint32 input/output with rank/type checks |
| canfd_linux_abi_u32 | Native Linux CAN FD structure with a synthetic local payload; offline bytes only |
| canxl_linux_abi_u32 | Native Linux CAN XL variable payload structure; offline bytes only |
| ethernet_local_abi_u32 | Native Linux Ethernet header structure and synthetic padded observation; no raw socket or physical link |
| flatbuffers_table_u32 | Pinned FlatBuffers Python SDK, table builder and view, with independent bounded layout check |
| arrow_c_data_u32 | Compiled upstream Arrow C Data Interface 18.1 header with C producer and Python consumer; release ownership checked |
| fmi3_cs_u32 | FMI 3.0.2 upstream header, compiled synthetic Co-Simulation lifecycle; no packaged FMU or external simulator |
| parquet_column_u32 | pyarrow 26.0.1 Parquet writer/reader, one-row uint32 column with logical type, row count and null refusal |
| mdf_channel_u32 | asammdf 8.8.35 MDF 4.10 file, one-sample uint32 channel appended, saved, reopened and read back |
| graphql_scalar_u32 | graphql-core 3.3.2 execution against a schema carrying an OAIF canonical-decimal uint32 scalar, with out-of-domain variable refusal |
| grpc_unary_u32 | grpcio 1.86.1 protoc-generated stub, unary call over an insecure loopback channel through the real transport |
| zenoh_keyexpr_u32 | eclipse-zenoh 1.10.2 session, declared publisher/subscriber on a key expression, single local delivery |
| dds_rtps_u32 | CycloneDDS 11.1.1 DomainParticipant, Topic, DataWriter and DataReader typed sample on the local host |
| opcua_variable_u32 | asyncua 2.2.0 server and client over `opc.tcp` loopback, namespaced variable written by the client and read by the server and reverse |
| capnp_canonical_u32 | pycapnp 2.3.0 compiling the review schema with the shipped Cap'n Proto library, one uint32 field in canonical and packed framing, plus the library's own out-of-domain refusal |
| quic_datagram_u32 | aioquic 1.9.3 DATAGRAM frames each way over a real IPv4 loopback connection with ALPN, certificate validation against a single-use review certificate, and the stack's own over-capacity refusal |
| ocpp_j_data_u32 | ocpp 2.2.0 DataTransfer call and result over a local WebSocket, validated against the OCPP 2.0.1 JSON schemas shipped by that library |
| canopen_sdo_u32 | canopen 2.4.1 master and slave over a python-can 4.6.1 virtual bus, one unsigned32 object uploaded and downloaded through two independent object dictionaries |
| uds_isotp_u32 | udsoncan 1.26.1 read and write of one data identifier over can-isotp 2.0.7 on a python-can 4.6.1 virtual bus, with the library's own negative-response and identifier-range refusals |
| doip_uds_tcp_u32 | doipclient 1.3.0 routing activation, diagnostic positive acknowledgement and diagnostic messages over loopback TCP, each carrying the same udsoncan UDS request and response payloads |

These test-only components have no mandatory role in authoring or consumer runtime. Real technology implementations are used for their specified local API calls, not for generalized OEM, accelerator, distributed or hardware interoperability.

## Start with an exact plan

From the repository root:

```sh
python -m oaif wire-plan examples/bindings/observation.yaml count protobuf_u32
python -m oaif wire-encode examples/bindings/observation.yaml examples/bindings/observation.protobuf.plan.json 150
python -m oaif wire-decode examples/bindings/observation.yaml examples/bindings/observation.protobuf.plan.json 089601
python -m oaif binding-catalog
python -m oaif binding-catalog --remaining
python -m oaif model-plan examples/bindings/observation.yaml count vss_sensor_u32
python -m oaif model-export examples/bindings/observation.yaml examples/bindings/models/vss_sensor_u32.plan.json
python -m oaif model-assess examples/bindings/observation.yaml examples/bindings/models/vss_sensor_u32.plan.json examples/bindings/models/vss_sensor_u32.vspec
python -m oaif native-plan examples/bindings/observation.yaml count onnx_cpu_identity_u32
python -m unittest discover -s tests -p test_wire_interop.py -v
```

The plan is an OAIF document, not a native IDL. It contains the contract ID/version/canonical digest, member ID, profile version, technology and review scope; the checker recomputes all fields and refuses any mismatch. Copy the generated plan into a local JSON file before use. To generate an OpenAPI document, create a plan for `http_openapi_u32`, then use `python -m oaif wire-openapi CONTRACT PLAN`. For an event plan use `wire-encode ... VALUE --event-id ID`; decoding preserves occurrence ID and source separately from the review value. Hex is CLI transfer notation only. A deployment needs separately approved mapping and configuration; this CLI cannot connect to a vehicle or server.

## Mandatory verification and evidence

Required repository campaign (Python 3.12 and Node.js including native WebSocket available on PATH, native SDKs and local tools; see setup below):

- 15 wire profiles × 25 deterministic boundary/random uint32 values × 2 directions = **750** cross-language exchanges, using separately written Python and Node.js codecs. Both implementations are project-authored; this is not independent organizational review or complete native SDK certification.
- 13 property-compatible wire profiles × 13 profiles × 5 values = **845** ordered pairwise value projections. This verifies identical data for the exact same member, NOT transport, QoS, authorization or behavioral substitution.
- Known byte vectors, canonical parsing, malformed/trailing data, overflow, coverage, contract pin, range, context and unsupported-member refusal.
- Seven actual synthetic localhost exchanges: HTTP GET, CloudEvents structured HTTP POST, Modbus TCP fixed read, TCP fragmented frame, UDP datagram, native WebSocket, and fixed CoAP GET.
- Eight model projections including checked-in native-syntax artifacts; exact model plan and refusal cases.
- Twenty-five native API/ABI profiles listed above; four additional test methods exercise the six compiled/structure profiles over boundary values, seven exercise the first batch of pinned SDK-stack profiles, four exercise the second batch and two exercise the diagnostic stacks (ISO 14229 UDS over the pinned ISO-TP stack, and the same UDS services carried inside ISO 13400 DoIP messages).
- Exact portable review-payload preservation across the Python validator and Node JSON parser for structured, tensor and exact numeric data. This is not a native transport binding.
- All 103 qualification templates, artifact digest and size checks, stale-catalog and tampered-artifact refusal; no approval inferred.
- Catalog/profile/schema alignment and intentionally blocked complete-qualification gate.
- No skips for missing Node.js or native prerequisites; verification fails if required peer/runtime/header is unavailable. The consolidated CI setup provisions test-only dependencies.

All criteria must be rerun against the exact release candidate. Comprehensive native vendor conformance, official certification suites, real vehicle bus and accelerator/device tests are **NOT RUN**. The project can use external libraries and vendor simulators in additional qualification jobs without adding runtime dependencies to OAIF core.

## Offline evidence intake for every catalog entry

Generate a report for any catalog ID, including planned targets:

```sh
python -m oaif qualification-template CAN-FD > report.json
python -m oaif qualification-assess report.json
# After completing the report, supply each actual local evidence artifact explicitly:
python -m oaif qualification-assess report.json --artifact result=local-test-result.txt
```

The [qualification report schema](../schemas/qualification.schema.json) requires the exact canonical catalog hash, target ID and catalog action. Provide a precise target edition/version, scope, contract identity/version/digest, implementation name/version/source digest and test environment. Nine campaigns cover editions/rights, native implementation, data, interaction, negative/evolution behavior, timing/resources, trust/safety, deployment/devices and independent review. An unresolved campaign stays NOT_RUN; a claimed PASS or FAIL must refer to at least one declared artifact. Record precise applicability in each campaign description; merely writing PASS is not a verified test. Report paths are never followed: artifact files must be explicitly supplied by the caller, regular files, bounded to 64 MiB per artifact and 256 MiB total, and match their declared size and SHA-256. No report executes code, contacts a target or grants access.

A new report returns BLOCKED (exit 2). All supplied artifact bytes and declarations can be checked locally; an apparently complete report returns EVIDENCE_PRESENT_REVIEW_REQUIRED (exit 0), **not qualified**. The report's claimed provenance, applicability, artifact relevance, reviewer independence, signatures and real-world results still need an authorized reviewer. A qualification assessment always reports release_eligibility BLOCKED. No catalog status or release gate is automatically changed.

## Verification environment and prerequisites

The core CLI requires only `requirements.txt`; the expanded campaign requires `requirements-verification.txt`, C compiler, Node.js with native WebSocket, Open MPI runtime, HDF5 serial C library, ONNX Runtime 1.21 CPU native library, and its exact public header, pinned FlatBuffers 25.2.10, Linux CAN FD/XL and Ethernet UAPI headers, the Arrow C Data Interface 18.1.0 header, and the FMI 3.0.2 public headers. The thirteen SDK-stack profiles use only pip-delivered wheels: pyarrow 26.0.1, asammdf 8.8.35 with NumPy, grpcio and grpcio-tools 1.86.1, graphql-core 3.3.2, eclipse-zenoh 1.10.2, CycloneDDS 11.1.1, asyncua 2.2.0, pycapnp 2.3.0, aioquic 1.9.3 with the cryptography 50.0.0 bundled TLS library, ocpp 2.2.0, canopen 2.4.1 and udsoncan 1.26.1, can-isotp 2.0.7 and doipclient 1.3.0 over python-can 4.6.1; none of them needs a system service, broker, directory, router, gateway or hardware, and every exchange is bound to `127.0.0.1` on an ephemeral port or an in-process virtual bus. Linux Ubuntu CI installs native tools and verifies the downloaded headers against SHA-256 pins. No requirement for these packages is imposed on an OAIF consumer.

Install local test prerequisites on a supported Linux test machine using the repository workflow as the reference. For ONNX, provide an existing native runtime 1.21 (or the pinned `onnxruntime==1.21.0` wheel containing its native library), set `OAIF_ORT_INCLUDE` to the verified header directory, and optionally `OAIF_ORT_LIB` to the exact native library path. The test verifies SHA-256 `7783e9664bdb0b1b36145b5c8587dd1bc9a399aa000edf2e3dd03003cafc6882` of the upstream [MIT-licensed v1.21.0 header](https://github.com/microsoft/onnxruntime/blob/v1.21.0/include/onnxruntime/core/session/onnxruntime_c_api.h) (Git blob b2f3d95e00a88a348b4590fb16ff153cdfa10a29). It is downloaded for the test environment, not incorporated into OAIF. The source-authored fixed graph is constructed offline and never loads an arbitrary external model in this test. The complete CI's external package installation and runtime availability need actual CI confirmation.

```sh
python -m pip install -r requirements-verification.txt
# After provisioning the native libraries, Node.js and verified headers:
OAIF_ORT_INCLUDE=/your/verified/onnx-header-directory \
OAIF_ARROW_INCLUDE=/your/verified/arrow-header-root \
OAIF_FMI_INCLUDE=/your/verified/fmi-header-directory \
python -m unittest discover -s tests -v
```

The additional exact public [Arrow C header](https://github.com/apache/arrow/blob/apache-arrow-18.1.0/cpp/src/arrow/c/abi.h) and [FMI 3.0.2 headers](https://github.com/modelica/fmi-standard/tree/v3.0.2/headers) are downloaded only for tests; pins are recorded in the workflow and checked again by the tests. The official FlatBuffers Python SDK is pinned to 25.2.10; this campaign uses original OAIF schema text but does not invoke flatc. Linux frame fixtures use the platform's installed UAPI headers, not a physical bus. The example FMI modelDescription is illustrative and has not been XSD-validated.

Local test environment: Python 3.12.16; Node.js 24.24.0; GCC 14.2; Open MPI 5.0.7 (local two ranks; hwloc warned that sysfs topology is unavailable); NumPy 2.3.5; websockets 16.0; MCP 1.29.0 (the SDK emitted a field-definition warning, but resource requests passed); ONNX Runtime native 1.21 C API. Dev headers and SDKs for many other targets, real vehicle bus, qualified devices and full accelerator toolchains were not available. The OpenCL loader returned no platform in the local probe; that is not an accelerator qualification. The ONNX CPU test specifically does not demonstrate GPU inference.

## Complete-binding acceptance gate (future admitted evidence)

For **each** catalog entry, expand the profile and record evidence with exact versions and immutable artifact identities. Complete means complete for an explicitly versioned binding scope, not every firmware, device, OEM or conceivable use case. Required (or justified not applicable by independent review):

| Campaign | Acceptance evidence |
| --- | --- |
| Specification and rights | Exact target specification edition/options, public or approved artifacts and legal/rights review; separate versioned mapping document |
| Coverage | All in-scope member kinds, type and resource limits, units, errors, access, mandatory extensions, profiles; explicit noncoverage and optionality |
| Native implementation | Real supported importer/exporter/codec, independent/native producer and consumer, documented build and version pins; prove native artifacts are usable |
| Bidirectional equivalence | Positive vectors, boundaries, random/property tests, semantic round-trip, approved conversions, no silent required loss; directional coverage |
| Failure and evolution | Malformed/truncated/duplicate/stale/unknown values, unsupported optional and mandatory semantics, version changes, replay/ordering/correlation, failure recovery |
| Timing and resources | Actual target worst-case/observed performance, bounded allocation/queues, concurrency and backpressure, clock/accuracy, ownership and device interoperability |
| Safety and trust | Applicable independently verified access/security/privacy, credentials/identity/policy, revocation/fallback, hazard assumptions; no implicit control authority |
| Deployment | Native integration, multi-vendor/target matrix, relevant real hardware/network tests, build/test artifacts, versioned qualification report and independent review |
| Release | Approved exact digest-versioned evidence, no outstanding mandatory gaps, downstream cutover separately approved |

No runtime or transport has blanket authorization. Commercial and proprietary families need publisher rights and native tooling. Regional standards require local expertise, edition and jurisdiction checks. The registry must evolve as new standards appear, rather than inventing unsupported coverage. A failed, missing or unverified requirement blocks admission.

## Priority for expanding beyond the reference slices

1. Automotive semantic catalogs and model exchange: VSS, IFEX, ARXML, Yoriito; import/export with exact model equivalence.
2. Native automotive transport and measurement: SOME/IP, CAN/DBC, CAN FD, LIN, diagnostic and ASAM data; authorized simulator or hardware.
3. Independent DDS/ROS 2/Zenoh, MQTT/CoAP, gRPC and industrial protocol stacks; complete async, event/stream and QoS cases.
4. HPC/AI: ONNX, Arrow, DLPack and device-specific buffer/compute interoperability; actual accelerators.
5. Native components/ABI, WIT/WASI; charging, regional V2X, fleet/ITS profiles; license-cleared domain conformance.
6. Cross-family compositions, performance, safety and zero-trust campaigns; approved independent implementations and release.

A successful data exchange is a prerequisite — never a substitute — for full binding qualification.
