# Candidate requirements and verification trace

Status values below describe evidence scope, never product acceptance. Every requirement has an identifier, observable intent and planned/checkable evidence. "Reference check" refers only to the local authoring checker and its tests; independent and target-level qualification remain NOT RUN.

| ID | Proposed obligation | Evidence/assessment |
| --- | --- | --- |
| OAIF2-001 | One implementation-independent contract model | Architecture/core/schema; inspect |
| OAIF2-002 | Human-readable controlled YAML and equivalent JSON | Reference check: test_yaml_json_equivalent |
| OAIF2-003 | Deterministic canonical JSON and digest | test_canonical_sorting_and_utf8; independent cross-language reproduction pending |
| OAIF2-004 | Reject ambiguous, duplicate, malformed and oversized inputs | test_bad_source, test_oversize |
| OAIF2-005 | Stable domain identity and independent contract/version dialect | test_structural_errors |
| OAIF2-006 | Closed core type system, unresolved/cyclic reference refusal; external formats explicitly pinned | test_type_errors |
| OAIF2-007 | Bounded structures, enum/union, nullable/optional distinction | test_all_examples, test_type_errors; independent payload implementation pending |
| OAIF2-008 | Exact numeric limits and no silent precision loss | test_exact_ranges; wire tests pending |
| OAIF2-009 | Describe property, operation, action, event and stream | test_all_examples; behavioral trace pending |
| OAIF2-010 | Async delivery, lifecycle and cancellation semantics | test_lifecycle_and_adapt, test_trust_and_effects; runtime cancellation campaign pending |
| OAIF2-011 | Compose profiles and reject incompatible declarations | test_profile_registry_alignment_and_coverage, test_profile_conflict |
| OAIF2-012 | Finite resource requirements for embedded and high-volume data | test_profile_conflict, test_all_examples; target resource proof pending |
| OAIF2-013 | Real-time timing and clock domains declared separately | test_profile_conflict, test_hard_realtime_discovery; measurement pending |
| OAIF2-014 | Explicit caller-visible state and recovery | test_lifecycle_and_adapt; runtime trace pending |
| OAIF2-015 | Explicit trust and permission requirements | test_trust_and_effects; enforcement pending |
| OAIF2-016 | Physical effects require safety and timing constraints | test_trust_and_effects; independent safety assessment pending |
| OAIF2-017 | Declare distributed discovery and partition behavior | test_hard_realtime_discovery; network failure tests pending |
| OAIF2-018 | Restrict adaptation to approved choices | test_lifecycle_and_adapt; dynamic selection testing pending |
| OAIF2-019 | AI model identity, uncertainty, resource and fallback requirements | test_all_examples; model/evaluation evidence pending |
| OAIF2-020 | Agent capability and effect restrictions | test_trust_and_effects; runtime authorization pending |
| OAIF2-021 | Device-aware tensor, buffer ownership and synchronization | test_buffer_and_frames, test_all_examples; target measurement pending |
| OAIF2-022 | Robot frame/time semantics | test_buffer_and_frames; physical qualification pending |
| OAIF2-023 | Clock-aware simulation and replay | test_lifecycle_and_adapt; simulation reproduction pending |
| OAIF2-024 | Diagnostics correlation and privacy | test_all_examples; system tests pending |
| OAIF2-025 | Optional binding with exact source reference and declared loss | test_binding_example, test_binding_errors; all actual adapter conformance pending |
| OAIF2-026 | Explicit conservative change classification | test_comparison; stronger directional proof pending |
| OAIF2-027 | Offline authoring and role-appropriate generated views | test_cli; customer usability tests pending |
| OAIF2-028 | No mandatory runtime, cloud, vendor or AI | Architecture review; independent consumer implementations pending |
| OAIF2-029 | External standards evaluation, licensing and provenance | references and governance; rights clearance pending |
| OAIF2-030 | No silent release admission, certification or cutover | release-gates.json; exact independent approval required |
| OAIF2-031 | Portable review-value validation without mandatory runtime encoding | test_value campaign; independent payload implementation pending |
| OAIF2-032 | Preserve exact external type artifact identity, media type and bounds; refuse unassessed content | test_external_schema, test_inspect_cli; external checker pending |
| OAIF2-033 | Unknown mandatory semantic extensions fail closed; informational data preserved | test_required_extension; independent extension admission pending |
| OAIF2-034 | Explicit member availability and blocked required mapping disposition | test_required_and_optional_mapping; provider capability enforcement pending |
| OAIF2-035 | Offline exact-pinned composition with independent profiles, resolved required roles and explicit blocked state | test_composition_schema_and_example, test_composition_missing_and_wrong_connections, test_composition_exact_pin, test_composition_cli; system qualification pending |
| OAIF2-036 | Maintain versioned worldwide technology evaluation catalog identifying implemented slices vs untested targets | test_catalog_exact_executable_coverage, test_completion_gate_and_schemas; world coverage open-ended |
| OAIF2-037 | Pin exact single-member wire plan and reject unsupported profiles/types/semantics and identity drift | test_exact_pin_range_unsupported, test_cli_wire_plan_encode_decode; full type/interaction coverage pending |
| OAIF2-038 | Demonstrate bit-exact and context-aware bounded wire slice interchange in both directions across separately implemented peers | test_all_profiles_bidirectional_independent_peer, test_published_format_known_vectors, test_refuse_malformed_and_noncanonical, test_cloudevents_context_mismatch; native SDK qualification pending |
| OAIF2-039 | Demonstrate same-member cross-binding data projections and real local protocol exchanges within declared slice | test_pairwise_property_data_preservation, test_http_actual_loopback_openapi_peer, test_cloudevents_actual_loopback_http, test_modbus_actual_loopback_read_response; network/hardware and full behavior pending |
| OAIF2-040 | Block complete binding admission where independent native conformance, rights and evidence are absent | test_completion_gate_and_schemas, global binding program, release gates; independent qualification not run |
| OAIF2-041 | Verify native TCP framing, UDP datagram exchange, native WebSocket text message and fixed CoAP local request/response | test_tcp_actual_loopback_fragmented_frame, test_udp_actual_loopback_datagram, test_websocket_actual_native_stack_loopback, test_coap_actual_loopback_fixed_get; general-stack qualification pending |
| OAIF2-042 | Produce and assess exact restricted native-syntax model artifacts for eight technology families with immutable contract plans and unrepresentable semantics refusal | test_all_restricted_model_projections, test_model_ranges_pin_and_unsupported_units, test_model_cli_vss_roundtrip, test_checked_in_artifacts_match_exact_projection; native generation/toolchain qualification pending |
| OAIF2-043 | Exercise exact native C ABI, HDF5, DLPack CPU, Open MPI, MCP and ONNX Runtime slices in the local test environment | test_native_c_abi, test_native_hdf5, test_native_dlpack_cpu, test_native_mpi_two_local_ranks, test_native_mcp_read_only_resource, test_native_onnx_cpu_identity, test_native_pin_and_scope_refusal; comprehensive target qualification pending |
| OAIF2-044 | Distinguish wire, model and native exercise evidence and enumerate remaining technology-specific work | test_completion_gate_and_schemas, test_catalog_exact_executable_coverage; independent qualification not run |
| OAIF2-045 | Exercise bounded CAN FD/XL and Ethernet local ABI, FlatBuffers, Arrow C Data and FMI Co-Simulation using actual available headers or SDK | test_native_automotive_frame_abis, test_native_flatbuffers_sdk, test_native_arrow_c_data, test_native_fmi_co_simulation_abi; no physical link, complete external native toolchain or qualified FMU |
| OAIF2-046 | Exact typed offline review payload, pinned to contract identity/version/digest, preserve structured, tensor and precision-sensitive values; refuse malformed and noncanonical payload | test_exact_extended_review_payloads, test_payload_refusal; transport semantics not implied |
| OAIF2-047 | Produce a versioned evidence-intake report for every evaluation target; verify explicit artifact identity, campaign completeness and stale-catalog refusal without inferring approval | test_all_targets_get_blocked_template, test_artifacts_verified_but_approval_never_inferred, test_reject_stale_catalog_and_unsubstantiated_assertions; independent trust and content review pending |
| OAIF2-048 | Preserve traceability for additional native API reference exercises | test_native_parquet_column, test_native_mdf_channel, test_native_graphql_scalar, test_native_grpc_unary_loopback, test_native_zenoh_keyexpr_loopback, test_native_dds_sample_loopback, test_native_capnp_canonical, test_native_quic_datagram_loopback, test_native_ocpp_j_data_loopback, test_native_canopen_sdo_loopback, test_native_uds_isotp_loopback, test_native_doip_uds_tcp_loopback, test_native_opcua_variable_loopback; bounded synthetic exercise only |
| OAIF2-049 | Refuse reserved IDL names and non-JSON input for JSON-native model projections | test_strict_native_names_and_json_syntax; independent native compiler assessment pending |
| OAIF2-050 | Specify structural schemas and independently reproduce canonical review payload bytes including Unicode key ordering | test_exact_extended_review_payloads, test_payload_refusal; independent semantic implementation pending |
| OAIF2-051 | Validate exact contract identity syntax and hash in qualification reports | test_exact_contract_pin_and_hash; independent evidence trust review pending |
| OAIF2-052 | Freeze exact candidate artifacts, detect file drift and preserve release blocks | test_exact_frozen_inventory, test_reject_modified_baseline_record; owner-directed design freeze only |

Further domain-specific requirements should be derived from rights-cleared OEM/supplier use cases and reviewed with stakeholders. These 52 candidate obligations establish the architecture and reference-tool scope; they are not a claim that every possible automotive interface has been cataloged.
