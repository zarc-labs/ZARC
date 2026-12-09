# Virtual lab verification

Verification procedures and evidence aggregation for virtual hardware lab execution.

## Purpose

This directory contains verification procedures that trace virtual lab execution results to SRS requirements and generate verification verdicts.

## Verification scope

- **Functional verification**: Requirements exercised by closed-loop scenarios
- **Integration verification**: Multi-ECU interaction and communication
- **Resource verification**: CPU, memory and bus utilization within declared limits
- **Recovery verification**: Fault detection and recovery behavior
- **Binary identity verification**: Virtual and physical artifact equivalence

## Completion checklist

All 380 parent requirements and 46 independently scoped clauses should be accounted for:

1. Every selected physical ECU has an admitted virtual hardware equivalent
2. Every target software component has a deployable artifact
3. Virtual and physical deployment artifacts have verified matching identities
4. Every selected ECU boots its actual target software
5. All selected networks and peripheral models are connected
6. All applicable ZARC runtime components execute in their intended locations
7. Closed-loop vehicle scenarios execute without software substitution
8. Fault detection and recovery scenarios pass
9. Time synchronization and resource evidence meet declared virtual-scope criteria
10. All applicable SRS requirements and clauses have traceable verification dispositions
11. Missing models and unsupported capabilities block full-scope completion
12. The exact-main CI campaign passes with retained evidence

## Current status

- **Completion**: 0/12 operational criteria
- **Obligation mapping**: `docs/design/engineering-services/candidate-implementation-links.json`
  carries one record for each of the 426 controlled obligations. 420 records name candidate source
  paths; the six scope-`PORT` obligations `ZARC-ADOPT-081`, `ZARC-TEC-009` and `ZARC-OUT-001/004/010/013`
  name none, and 71 name no test path. Mapping is a precondition for verification, not a disposition.
- **Verification dispositions**: `docs/requirements/5.0.0/trace.csv` records all 380 parent
  requirements with `Evidence: NOT RUN`. No obligation is verified.
- **File pins**: 78 mapping records pin 405 reviewed file paths to base commit
  `56163bab073e0a2041850424b0849670a5768589`. Four pinned paths —
  `src/engineering/pipeline/generate_implementation_register.py`, `src/engineering/platform/inference_provider.py`,
  `src/engineering/platform/inference_runtime.py`, `src/engineering/services/evidence.py` — no longer
  hash to the recorded digest, affecting 22 records. Those pins describe the reviewed revision, not the
  current tree; `src/engineering/tooling/pipeline/reconcile_assessment_pins.py` is the reconciliation path and no CI gate checks it.
- Requirements that genuinely require physical testing must remain open
- Virtual lab verification does not replace physical qualification

## Design goals

- Automated verification traceability from scenario results to requirements
- Clear distinction between virtual-scope and physical-scope verification
- Evidence retention for audit and review
- Gap identification for missing models or capabilities

## Limitations

- Virtual verification is not product acceptance
- Physical qualification remains a separate activity
- Some requirements can only be verified on physical hardware
