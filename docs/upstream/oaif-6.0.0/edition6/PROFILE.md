# Edition 6 integrated vehicle profile

The full profile requires every numbered record. It is an optional companion to the core bundle. Use vehicle.json and perception.json as the reference inputs. All observations, reviewers and grants are synthetic. A passing result means internally consistent declarations for this subset only. Human independence, runtime enforcement and release authorization cannot be inferred.

Each rule below is mandatory for admission. profile.schema.json specifies the field shapes. profile.json supplies the common positive case. In each refusal vector replace the named field in a fresh copy. A refusal must include the indicated rule, even when other dependent rules fail. Time and capacity units follow field suffixes and the bundle conventions. Time intervals exclude expiry. Sequence and version bounds include their endpoints.

## OA-01 Minimal contract

Require an existing vehicle member with read access.

## OA-02 Canonical representation

Bind the complete contract by canonical digest.

## OA-03 Global namespaces

Delegate only complete namespace labels to the registered publisher.

## OA-04 Compatibility

Admit only compatible consumers within the specified major and inclusive minor interval.

## OA-05 Profiles

Resolve required profiles against the local edition vocabulary and their prerequisites.

## OA-06 Extensions

Required extensions must be recognized at their exact edition. Unknown informational extensions cannot change meaning.

## OA-07 Equivalence and loss

Reject mandatory losses and a changed physical quantity.

## OA-08 Dependencies

Resolve declared dependencies in dependency-first order with no duplicates or dangling edges.

## OA-09 Composition

Connect a consumer only to an exact type, unit and semantic identity.

## OA-10 Edition migration

Migrate only the documented scalar property subset and preserve source identity, type and unit.

## OA-11 Topology

Resolve a unique node and its zone in the declared vehicle.

## OA-12 ECU and HPC

Require a recognized controller class and compatible CPU platform.

## OA-13 Hardware abstraction

Resolve every hardware capability against the selected platform.

## OA-14 Resource budgets

Aggregate all selected placements with platform reservations before admission.

## OA-15 Accelerators

Require compatible accelerator precision and sufficient local memory.

## OA-16 Thermal and energy

Respect simultaneous thermal, power and energy budgets in milli-units.

## OA-17 Virtualization

Bind the guest to an available isolation mode and fit its placement inside the host.

## OA-18 Network paths

Require a loop-free routed path with per-hop capacity and bounded total latency.

## OA-19 Partitioning

Separate critical and noncritical memory using disjoint half-open byte ranges.

## OA-20 Admission

Require a pinned deployment at or above the requested evidence grade.

## OA-21 Synchronous calls

Match synchronous responses to a request within the timeout.

## OA-22 Async calls

Accept each asynchronous completion at most once and only after submission.

## OA-23 Events

Validate unique event IDs and strictly increasing per-source sequence numbers.

## OA-24 Streams

Check stream continuity with explicit gap intervals and no duplicate deliveries.

## OA-25 State

Allow only reachable transitions from idle through active or degraded states.

## OA-26 Sessions

Admit only legal subscription transitions during a live lease.

## OA-27 Discovery

Negotiate the highest common edition with an explicitly discovered provider.

## OA-28 Buffer ownership

Require exclusive producer-to-consumer transfer before read and exactly one final release.

## OA-29 Retry and cancellation

Preserve the idempotency key across bounded retries and acknowledge cancellation.

## OA-30 Offline recovery

Resume after the checkpoint with contiguous unique replay through the high watermark.

## OA-31 Clock domains

Correct clock offset and include uncertainty in a bounded synchronization error.

## OA-32 Timing budgets

Bound processing, queue, transport and synchronization latency together.

## OA-33 Backpressure

Account for all arrivals and report exactly the overflow for a drop-oldest queue.

## OA-34 Degradation

Apply the declared miss action at deadline violation.

## OA-35 Transport preservation

Require delivery of mandatory transport properties or an explicit refusal.

## OA-36 Package identity

Pin a unique package version and artifact digest for the selected campaign.

## OA-37 Dependency closure

Verify dependency-first installation of the complete post-update set.

## OA-38 Inventory

Match the declared starting inventory exactly, without duplicates.

## OA-39 Campaigns

Permit successive rollout cohorts only after consent and health checks.

## OA-40 Mixed versions

Prove pairwise co-existence for old, retained and new packages in both directions.

## OA-41 Migration

Bind migration to the update and conserve each state field by injective rename.

## OA-42 Rollback

Restore both inventory and original state after a failed health gate.

## OA-43 Configuration

Use compare-and-swap revision order and validate the parameter range.

## OA-44 Entitlements

Bind activation to an unexpired entitlement for the requested feature and vehicle.

## OA-45 Retirement

Retire only removed packages after the rollback support window.

## OA-46 Safety trace

Trace a hazard to a requirement, verification case and referenced evidence.

## OA-47 Assumptions

Discharge timing assumptions and check the promised response.

## OA-48 Containment

Contain a fault inside the declared domain before its response bound.

## OA-49 Authorization

Require a nonrevoked grant for this exact provider, member and operation.

## OA-50 Trust boundaries

Require an explicit policy pin when crossing a trust boundary.

## OA-51 Credentials

Enforce credential validity and revocation at the decision instant.

## OA-52 Attestation

Match the expected measurement and reject stale attestation references.

## OA-53 Evidence

Require evidence scoped to this contract and traced artifact.

## OA-54 Privacy

Respect purpose, residency, retention and export constraints.

## OA-55 Independent assurance

Separate submitter and reviewer identifiers and bind the review reference. Identity is externally verified.

## OA-56 Model contracts

Bind inference to the perception example model and runtime digests.

## OA-57 Tensors

Compute dense tensor storage from shape, scalar precision and layout.

## OA-58 Provenance

Link distinct training and evaluation datasets and their license references.

## OA-59 Uncertainty

Admit only when the lower confidence bound meets the declared threshold.

## OA-60 Fallback

Enforce fallback for out-of-domain or low-confidence input.

## OA-61 Fusion

Fuse distinct sources only within the skew bound.

## OA-62 Frames

Transform millimetre positions into the vehicle frame with a right-handed signed axis permutation and translation.

## OA-63 Autonomy

Exit autonomous mode when outside the declared operating envelope.

## OA-64 Robotics

Keep each robot joint within position and velocity limits per sample.

## OA-65 Digital twin

Compare paired digital twin samples in the same unit within an absolute tolerance.

## OA-66 Bidirectional mappings

Require an unambiguous inverse for the supported VSS property mapping.

## OA-67 Fidelity

Classify each projection with a declared limitation and no mandatory loss.

## OA-68 Conversions

Convert km/h to m/s and back using the exact rational factor 5/18.

## OA-69 Independent tests

Require different implementation identifiers and an identical wire sample. Organizational independence is external.

## OA-70 Cross-language

Match big-endian IEEE binary32 bytes to the declared centi-km/h value.

## OA-71 Federation

Resolve a federated namespace to one publisher with strictly advancing revision.

## OA-72 Diff reports

Match reported member removals to the baseline and classify the change.

## OA-73 Interop evidence

Bind the sample transcript to the contract and exact signal path.

## OA-74 Compatibility matrix

Permit only demonstrated subset claims in the compatibility matrix.

## OA-75 Governance

Enforce distinct reviewers, quorum and separation from the proposer on a draft decision.

