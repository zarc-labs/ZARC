# Research and standards register — candidate evaluation sources

These public entry points support the design rationale. No full-text licensed standard is reproduced and no conformance or legal clearance is asserted. Edition and license must be pinned in each admitted binding; public visibility is not permission to copy.

| Reference | Role |
| --- | --- |
| [YAML 1.2.2](https://yaml.org/spec/1.2.2/) | Human-readable format; OAIF constrains the feature set |
| [RFC 8259](https://www.rfc-editor.org/rfc/rfc8259) | JSON syntax and numeric interoperability |
| [JSON Schema 2020-12](https://json-schema.org/draft/2020-12) | Structural validation; separate semantic checker |
| [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785) | Canonicalization comparison; not asserted as adopted |
| [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119), [RFC 8174](https://www.rfc-editor.org/rfc/rfc8174) | Requirement vocabulary |
| [IFEX](https://covesa.github.io/ifex/specification/) | Technology-neutral exchange and composable models |
| [COVESA VSS](https://covesa.github.io/vehicle_signal_specification/) | Vehicle signal taxonomy |
| [COVESA uServices](https://github.com/COVESA/uservices) | Vehicle service descriptions |
| [AUTOSAR](https://www.autosar.org/standards/) | Classic and Adaptive interoperability, E/E integration |
| [Eclipse Automotive API Framework](https://projects.eclipse.org/projects/automotive.autoapiframework) | Lean application model and generation workflow |
| [Eclipse S-CORE](https://eclipse.dev/score/) | Modular candidate integration ecosystem |
| [Eclipse uProtocol](https://uprotocol.org/) | Transport-independent communication |
| [OMG IDL](https://www.omg.org/spec/IDL/) / ISO/IEC 19516 | Language-neutral type/IDL mapping |
| [OMG DDS](https://www.omg.org/spec/DDS/) | Data-centric QoS and offered/requested matching |
| [OMG DDS-XTypes](https://www.omg.org/spec/DDS-XTypes/) | Type evolution, assignability and representation-specific mapping |
| [Protobuf language guide](https://protobuf.dev/programming-guides/proto3/) | Field numbering, presence and schema evolution |
| [ROS 2 actions](https://design.ros2.org/articles/actions.html) | Long-running request, feedback and cancellation |
| [OPC UA Companion Specifications](https://opcfoundation.org/about/opc-technologies/opc-ua/ua-companion-specifications/) | Reusable semantic information models |
| [ASAM](https://www.asam.net/standards/) | Diagnostics, engineering, measurement and simulation |
| [OpenAPI](https://spec.openapis.org/oas/) / [AsyncAPI](https://www.asyncapi.com/docs/) | HTTP and event interface export |
| [Protobuf](https://protobuf.dev/) / [Buf](https://buf.build/docs/breaking/) | Schema and change checking |
| [Smithy](https://smithy.io/2.0/spec/index.html) / [TypeSpec](https://typespec.io/docs/) | Semantic validation and emitter architecture |
| [W3C WoT Thing Description](https://www.w3.org/TR/wot-thing-description11/) | Small interaction vocabulary and self-description |
| [JASPAR Yoriito](https://yoriito.dev/) | Japanese vehicle API compatibility evaluation |
| [Android Automotive](https://source.android.com/docs/automotive) | VHAL, AIDL and vehicle services mapping |
| [SOAFEE](https://www.soafee.io/) | Cloud-native automotive deployment principles |
| [ONNX IR](https://onnx.ai/onnx/repo-docs/IR.html) | Tensor shape/type and model contract semantics |
| [SYCL](https://registry.khronos.org/SYCL/) | Heterogeneous compute |
| [Arrow](https://arrow.apache.org/docs/format/Columnar.html) / [DLPack](https://dmlc.github.io/dlpack/latest/) | In-memory columnar and tensor interchange |
| [CloudEvents](https://cloudevents.io/) | Event context metadata |
| [WIT component model](https://component-model.bytecodealliance.org/) | Portable typed component interfaces |
| [FMI 3](https://fmi-standard.org/docs/3.0/) | Simulation and scheduled execution |
| [MCP](https://modelcontextprotocol.io/) | Typed agent tooling, hints not security |
| [NIST SP 800-207](https://csrc.nist.gov/pubs/sp/800/207/final) | Zero trust principles |
| [NIST AI RMF](https://www.nist.gov/itl/ai-risk-management-framework) | AI risk management |
| [OMG ReqIF](https://www.omg.org/reqif/) | Cross-organization requirements exchange |
| [Backstage catalog](https://backstage.io/docs/features/software-catalog/) / [Pact](https://docs.pact.io/) | Discovery and provider/consumer verification workflow |
| [ISO 9241-210](https://www.iso.org/standard/77520.html) | Human-centered design |
| ISO 26262, ISO 21448, ISO/SAE 21434, ISO 24089, ISO/PAS 8800 | Applicability and independent automotive assurance evaluation |

European, American, Japanese, Chinese, Korean, Indian and other regional catalogs, suppliers and regulatory ecosystems are in future mapping evaluation scope. Do not infer access to nonpublic OEM interfaces. External standards provide complementary layers, not a mandate to incorporate dozens of dependencies.

The binding register adds publisher entry points for the specific global and regional evaluation targets; see [global binding catalog](../bindings/catalog.json). The executable slice references are pinned by the candidate profile specification, not qualified native-stack or vendor versions.
