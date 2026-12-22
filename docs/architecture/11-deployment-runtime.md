# ARC-011 - Deployment and runtime architecture

Status: draft. Views: VIEW-008, VIEW-023.

## 1. Deployment units

| Unit | Content | Activation | Evidence |
| --- | --- | --- | --- |
| Core image | Zephyr kernel, scheduler, lifecycle, contract runtime, manifest resolver | boot | build identity, configuration digest, boot log, timing |
| Profile add-on | update, diagnostics, security, safety, host, AI, twin services | selected at composition | profile evidence pack |
| Reference kit | board support, electrical integration, examples | build | board revision, budget measurements |
| Engineering tools | adapters, package service, verifier, catalog | offline | tool version, package digests |
| Conformance kit | tests and oracle | offline | kit edition and results |

A deployment unit is an artifact with supported replacement, activation and recovery semantics (ZARC-PL-025). Installation completion is distinct from post-activation health acceptance (ZARC-ENG-033).

## 2. Runtime phases

1. **Reset and boot:** ROM/bootloader, verified boot if selected, Zephyr init, manifest resolution.
2. **Admission:** configuration validation, resource claims, capability readiness; failure blocks readiness (ZARC-SYS-006).
3. **Startup:** dependency-ordered service start, readiness after hardware init (ZARC-SVC-003).
4. **Operation:** contract traffic, timing monitoring, evidence capture, supervision.
5. **Maintenance:** quiescence, diagnostics, update staging.
6. **Shutdown/power loss:** bounded persistence or shutdown per product allocation (ZARC-SVC-027), authority maintained (ZARC-SYS-007).

## 3. Deployment topologies

- **Single MCU:** all core services in one image; optional profiles add code and budgets.
- **Zonal:** several controllers, gateway bindings, end-to-end budgets; loss of an endpoint contained (ZARC-NET-004).
- **HPC/hypervisor:** broker-mediated host link, guest lifecycle independent of host physical state (ZARC-HOST-007), isolation substantiated (ZARC-HOST-011).
- **Service-oriented vehicle:** P-SDV/P-BROKER deploy contracted services and the broker over selected Ethernet bindings; binding editions remain open (ZARC-CON-018, CR-004).
- **AAOS guest:** P-AAOS reaches vehicle functions only through the host adapter and broker; guest restart does not gate the real-time core (ZARC-HOST-012).
- **Accelerated node:** P-ACCEL places CPU/GPU/NPU/DSP work under budget admission; AI-producing work additionally selects P-AI (ZARC-SYS-009, ZARC-RT-029).
- **SIL:** host build plus simulated environment; time controlled; simulated evidence tagged.
- **HIL:** target plus fixtures; physical evidence; fixture control through INT-010.
- **Offline engineering:** H0/H1 tools on existing hosts; no runtime deployment.

## 4. Configuration and identity

The manifest records intended/configured/built/deployed/observed identity (ZARC-PL-024). A release binds source, configuration, toolchain and image identities (ZARC-PL-008). Observed identity is reported by diagnostics and evidence; mismatches are findings, not warnings.

## 5. Update and recovery

- Update admission verifies authenticity, artifact identity, target, configuration and dependency compatibility (ZARC-ASR-006).
- Recovery paths are explicitly approved (ZARC-TEC-004); flash and boot behaviour are validated per configuration (ZARC-ASR-007).
- Artifact version, compatibility version and anti-rollback counter are distinct (ZARC-ASR-017).
- Multi-controller updates follow an approved compatibility/activation plan with dependency order and readiness (ZARC-ADOPT-028).
- State-schema compatibility is preserved across supported replacement boundaries (ZARC-ASR-030).

## 6. Availability and failure

- Controllers continue allocated autonomous behaviour when host or network is unavailable (ZARC-SYS-001).
- Services fail contained; independent functions continue unless a declared dependency requires otherwise (ZARC-SVC-013).
- Degraded modes declare which functions remain, which evidence is still valid, and which interfaces report unavailable.
- A host or hypervisor may not gate the real-time core; host-profile services report their own availability.

## 7. Resource budgets

Every deployment unit declares startup time, RAM, flash, CPU, latency, jitter, energy and headroom budgets derived from the product allocation (ZARC-ADOPT-053). Admission rejects units that cannot meet the allocated budgets. Budget values are not invented here; they come from the product/profile decision and are recorded in the manifest.

## 8. Operational evidence

Boot and activation progress is reported with policy-defined pause/recovery decisions (ZARC-HOST-015). Health and resource indicators carry sampling, units, validity and ownership (ZARC-SVC-029). Fleet telemetry exports only approved data with identity, provenance and freshness (ZARC-HOST-014).

## 9. Fleet and manufacturing handoff

P-FLEET stops at the product boundary: ZARC provides disclosure-controlled telemetry export and campaign state, not a fleet backend (ZARC-HOST-015). P-MANUFACTURING provides provisioning, manifest binding and end-of-line evidence; it does not integrate MES or line equipment (ZARC-ADOPT-009, ZARC-ADOPT-077). Both handoffs reuse the evidence path and do not create separate verdict mechanisms. The AI data loop uses the same outbound-only boundary (VIEW-024).
