# Assurance, Trust, Time and AI

OAIF is not an assurance certificate. Use the applicable engineering standards and safety/security lifecycle for each implementation. No interface declaration or passing authoring check establishes functional safety, regulatory compliance, security certification or product acceptance.

## Evidence model

| Stage | Required evidence before the corresponding claim |
| --- | --- |
| Draft | source identity, scope and limitations |
| Structurally checked | exact schema, tool version, positive/negative result |
| Semantically checked | exact model digest, rule results, unsupported cases |
| Mapped | target standard/version, mapping assumptions and losses, independent review |
| Implemented | source/binary identity, platform/configuration, test vectors and observed outcomes |
| Qualified | applicable behavioral, timing, resource, safety and security campaigns; independent assessment and trace |
| Released | exact immutable revision, authorized decision, rights review, provenance, scope and rollback |

Evidence must identify producer, consumer, platform, compiler/build, transport, configuration, contract and binding hashes, test version, environment, measured results, failures, not-run checks, timestamps and approver. A self-attestation or unchecked reference is not independently verified evidence. A hash binds bytes, not identity. Separate signer trust, independent review and release authorization. No automatic PASS from skipped tests.

## Safety and real time

For safety-relevant physical effects identify operational design domain/limits, assumptions, hazard analysis, authority, failure detection, defined degraded behavior, recovery and independent acceptance evidence. Safety constraints must remain enforceable without AI or external network access; remote or adaptive components may assist only inside approved boundaries. A failure response is application-specific; a generic stop is not universally safe. Separate safety-critical execution paths from unqualified dynamic discovery and background analytics. Assess mixed criticality, isolation, overload, resource contention, clock accuracy/uncertainty and deadline misses on the real deployment. Define sampling and end-to-end timing origins, bounded queue/buffer sizes, worst-case analysis and test conditions. QoS settings are requested behavior, not proof.

For automotive safety, consider ISO 26262 and ISO 21448; applicability depends on system/function. For AI-based safety-related functionality consider ISO/PAS 8800 and relevant AI assurance processes. For robotics choose applicable domain-specific robot safety standards and assess human interaction. Read the actual edition and scope before making a conformity claim.

## Security and privacy

No implicit trust based on physical locality, vendor, network or device ownership. A runtime establishes authenticated identity, enforces least privilege per operation/resource and applies relevant integrity, confidentiality, logging and revocation policy. Delegation cannot widen permissions. Discovery and metadata disclosure are access-controlled. Treat imported contracts, model inputs/outputs, AI suggestions and external tool metadata as untrusted. Validate and authorize before effects; policy decisions are made by an independently enforced trusted boundary, not by an AI or self-declared annotation. A controlled offline policy can authorize a bounded local service without a remote dependency when explicitly approved. Refuse or use an approved safe fallback when trust conditions fail. Do not publish secrets, private vehicle identities, personal location or proprietary interfaces.

Consider ISO/SAE 21434 and applicable software-update/security requirements for automotive systems; NIST SP 800-207 for resource-oriented zero trust. This document states design principles, not an assurance claim.

## AI and adaptive workloads

AI is optional. Define artifact/model version and digest, typed inputs/outputs, data provenance, intended use and limits, validity/uncertainty, resource and timing budgets, monitoring, fallback and model changes. Output quality and drift depend on operational context, not merely type checking. AI-assisted authoring may propose changes but deterministic validation, review and authorization determine what is accepted. AI-generated mappings cannot bypass loss detection or grant permission.

When an adaptive provider changes within its preapproved choices, check semantic compatibility, required privileges, available resources, safety/timing envelope and state ownership. Require audited selection, interruption/fallback behavior and evidence for the selected mode. Never infer that a fallback is safe just because it is available. If connectivity, compute or trust is unavailable, the contract must describe permissible degraded behavior. A profile enables specification, not automatic adaptation.

NIST AI RMF is a useful governance framework, not substitute certification. No uncontrolled self-modification, automatic authority escalation or unreviewed deployment is part of OAIF.

## Performance and verification campaign plan

Measure code/data/RAM footprint and worst-case/percentile timing (distinguish them), CPU and accelerator load, buffer lifetimes/copies, throughput, queue growth, boundary and invalid values, clock uncertainty, partition/reconnect behavior, interrupted actions, unsupported mappings, version mismatch, profile conflicts, policy rejection and graceful degradation. Include bare-metal or RTOS target, vehicle-HPC target, disconnected IoT, simulated robot and accelerator-backed analytics. Use reproducible synthetic inputs; physical qualification and independent implementations are separate work. Evidence must distinguish planned, measured, failed, and not run.
