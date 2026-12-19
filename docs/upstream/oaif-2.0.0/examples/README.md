# Synthetic examples

| Contract | Demonstrates |
| --- | --- |
| temperature.yaml / temperature.json | Minimal property; equivalent input formats |
| embedded_speed.yaml | Bounded hard real-time observation stream |
| simulator.yaml | Long-running action, feedback, virtual time and state |
| ai_perception.yaml | Tensor, typed inference request, resource and accelerator constraints |
| robot_observation.yaml | Robot frame and timing semantics, read-only stream |
| fleet_events.yaml | Cloud/distributed event and diagnostics |
| iot_offline.yaml | Resource-constrained offline/intermittent device |
| adaptive_provider.yaml | Approved-only reconfiguration requirements |
| agent_catalog.yaml | Read-only agent-facing stateless capability |
| safety_observation.yaml | Safety context and evidence boundary, no qualification |
| stateful_config.yaml | Logical write, access policy and state graph |
| structured_data.yaml | Bounded structured types, nullable vs optional, exact rationals |
| external_observation.yaml | Existing/future external data schema pin and optional capability; synthetic hash, not real artifact evidence |
| compositions/mixed_system.json | Exact pinned mixed embedded/AI/HPC/cloud interface graph |
| values/temperature.json, values/structured.json | Exact semantic sample value documents |
| bindings/observation.yaml, observation.proto, observation.avsc and observation.protobuf.plan.json | Synthetic read-only wire profile observation, original native schema and pinned plan |
| bindings/observation.fbs, bindings/fmi-modelDescription.xml | Original synthetic FlatBuffers table schema and illustrative FMI model description (not compiled or XSD-validated) |
| bindings/models/ | Eight original model artifacts and exact plans, restricted round-trip assessment |
| temperature.binding.json | Deliberately unsupported illustrative mapping, source identity bound |

All examples are fictitious, review-only. No real vehicle identifiers, proprietary interfaces, actual model artifacts, executable controls or claims of qualified hardware. The checker validates authoring structure and selected semantics, not runtime exchange. Run commands from root as shown in README.
