# Interoperability, evolution and integration

## Contracts, capabilities and deployment

The contract declares meaning. A binding declares exactly how a target technology represents that meaning and how observable behavior is preserved. A provider offer identifies the exact contract digest/version, binding, supported optional capability subset, operating bounds, identity, qualification evidence and validity interval. A consumer requirement identifies the expected contract, compatible mappings, mandatory capabilities, security policy and target-specific performance/availability needs. These are engineering inputs, not automatically trusted advertisements. The candidate defines binding review records, not a discovery wire protocol or automatic runtime deployment tool.

A deployment chooses a verified provider/binding and records that choice, source digest, configuration, policy and observed evidence. Static deployments may resolve entirely at build time. For discovery, a separately authorized implementation uses policy-constrained matching; it refuses unavailable or incompatible mandatory capabilities. A dynamic configuration is a new bounded decision inside the approved envelope, not a modification of the immutable interface. Handle state ownership, interruptions, stale data and rollback before switching providers.

## Binding review record

`schemas/binding.schema.json` defines a review artifact. Its contract reference includes ID, version and exact normalized SHA-256. Every source member has one mapping entry including a target identifier (a reference to one or more endpoints/fields in the pinned binding design, not necessarily a simple name), status (exact, conditional, lossy, unsupported), assumptions and evidence references. A mapping with no target is unsupported. Exact and conditional classifications are proposals until independently tested; conditional mappings identify assumptions; lossy mappings enumerate lost semantics. Implementation admission MUST reject unsupported or lossy required semantics; an optional feature can be omitted only if the approved contract explicitly permits it. The draft checker verifies correspondence, digest, member coverage and classification fields, not wire equivalence. It reports `REQUIRED_MAPPING_BLOCKED` when a required member is unsupported or lossy, and otherwise `REVIEW_REQUIRED`; degraded optional members are listed explicitly and not eligible for execution as conforming members. The record's validity is distinct from mapping eligibility; the binding command exits successfully for a structurally valid negative review record. Consumers MUST read the disposition, never infer connection permission from an exit code or presence of evidence references.

A real binding specification defines representation for primitive values, overflow and rounding, optional vs nullable, type identifiers, enum/union evolution, bounded lengths, endianness, layout/alignment/ABI when applicable, timestamp domain, reference frame, status and error codes, correlation, sequence, delivery/QoS, deadlines, cancellation, recovery, identity and authorization, supported versions and limitations. Native buffers specify lifetime, ownership, synchronization, alignment, memory domain, accessibility, transfer and explicit fallback; a shared pointer is never a universal wire address. Timing and actual resource limits are verified on the implementation, not derived solely from the mapping.

## Technology targets (see global evaluation register and limited executable slices)

| Domain | Existing approach | OAIF role |
| --- | --- | --- |
| Automotive services | AUTOSAR Classic/Adaptive ARXML, SOME/IP, Franca, CommonAPI, COVESA IFEX/uServices, Eclipse uProtocol, Eclipse S-CORE | Import/export and binding research |
| Vehicle data | COVESA VSS/VISS, Android Automotive VHAL/VSIDL/AIDL | Semantic vocabulary and mapping |
| Embedded networks | CAN/CAN FD/CAN XL, LIN, FlexRay, DBC, LDF, FIBEX | Explicit encoding/network mapping |
| Real-time distributed | OMG IDL, DDS/XTypes/RTPS, Zenoh, TSN | QoS, data and transport bindings |
| Diagnostics | ASAM ODX/OTX/SOVD, UDS/DoIP, XCP/A2L/MDF | Existing domain contracts and data exchange |
| Cloud/IoT | OpenAPI, AsyncAPI, MQTT, CoAP, CloudEvents, W3C WoT | Remote/event discovery and payload mappings |
| Industrial and robotics | ROS 2, OPC UA companion models, ISO 23150, ASAM OSI | Action, stream, frame, sensor semantics |
| Data/AI | ONNX, DLPack, Apache Arrow | Artifact/tensor/buffer and data mappings |
| Acceleration | SYCL, OpenCL, vendor APIs | Compute/device bindings, no mandatory backend |
| Components | C ABI, POSIX where applicable, Rust, WIT/WASI | Native or portable component bindings |
| Simulation | FMI, SSP, ASAM OpenSCENARIO/OpenDRIVE | Virtual time, replay, model interfaces |
| Requirements | OMG ReqIF | Trace and requirement exchange |
| AI tools | MCP | Explicitly authorized read-only/approved operation projection, not a trust boundary |
| Other vehicle domains | ISO 15118/OCPP, SAE J1939/FMS, V2X standards, regional OEM profiles | Domain-specific evaluation |

The [global binding program](../bindings/README.md) defines the executable slices, scope and qualification gate. The core binding review records remain distinct from versioned single-member wire plans. A tested slice does not establish full native-stack compatibility.

Imported specifications are untrusted content until checked; no automatic execution of embedded code or supplied generators. Referencing external standards does not grant reproduction rights or compliance. Pin exact external standards/versions and licenses during actual binding admission; use clean-room independent mappings when permitted. Do not copy restricted OEM contracts into the public catalog.

## Evolution

Contract ID and member/type identifiers remain stable within a compatible version lineage. A new major version may introduce incompatible change; minor/patch numbers do not by themselves prove compatibility. Changes in type or field meaning, unit, bounds, optionality, ordering, outcome semantics, timing, access, permission, state, resource or ABI are separately assessed in both directions. Existing deployed contracts are immutable; publish a new version, document change and accept or reject a specific provider/consumer pair. No automatic conversion of unknown enum values or null/absent/default. Do not reuse removed IDs/codes.

The candidate compare command only reports identical contract or identical model excluding root version and description as equivalent declaration; all other changes are NOT_PROVEN, including metadata/order changes that could be benign. It reports identity mismatch for distinct IDs. A structural similarity is not behavioral equivalence, ABI compatibility or release qualification. Future compatibility automation must prove directional substitution under declared assumptions, including mapping loss and resource bounds; a conservative false negative is preferable to a false positive.

## Supplier acceptance

Exchange canonical contract, applicable bindings, dependency/rights information, source digest, test plan/results and release status. A supplier's test pass is specific to its target/configuration. OEM evaluates acceptance criteria and independently reruns applicable tests. Change and withdrawal propagate through controlled versioning and evidence, not silently replacing an artifact at its previous address.

## Heterogeneous composition review

Keep contracts focused on independently verifiable guarantees. Compose an embedded hard real-time contract, a stateless cloud contract, a stateful service and a device-specific accelerator contract without intersecting their unrelated profile requirements. A graph is a review-only manifest, not an additional interface language. Its `contracts` map pins exact validated contract IDs, versions, and canonical SHA-256 by local aliases; `components` declares each component's provided and required contracts; `connections` names the provider, consumer and contract alias. Connection endpoints MUST explicitly provide and require the same exact contract, not just similar names. Same ID/version with different content is rejected, and unknown roles and unreferenced pins are rejected. All requirements must have at least one potential provider; multiple providers do not prove redundancy or authorize failover. Each component may keep distinct internal state, resources and policies; contract roles neither imply an authorization grant nor a deployment decision. Optional members do not make a whole required contract optional.

`oaif composition` verifies an exact offline set of supplied contract documents against the graph, never fetches a URI or runs a connector. Missing required connections report `REQUIRED_CONNECTION_BLOCKED`; ambiguous routing, instance cardinality, cycle feasibility, multi-provider selection, interface equivalence across IDs, latency budgets, resources, state interactions and end-to-end safety remain engineering evidence obligations. The topology can contain cycles: actual scheduling/deadlock analysis is separate. The check is not a bundle deployment or proof of interoperability. Use separately qualified mappings for distinct source and target contracts.

Read the [existing/future coverage review](future-interoperability.md) for a crosswalk and admission process.
