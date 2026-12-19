# Profiles and constraint facets — OAIF 2.0.0 candidate

Profiles select obligations; they do not choose a runtime. Core constraints always apply. `schemas/profiles.json` is the candidate machine-readable profile list. Every selected profile requires all named facets; extra known facets may be specified voluntarily. No unknown profiles or facet keys. Multiple profiles accumulate requirements; contradictions are rejected, not resolved by precedence. Profile selection alone is not certification.

| Profile | Required facet(s) | Intended purpose |
| --- | --- | --- |
| embedded | resource | Static or bounded allocation, finite data and execution budgets |
| realtime | timing, resource | Hard/firm/soft timing; explicit miss behavior |
| safety | safety, timing, trust | Assumptions, fallback, evidence and authority |
| secure | trust | Explicit authorization, identity, integrity and revocation |
| stateful | state | State graph, lifecycle and recovery |
| stateless | state | No caller-visible session state |
| asynchronous | delivery | Bounded pending work, correlation and outcome semantics |
| streaming | delivery | QoS, ordering, history, backpressure |
| distributed | distribution, delivery, trust | Discovery, partition behavior and access boundaries |
| adaptive | adaptation, distribution, trust | Authorized, bounded configuration selection |
| ai | ai, resource | Model artifact identity, uncertainty, operational limits |
| agent | agent, trust | Discoverability, restricted operations, approval |
| robotics | robotics, timing | Frames, conventions and time semantics |
| hpc | compute, resource | Parallel work/resource limits |
| accelerated | compute, resource | Device-aware execution and buffer contract |
| iot | distribution, resource, delivery | Bounded, intermittent connectivity |
| cloud | distribution, delivery, trust | Remote, scalable integration |
| simulation | simulation, timing | Virtual or explicitly real time, seed and reproducibility |
| diagnostics | diagnostics | Observable health, redaction and evidence correlation |

## Facet semantics

The schema lists precise fields, enums, limits and requiredness. Values are requirements or provider-declared constraints, not evidence of actual capability. Fields ending in `_ns` are exact nonnegative canonical integer strings in nanoseconds (deadline, freshness, period positive); all resource counts use safe positive integers unless zero is specifically permitted. A clock ID identifies its domain; clock kind alone is not enough for timestamp comparison. Limits do not imply scheduling or memory guarantees without target evidence.

- **resource:** maximum payload bytes, working memory bytes, concurrent work count, allocation policy (static/bounded/dynamic). Embedded forbids dynamic-unbounded allocation; bounded allocation is subject to declared budgets. These are per contract/provider instance unless binding scopes more narrowly.
- **timing:** class hard/firm/soft/best_effort, named clock domain and kind, deadline, freshness, jitter and optional period, miss response. Deadline is time from accepted request or scheduled/sample production origin to the required observable result (binding fixes origin); freshness is maximum permitted sample age; jitter is allowed deviation from declared period or schedule. A clock synchronization uncertainty must be accounted for. Reliable delivery cannot override stale-data refusal. Hard realtime cannot use unconstrained adaptation or blocking remote dependencies; the validator checks only declared consistency.
- **delivery:** reliability, ordering, bounded queue, history, overflow and deduplication policy. Best effort may drop; reliable does not mean infinitely retry; overflow and timeout remain explicit. Per-source ordering is not global order. History is number of sample records retained; zero allowed. Correlation/sequence and cancellation semantics are binding obligations when applicable.
- **state:** mode stateful/stateless. Stateful requires initial state, unique state names and transition list, persistence and recovery. Each transition refers to known states and a member or declared system event. No duplicate (from, trigger) candidates; more elaborate guards must use a later registered extension. Stateless forbids state graph fields. Persistence means contract-visible state retention, not automatic durable storage.
- **trust:** identity mode, policy reference, integrity, confidentiality, audit, revocation. No actual credentials, keys or secret material. All effects other than read-only require a policy and identity. Physical effects require safety. Secure requires integrity and revocation required; the reference checker does not verify identities/policies.
- **safety:** operational context, assumptions, response on failure, evidence reference. A reference is a future or existing artifact locator, not evidence of approval. Failure response describes intent and must be assessed for the specific physical system. Safety classification and analyses remain independent.
- **distribution:** connectivity, discovery mode, partition response, scope. Intermittent connectivity cannot silently weaken hard timing or trust; provider must refuse or enter approved local fallback when obligations cannot be met.
- **adaptation:** approved-only or static mode, permitted change classes (provider/binding/resource/mode), fallback and evidence reference. Static has no permitted changes; approved-only requires at least one permitted class. Selection is constrained by trust, resources, state compatibility and independently approved safe envelope. No automatic authorization escalation or replacement with lossy mappings.
- **ai:** model format, artifact reference and digest, model version, intended use, uncertainty/validity semantics, fallback. Digest is the SHA-256 of exact model content measured by provider; example digests are synthetic and not verified. AI output is data, not authority to execute physical actions. Model validation, evaluation, monitoring, data provenance and change approval are deployment evidence.
- **agent:** explicitly exposed members, approval rule (read_only/explicit_for_effects/always), policy reference. Exposed members must exist; read_only permits only non-effectful observations or read-only operations/actions. A model's own assertion or a tool annotation cannot enforce access.
- **compute:** supported device classes cpu/gpu/npu/fpga/dsp/other, transfer mode copied/borrowed/shared, synchronization method and lifetime, maximum in-flight buffers, fallback. Cross-process/device handle representation is binding-specific; never assume pointer validity or zero-copy capability. Borrowed/shared requires explicit synchronization and owner-retained or transfer lifetime. No accelerator dependency in core.
- **robotics:** coordinate frame names and convention, reference frame and time semantics. Unit conversions, transforms, calibration, uncertainty and physical safety require domain evidence. Frame names unique and reference declared. No specific robot actuation implementation provided.
- **simulation:** time mode virtual/real, seed, replay behavior and scenario reference. Virtual requires simulation timing clock; real cannot use simulation clock. Reproducibility requires pinned assets, versions, scheduler and random seeds. Simulation evidence cannot stand in for physical validation.
- **diagnostics:** health semantics, evidence correlation and redaction policy. Reports must not expose secrets or sensitive vehicle/user data.

## Cross-facet invariants enforced by the reference checker

Required facets are derived from profiles; stateful and stateless cannot coexist, and each requires corresponding state mode. Embedded cannot use dynamic allocation. Realtime cannot be best effort. Safety profile requires hard/firm/soft timing (not best effort). Safety/secure/effect rules do not rely on the provider claiming trust. Async member requires delivery; streaming profile requires at least one stream. Queue history cannot exceed queue depth. Timing jitter cannot exceed period if present. Hard realtime and intermittent connectivity require local fallback; dynamic discovery with hard realtime is rejected in this candidate unless expressed outside the hard real-time path in a separate contract. Adaptation is never unrestricted. Simulation clock and time mode match. Agent exposures do not create authorization. Named transitions and frame references resolve.

## Profiles evolving

A new profile requires a registry ID, version, exact schema, semantics, conflicts, observable obligations, positive and negative tests, implementation evidence and independent review. An unknown required profile must be refused. Informational extensions use reverse-domain names and cannot modify semantics. New hardware or middleware is an optional binding, not a new core model.
