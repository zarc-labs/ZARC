# Virtual lab scenarios

Closed-loop vehicle test scenarios for virtual hardware execution.

## Purpose

This directory contains scenario definitions for functional, integration, recovery, resource and endurance testing of the complete virtual vehicle.

## Scenario categories

- **Functional scenarios**: Normal vehicle operation, signal routing, service discovery
- **Integration scenarios**: Multi-ECU communication, zonal controller coordination
- **Recovery scenarios**: Fault detection, communication loss and recovery, power state transitions
- **Resource scenarios**: CPU, memory, bus bandwidth utilization
- **Endurance scenarios**: Extended operation, thermal cycling, degradation

## Example scenario

A virtual driver operates a switch. The virtual GPIO changes, the actual MCU driver reads it, ZARC processes the signal, the zonal controller sends a network message, the destination ECU processes it, and its real firmware changes the virtual PWM output. The test controller observes the final result without artificially creating it.

## Current status

- No closed-loop vehicle scenarios are implemented
- Individual component tests exist but do not exercise the complete system
- Scenario definitions require complete topology and binary artifacts

## Design goals

- Scenario definitions must be independent of simulator implementation
- Scenarios must be executable on both virtual and physical hardware
- Each scenario must have traceable verification dispositions to SRS requirements
- Scenarios must support fault injection and recovery testing

## Limitations

- Scenarios requiring physical hardware must remain open for physical verification
- Sensor and actuator model fidelity affects scenario validity
- Timing-dependent scenarios require validated virtual hardware models
