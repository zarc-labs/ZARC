# Virtual lab visualization

Visualization and reporting of virtual vehicle execution and evidence.

## Purpose

This directory contains tools and interfaces for visualizing virtual vehicle state, execution progress, scenario results and verification evidence.

## Visualization targets

- **Vehicle topology**: ECU connections, network topology, signal flow
- **Execution state**: ECU boot status, task execution, resource utilization
- **Scenario progress**: Active scenarios, step completion, pass/fail status
- **Evidence presentation**: Traceability matrices, gap analysis, verification reports
- **Comparison views**: Virtual vs physical hardware evidence side-by-side

## Current status

- No visualization infrastructure is implemented for the virtual laboratory
- Existing SDV lab website provides requirements and architecture visualization
- Virtual lab visualization requires integration with orchestration and monitoring layers

## Design goals

- Interactive visualization of complete vehicle state
- Real-time execution monitoring
- Post-execution evidence review and analysis
- Export capabilities for reports and audit evidence
- Integration with existing ZARC requirements portal

## Limitations

- Visualization is for human review, not verification evidence
- Real-time visualization may affect execution timing
- Complex vehicle topologies may require specialized visualization tools

## Retired standalone tooling

The standalone synthetic telemetry bridge has been retired from the active tree. Current revision-bound P01 and vehicle observation adapters remain available; the retired bridge was not required by active CI or its tests.
