# Standards references

These public entry points support the design rationale. No full-text licensed standard is reproduced and no conformance or legal clearance is asserted. Edition and license must be pinned in each admitted binding: a binding record whose `technology_version` names a concrete release (a version-bearing token) must carry a `rights` entry pinning the edition, an SPDX-shaped licence expression, where that licence was read and whether the claim is a declared expression or an unverified assertion, and the reference checker validates that expression's form mechanically. A record naming only a placeholder technology version may leave `rights` undeclared; the checker then reports `rights_pinned: NOT_PINNED` beside `licence_clearance: NOT_ASSESSED`. Neither field, and no value of either, is a rights clearance, a legal determination or permission to copy, and public visibility is not permission to copy.

The references below identify public syntax and semantic sources used to define OAIF. They do not imply
adoption of an external protocol, certification, legal clearance or interoperability result. OAIF claims
only the rules explicitly written in this repository and the properties checked by its offline tools.

| Reference | Edition | Role |
| --- | --- | --- |
| [YAML 1.2.2](https://yaml.org/spec/1.2.2/) | 1.2.2 (url) | Human-readable format; OAIF constrains the feature set |
| [RFC 8259](https://www.rfc-editor.org/rfc/rfc8259) | RFC 8259 (url) | JSON syntax and numeric interoperability; an RFC number names one immutable text |
| [JSON Schema 2020-12](https://json-schema.org/draft/2020-12) | 2020-12 (url) | Structural validation; separate semantic checker |
| [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785) | RFC 8785 (url) | Canonicalization comparison; not asserted as adopted |
| [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119), [RFC 8174](https://www.rfc-editor.org/rfc/rfc8174) | RFC 2119, RFC 8174 (url) | Requirement vocabulary |
| [IFEX](https://covesa.github.io/ifex/specification/) | NOT_VERIFIED | Technology-neutral exchange and composable models |
| [COVESA VSS](https://covesa.github.io/vehicle_signal_specification/) | NOT_VERIFIED | Vehicle signal taxonomy |
| [COVESA uServices](https://github.com/COVESA/uservices) | NOT_VERIFIED | Vehicle service descriptions |
| [AUTOSAR](https://www.autosar.org/standards/) | NOT_VERIFIED | Classic and Adaptive interoperability, E/E integration; a rolling portal, so an admitted binding must pin a release rather than this entry point |
| [Eclipse Automotive API Framework](https://projects.eclipse.org/projects/automotive.autoapiframework) | NOT_VERIFIED | Lean application model and generation workflow |
| [Eclipse S-CORE](https://eclipse.dev/score/) | NOT_VERIFIED | Modular candidate integration ecosystem |
| [Eclipse uProtocol](https://uprotocol.org/) | NOT_VERIFIED | Transport-independent communication |
| [OMG IDL](https://www.omg.org/spec/IDL/) / ISO/IEC 19516 | ISO/IEC 19516:2020, IDL 4.2 (catalogue 2026-12-20) | Language-neutral type/IDL mapping; the ISO adoption of OMG IDL is numbered 19516, edition 2020, and carries the 4.2 syntax |
| [OMG DDS](https://www.omg.org/spec/DDS/) | NOT_VERIFIED | Data-centric QoS and offered/requested matching |
| [OMG DDS-XTypes](https://www.omg.org/spec/DDS-XTypes/) | NOT_VERIFIED | Type evolution, assignability and representation-specific mapping |
| [Protobuf language guide](https://protobuf.dev/programming-guides/proto3/) | proto3 (url) | Field numbering, presence and schema evolution |
| [ROS 2 actions](https://design.ros2.org/articles/actions.html) | NOT_VERIFIED | Long-running request, feedback and cancellation |
| [OPC UA Companion Specifications](https://opcfoundation.org/about/opc-technologies/opc-ua/ua-companion-specifications/) | NOT_VERIFIED | Reusable semantic information models; each companion specification is its own edition |
| [ASAM](https://www.asam.net/standards/) | NOT_VERIFIED | Diagnostics, engineering, measurement and simulation; a standards portal, not one document |
| [OpenAPI](https://spec.openapis.org/oas/) / [AsyncAPI](https://www.asyncapi.com/docs/) | NOT_VERIFIED | HTTP and event interface export |
| [Protobuf](https://protobuf.dev/) / [Buf](https://buf.build/docs/breaking/) | NOT_VERIFIED | Schema and change checking |
| [Smithy](https://smithy.io/2.0/spec/index.html) / [TypeSpec](https://typespec.io/docs/) | 2.0 (url) | Semantic validation and emitter architecture; the edition named is Smithy's |
| [W3C WoT Thing Description](https://www.w3.org/TR/wot-thing-description11/) | NOT_VERIFIED | Small interaction vocabulary and self-description |
| [JASPAR Yoriito](https://yoriito.dev/) | NOT_VERIFIED | Japanese vehicle API compatibility evaluation |
| [Android Automotive](https://source.android.com/docs/automotive) | NOT_VERIFIED | VHAL, AIDL and vehicle services mapping |
| [SOAFEE](https://www.soafee.io/) | NOT_VERIFIED | Cloud-native automotive deployment principles |
| [ONNX IR](https://onnx.ai/onnx/repo-docs/IR.html) | NOT_VERIFIED | Tensor shape/type and model contract semantics |
| [SYCL](https://registry.khronos.org/SYCL/) | NOT_VERIFIED | Heterogeneous compute |
| [Arrow](https://arrow.apache.org/docs/format/Columnar.html) / [DLPack](https://dmlc.github.io/dlpack/latest/) | NOT_VERIFIED | In-memory columnar and tensor interchange |
| [CloudEvents](https://cloudevents.io/) | NOT_VERIFIED | Event context metadata |
| [WIT component model](https://component-model.bytecodealliance.org/) | NOT_VERIFIED | Portable typed component interfaces |
| [FMI 3](https://fmi-standard.org/docs/3.0/) | 3.0 (url) | Simulation and scheduled execution |
| [MCP](https://modelcontextprotocol.io/) | NOT_VERIFIED | Typed agent tooling, hints not security |
| [NIST SP 800-207](https://csrc.nist.gov/pubs/sp/800/207/final) | 800-207 (url) | Zero trust principles |
| [NIST AI RMF](https://www.nist.gov/itl/ai-risk-management-framework) | NOT_VERIFIED | AI risk management |
| [OMG ReqIF](https://www.omg.org/reqif/) | NOT_VERIFIED | Cross-organization requirements exchange |
| [Backstage catalog](https://backstage.io/docs/features/software-catalog/) / [Pact](https://docs.pact.io/) | NOT_VERIFIED | Discovery and provider/consumer verification workflow |
| [ISO 9241-210](https://www.iso.org/standard/77520.html) | ISO 9241-210:2019 (catalogue 2026-12-20) | Human-centered design; part 210 of the 9241 series, edition 2019 |
| ISO/IEC/IEEE 42010 | ISO/IEC/IEEE 42010:2022, 2nd ed. (catalogue 2026-12-20) | Architecture description: stakeholders, concerns, viewpoints, views and correspondences, as used by [the architecture description](architecture.md) 'Viewpoints and correspondences'. No entry-point URL is cited because none was fetched; the edition is read from the ISO/IEC JTC 1 catalogue listing |
| ISO 26262 | NOT_VERIFIED | Road vehicles functional safety. A multi-part series cited here as a series: no part, edition or clause is asserted, because the licensed text is not in this repository |
| ISO 21448 | NOT_VERIFIED | Road vehicles, safety of the intended functionality. Title read from a public listing on 2026-12-20; part and edition not verified |
| ISO/SAE 21434 | NOT_VERIFIED | Road vehicles, cybersecurity engineering. Cited without a part or edition; not verified |
| ISO 24089 | NOT_VERIFIED | Road vehicles, software update engineering. Not verified |
| ISO/PAS 8800 | NOT_VERIFIED | Road vehicles, safety and artificial intelligence. A publicly available specification, not an International Standard; title read from a public listing on 2026-12-20, edition not verified |

Edition markers identify the cited URL or dated catalogue. NOT_VERIFIED means the edition still needs independent verification. Each projection remains subject to rights and applicability review.
