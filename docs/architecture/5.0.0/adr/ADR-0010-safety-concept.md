# ADR-0010 - Safety concept: allocated mechanisms, declared boundaries, no certification claim

Status: Accepted (draft architecture).
Decision owners: Safety Owner.

## Context

ZARC-SAF-001 requires allocated safety obligations and evidence interfaces for selected safety profiles. ZARC-ASR-001/002/009/010/012/013/028 require agreed safety-item assumptions, freedom from interference, reset/lifecycle analysis, communication fault models, silicon diagnostics, external monitors and detection-to-response budgets. ZARC-ADOPT-024/025/033 require configuration-specific assurance arguments, ISO 26262 work products and tool confidence. SRS §2.1 places vehicle-level safety decisions outside ZARC.

## Decision

- ZARC provides safety mechanisms and evidence interfaces, not vehicle safety decisions or certification.
- Isolation is architectural: CPU partitioning, MPU/MMU regions, DMA protection, independent watchdogs, freedom-from-interference analysis across timing, memory, DMA, accelerators and shared power/reset.
- Safety supervision (CMP-015) provides heartbeat, plausibility and safe-state interfaces; each supervised function declares its fault reaction and time budget derived from the product FTTI.
- Diagnostic and monitor status is reported with validity; a monitor that cannot report valid status is treated as failed.
- Every safety claim requires a configuration-specific argument with named assumptions of use and an accountable reviewer.
- ISO 21448/SOTIF is used as an analysis lens for performance limitations and reasonably foreseeable misuse, not as a ZARC requirement or certification claim; applicability is tracked as CR-017.

## Consequences

- Safety-profile evidence can be assembled without ZARC asserting ASIL achievement.
- The architecture must carry safety assumptions from the product; it cannot invent them.
- Fault injection and analysis are mandatory verification methods for safety mechanisms.
- SOTIF analysis enriches the product argument but does not change the active requirements revision or create a normative work product; the CR-017 owner disposition of 2026-12-17 places any such work product in the 5.1.0 lane's controlled revision.

## Alternatives considered

- Claiming a reference ASIL: rejected as unsupported compliance claim.
- Safety implemented only at application level: rejected by freedom-from-interference and supervision requirements.
- Vehicle-level safety concept inside ZARC: rejected by the stated boundary and authority of OEMs/suppliers.

## Requirements addressed

ZARC-SAF-001, ZARC-ASR-001, ZARC-ASR-002, ZARC-ASR-009, ZARC-ASR-010, ZARC-ASR-012, ZARC-ASR-013, ZARC-ASR-028, ZARC-ADOPT-024, ZARC-ADOPT-025, ZARC-ADOPT-033.
