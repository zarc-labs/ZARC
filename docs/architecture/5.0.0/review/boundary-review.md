# Candidate component and interface responsibility review

AI-assisted review of current main cb7caf89cccff5c67e3c459f3a856fedb718d71a. This is a review of the declared boundaries, not completed detailed design, independent approval or acceptance. Each record requires accountable owner disposition. The current component and interface counts remain unchanged.

## Components — 30/30 candidate boundary reviews

| Component | Assessment | Remaining design decision |
| --- | --- | --- |
| CMP-001 | Keep semantic registry independent of runtime, publish exact schemas and generated binding vectors; distinguish specification catalog ownership. | Pin schema dialect, generation and compatibility policy. |
| CMP-002 | Invocation/event admission distinct from actual-effect observation; no raw hardware authority; enforce version/bounds and per-link outcome semantics. | ICD-003/004 golden vectors, timeout, retry, generation and bounded decoder design. |
| CMP-003 | Own lifecycle/dependency orchestration, not device ownership; real transitions need rollback of actual initialized resources. | Transition deadlines, callback failure and bounded restart policies. |
| CMP-004 | Run-time CPU/memory partitioning, deadline classes and criticality isolation are DELEGATED TO ZEPHYR; ZARC native code keeps only the portable analysis and observation boundary (`zarc_schedule_analyze`, `zarc_schedule_observe`, `zarc_native_run_next`) plus a monotonic time API; portable services do not depend on scheduler implementation. | Runnable inventory, ISR bounds, CPU/memory reservation, interference and clock uncertainty; no delegated behaviour demonstrated on hardware from this revision. |
| CMP-005 | Observer only: retain raw releases, completions, queue and memory observations; no control timing interference. | Exact sampling/uncertainty, loss accounting and measurement overhead. |
| CMP-006 | Single owner with explicit arbitration; declaration alone insufficient without enforced access boundary. | Static and dynamic claims, revocation, DMA/interrupt ownership, negative tests. |
| CMP-007 | Deterministic manifest resolution; do not silently select defaults or confuse intended and deployed identity. | Versioned inputs, reproducible order, provider capabilities and resolved configuration digest. |
| CMP-008 | Admission of selected configuration; fail closed for missing mandatory allocation or incompatible combinations. | Rules, workload budgets, profile applicability, hardware/software identity reconciliation. |
| CMP-009 | Map contract semantics to declared transport capabilities; no silent delivery or timing equivalence. | Ordering, sizing, backpressure, session loss and failure mapping across bindings. |
| CMP-010 | CAN/CAN FD binding owns frame and signal encoding; not application type or diagnostic authority. | Pinned layout, frame IDs, range, period, timeout, peer vectors and separate physical edge. |
| CMP-011 | Separate selected middleware profiles; avoid treating SOME/IP, DDS and MQTT QoS as interchangeable. | Versioned service/instance, discovery, expiry, link loss and independent peers. |
| CMP-012 | Record observations and execution identity, never source verdict rewriting or unapproved disclosure. | Immutable records, signer scope, loss/capacity, authoritative incident recorder boundary. |
| CMP-013 | Offline independent-verifier implementation; separate integrity, authenticity, applicability and acceptance. | External trust anchors, missing/inconclusive verdicts, recipient authority and offline tests. |
| CMP-014 | Fixture controls scoped logical stimulus and oracle; actual incident recorder belongs elsewhere. | Independent oracle, calibration, model limits, physical/virtual scope and faults. |
| CMP-015 | Safety supervision and declared reactions, no invented vehicle safe state or ASIL claim. | Product FTTI, interference, independently allocated mechanisms and assurance evidence. |
| CMP-016 | Provider-neutral identities, keys and authorization; no self-authenticated wire identity. | Trust chains, provisioning, rotation, revocation, hardware-backed allocation and migration. |
| CMP-017 | Update manager owns installed/activated/accepted state separately; security provider verifies signature. | Compatibility windows, durable recovery, interrupted activation, counters and health evidence. |
| CMP-018 | Diagnostic and observable health service; no unrestricted device control. | Selected diagnostic protocol, session rights, history/retention, pre/post-service records. |
| CMP-019 | Host broker and hypervisor adapter optional; native core independent of host. | Actual device/memory/reset assignment, quotas, guest recovery and isolation evidence. |
| CMP-020 | Virtual backend owns declared provider execution capability; one logical time authority per selected run. | Versioned model/wiring, step/reset contract, synchronized data, fidelity and substitution. |
| CMP-021 | Outbound twin observations only; proposal ingress must use normal authority contracts. | Signal quality, units, provenance, source clock, topology, freshness and buffering. |
| CMP-022 | AI advisory policy deterministic, deny by default; no direct resource/acceptance authority. | Model authenticity, expiry, uncertainty, operating scope, overload and independent deterministic path. |
| CMP-023 | Model registry separate from firmware version; no autonomous deployment. | Artifact identity, evaluation dataset rights, preprocessing, provider compatibility and rollback. |
| CMP-024 | Read-only native fact adapter; retain provenance/authority and mapping loss. | Type/unit/domain validation, conflicts, missing/unknown fields and lawful import/export. |
| CMP-025 | Scoped package assembly and exit; independent verifier/recipient decision are distinct. | Content/manifest identity, disclosure, interoperability, tool removal and prior package readability. |
| CMP-026 | Own controlled publication and profile registry, not governance decision authority. | Immutable editions, translation control, compatibility surfaces and executable applicability. |
| CMP-027 | Portable conformance test kit with independent expected results; not a self-approval service. | Redistribution, stable test IDs, negative/unsupported cases and independent execution. |
| CMP-028 | Programme governance and traceability records including standards alignment; no runtime responsibility. | Owner dispositions, independence, charter, legal applicability, funding and succession. |
| CMP-029 | Supply-chain inventory and obligations; exact source and artifact identity. | Versioned SBOM, component license notices, substitution, vulnerability and custody links. |
| CMP-030 | Hardware reference kit includes virtual reference mapping but no physical equivalence assumption. | Board/revision, pin/resource ownership, wiring/model coverage, instruments and approved correlation. |

## Interfaces — 28/28 candidate boundary reviews

| Interface | Assessment | Required ICD closure |
| --- | --- | --- |
| INT-001 | Schema semantics and generated artifact identity; incompatible changes refused. | Select dialect and per-binding encoding; mandatory extensions and loss vectors. |
| INT-002 | Lifecycle control distinct from observed state; authorized client only. | Full transition graph, deadlines, cancellation, rollback and reset. |
| INT-003 | Typed invocation with admission distinct from physical completion. | Version/role/unit/range, request ID, expiry, retention and unknown outcome. |
| INT-004 | Events bounded, observable loss and coherent snapshot reconciliation. | Generation/epoch, sequence, drop policy, freshness and overflow vectors. |
| INT-005 | Resolved manifest identity precedes service startup. | Dependency graph, capabilities, explicit defaults and deterministic resolution. |
| INT-006 | Admission verdict separate from warning/report; unsupported configuration blocked. | Exact rule IDs, applicability and negative configurations. |
| INT-007 | Timing read-only observation, not physical proof from emulator time. | Clock domain, uncertainty, raw samples, missing observations, overhead. |
| INT-008 | Evidence preserves source verdict and environment; signature not acceptance. | Canonicalization, artifact inventory, trust/disclosure, limits and recorder authority. |
| INT-009 | Offline recipient verification independent of source result. | Distinct PASS/FAIL/MISSING/INCONCLUSIVE and external trust/decision inputs. |
| INT-010 | Authorized fixture only, no production authority. | Versioned stimuli, oracle, calibration, reset/fault behavior and unavailable scope. |
| INT-011 | Supervision request bounded by allocated FTTI; no implicit safe state. | Independent health observations, declared reactions, fault timing and failure disposition. |
| INT-012 | Identity and crypto through admitted providers; no algorithm downgrade. | Credential lifecycle, capabilities, key ownership, audit and trust migration. |
| INT-013 | Staged update and observed installed state distinct from accepted state. | Signed target/config/counter, compatibility, power-loss recovery and authorized rollback. |
| INT-014 | Diagnostic access rights distinct from operation authority. | ISO-TP/DoIP selected profile, bounded sessions, negative response and retention. |
| INT-015 | Host presence must not gate independent real-time operation. | Partition identity, device/DMA/reset ownership, quotas and actual isolation evidence. |
| INT-016 | Provider capabilities and time authority explicit; unsupported operations fail. | Versioned steps/data, reset/epoch, fidelity, deterministic replay and matched physical scenarios. |
| INT-017 | Corrected outbound-only observation and wrong model-authenticity anchor. | Source identity, units, quality, provenance, freshness, epoch, topology and bounded buffers. |
| INT-018 | Corrected paid-pilot anchor; AI proposals advisory only. | Model/provider identity, validity, confidence, deterministic policy and abstention. |
| INT-019 | Corrected anchors to model artifact identity/authenticity and evaluation. | Registry identity, compatibility, signer and resource admission separate from firmware. |
| INT-020 | Corrected simulation-provider anchor to importer semantics. | Read-only source fact mapping, schema/unit/domain, conflict and loss reporting. |
| INT-021 | Package transfer distinct from acceptance and deployment. | Exact scope, authorization, version, digest, source/recipient decisions and exit. |
| INT-022 | Reproducible test execution distinct from independent verdict. | Pinned fixtures/oracles, unsupported outcomes, licensing and independent run. |
| INT-023 | Publication with immutable scope/edition, not arbitrary status escalation. | Profile applicability, translations, compatibility windows and signature verification. |
| INT-024 | Supply-chain provenance tied to exact artifacts and supported deployments. | Resolved inventory, license obligations, build reproducibility and replacement history. |
| INT-025 | Corrected Ethernet/SOME-IP anchors to declared transport and packed/cyclic signal semantics. | Versioned CAN layout, length/bit order/scaling/range and peer/deadline vectors. |
| INT-026 | Corrected CAN XL/FlexRay anchor to Ethernet peer requirement. | Pinned middleware edition, service IDs, availability, mismatch and recovery. |
| INT-027 | Ownership API cannot imply hardware enforcement by itself. | Claims, release, arbitration, revocation, isolation and actual access enforcement. |
| INT-028 | Separate monotonic clock, synchronized time and uncertainty. | Epoch/reset/wrap and offset, loss of synchronization, clock precision and profile budgets. |

The interface catalog corrections remove unrelated requirement anchors and
make the outbound twin boundary consistent with the reference dashboard's
observation-only scope. The component catalog wording that permits command
proposals must be reconciled in the combined revision: such proposals can
only enter normal typed contract/authority paths, never the outbound twin
interface itself. No approval or product verification is implied.
