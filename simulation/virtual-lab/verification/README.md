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
- **Traceability**: 426/426 requirements mapped to candidate source (100%)
- **File pins**: All reviewed-file hashes reconciled with current working tree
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
