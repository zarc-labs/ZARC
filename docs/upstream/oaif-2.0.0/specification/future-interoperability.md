# Existing and future interoperability — engineering review

**Design rule: represent what is known, preserve what is external, refuse what is unproven.**
The framework is intentionally not an all-purpose runtime, IDL, transport, operating system, AI engine, safety monitor or global signal catalog. The small contract core remains independent of all of them. A customer should see a readable contract card; a supplier should receive the exact contract plus its relevant binding and evidence; an implementation may keep its native technology.

## Coverage by layer and evidence

| Layer | Candidate mechanism | Boundary |
| --- | --- | --- |
| Semantic intent | properties, operations, actions, events, streams | New interaction semantics need an admitted extension or dialect revision |
| Data | bounded primitives, aggregate and tensor types, external artifact pins | Foreign formats and recursive, graph, sparse or specialized models require their own checked semantics |
| Nonfunctional guarantees | composable profiles and facets | Additional domain laws, temporal semantics and device policies need exact extensions and evidence |
| Technology | review mapping record, classification and explicit optionality | No adapter implementation or target equivalence asserted |
| System | pinned composition review graph | No scheduling, runtime matchmaking, trust, deployment or cross-contract substitution proof |
| Evolution | independent contract versions, exact normalized digest, mandatory extension admission | No implicit compatibility based on version or unknown future concepts |
| Assurance | explicit requirements and separate evidence | Runtime, safety, security and production decisions remain independent |

## Technology crosswalk

The following is a design feasibility review, not a catalog of fully implemented adapters. The [global binding program](../bindings/README.md) contains the detailed executable slices and open qualification targets. The named native specifications are examples, not mandatory libraries. Consult the [source register](references.md) and pin applicable versions, profiles and licensing per actual mapping. No proprietary OEM descriptions were used.

| Existing interface family | Typical representation in OAIF | What must be preserved or added by a binding/extension |
| --- | --- | --- |
| AUTOSAR Classic / ARXML, DBC, LDF, FIBEX, CAN/CAN FD/CAN XL, LIN | typed properties/events/streams, scalar units/ranges, embedded and timing facets; external document pins when needed | Frame layout, signal start bits, multiplexing, scaling, invalid/reserved encodings, scheduling, counters, network management and E2E behavior; preserve existing artifacts rather than guess |
| AUTOSAR Adaptive, SOME/IP, Franca/CommonAPI, IFEX, uProtocol, Eclipse S-CORE | property/operation/event, errors, state or distribution | Service/instance/method/event-group IDs, discovery lifecycle, request correlation, transport status and deployment; no runtime replacement |
| COVESA VSS/VISS, Android Automotive VHAL | vehicle data paths, units, read and effectful write | Native IDs, access, area/zone, permissions, availability, timestamp domain, taxonomy version; align meaning and transformations explicitly |
| OMG IDL, DDS/XTypes, RTPS, Zenoh | records/unions/sequences, event/stream, QoS facets | keyed instances, type assignability and evolution, member IDs, reliability/durability/deadline/history, offered vs requested QoS and serialization |
| Protobuf/gRPC, Apache Avro, FlatBuffers, Cap'n Proto | records, enums, union/nullable, operation/stream; pinned external schemas where useful | Numeric field tags/reservations, defaults/presence, unknown-field handling, recursion, schema resolution, ordering and streaming direction; no equivalence inferred by name |
| HTTP/OpenAPI, GraphQL, AsyncAPI, MQTT, CoAP, CloudEvents, W3C WoT | property, operation, event, stream; cloud/distributed/IoT profiles | Routes, status codes, streaming direction, channels, correlation, content type, topic addressing/QoS, interaction forms and event context |
| Diagnostics: ODX/OTX/SOVD, UDS/DoIP, XCP/A2L/MDF | diagnostic/measurement operations and streams; pinned external artifacts | Service and parameter IDs, sessions, coding, status, units, transport and evidence; domain permissions and implementation qualification |
| ROS 2, OPC UA, ASAM OSI, industrial robotics/humanoid systems | actions with goal, progress, terminal response; streams, timing and frames | Goal identities, feedback/result/cancel races, QoS, transform graphs, node/namespace identities, joint/contact semantics, coordinate/clock rules; independent physical safety |
| ONNX, DLPack, Arrow, accelerator APIs, HPC | tensor and typed inference/compute operations, device/resource profiles, external model/schema pin | Dynamic/symbolic/sparse shapes, precision/quantization, graph semantics, shared-memory lifetime, alignment, device synchronization, batching, backpressure and actual compute/resource guarantees |
| C ABI, POSIX, Rust, WIT/WASI and native shared memory | typed operations/properties with compute/resource facets | Calling convention, ABI layout, handle/resource ownership, borrow scope, alignment, memory consistency, thread/lifetime rules; process-local handles cannot be portable identifiers |
| FMI/SSP, OpenSCENARIO/OpenDRIVE, digital twins | simulation/action/event/stream, explicit virtual clock, external models | Step scheduling, causality, clocks, interpolation/rollback, model state and model validation; no automatic equivalence between physical and virtual time |
| MCP and future AI/agent interfaces | read-only tool projection, explicit effect, agent/trust constraints, typed data | Tool discovery, authorization outside model output, approval, validation, provenance, uncertainty, rate/budget and fallback; no self-authorizing generated calls |
| Future transport, hardware or data system | same core if semantics are expressible; external schema pin and mandatory extension otherwise | New evidence, independently admitted semantic definition, reference and alternate implementations, mapping and tests before use |

Many mappings are many-to-one or one-to-many (for example one action may require several native messages). Record a stable mapping identifier and an external design reference instead of treating a target name as a full binding. A graph may contain interfaces from several of these families simultaneously; no single common bus or lowest-common-denominator encoding is required.

## Decision procedure for any unfamiliar technology

1. **Recognize:** classify the intended interaction and observable guarantees. If the five core kinds and profiles fully express them, keep the simplest native OAIF contract.
2. **Preserve:** when the payload depends on external definitions, pin the exact schema or transitive manifest, selector, format, version and bounds. Do not lose fields, units, layouts or semantics by coercion.
3. **Extend:** if an essential obligation is not represented, declare a namespaced mandatory extension with exact specification artifact identity and scope. Publish a machine-readable schema, semantics, test vectors, compatibility rules and independent admission process; unsupported readers stop. Optional metadata MUST NOT encode a hidden obligation.
4. **Map:** specify all relevant target interactions and their constraints. Every required member must have a proven faithful implementation under declared assumptions; a conditional mapping is not accepted unless its assumptions actually hold and evidence is independently verified. Lossy/unsupported optional members may be omitted and reported unavailable; do not activate them as compliant.
5. **Compose:** select exact independently reviewable contracts for each subsystem. Verify the proposed roles and required edges offline; separately resolve native identity, deployment, selection and end-to-end guarantees.
6. **Qualify:** test input/output and failure behavior, concurrency, boundary values, version changes, resource use, clocks, safety and trust on the actual target. Validate directionality and evidence; reject or constrain any unsupported required behavior. Trace approval to immutable artifacts.
7. **Evolve:** publish new immutable contracts/extensions or format dialects; repeat mapping and qualification for affected pairs. Never auto-approve a new runtime or AI-generated contract because it parses.

The framework is extensible to previously unknown families by design. It cannot guarantee that every future concept fits the existing core or can be translated with bounded latency or without information loss. Some applications will require a new semantics revision, some mappings cannot be made at all, and the safest valid engineering outcome is refusal. This is a deliberate feature: future compatibility is earned, not presumed.

## Demonstrated evidence and next gate

The reference campaign checks synthetic source contracts, declared external identity (not actual content), blocked mandatory extensions, required/optional mapping disposition and exact composition pins/roles. The example mixed graph bridges separate embedded, accelerated AI, external data and cloud contract declarations. This proves structural review capability only. The next qualification campaign should implement independent native adapters for at least AUTOSAR or IFEX, DDS/ROS 2, OpenAPI/AsyncAPI and one constrained network/accelerator format using versioned rights-cleared examples; verify bidirectional semantic preservation, fail cases, actual performance and security constraints. Until that campaign and subsequent approval, no single listed technology has an independently qualified OAIF 2.0.0 binding.

The candidate now exercises 15 explicitly scoped uint32 wire profiles across separate Python and Node.js implementations and seven actual localhost exchanges, eight native-syntax model projections and twenty-five native API/ABI slices. See the [global binding program](../bindings/README.md). These are bounded reference slices only; native targets and complete semantic coverage remain open. The global catalog completion gate returns BLOCKED.

A contract-pinned offline review-payload envelope preserves all supported review-value types across interoperable JSON tools without making JSON the mandatory runtime encoding. External qualification reports can be prepared for each catalog entry with the version and nine evidence campaigns described in the binding program; no self-reported claim creates runtime approval.
