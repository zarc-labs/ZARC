# Virtual lab actuator models

Candidate virtual actuator models for the reference vehicle topology.

## Scope

Virtual actuator models represent physical actuators that receive output from the ZARC system, including motors, valves, relays, lights, displays and haptic feedback devices.

## Current position

- Actuator models are not yet established for the virtual laboratory.
- PWM output observation is available through selected Renode tests.

## Governing principle

Virtual actuators must accept the same output signals as physical actuators and present observable behavior that can be verified by the test controller. Actuator models must support closed-loop scenarios where actuator state feeds back into the vehicle plant simulation.

## Status

- No actuator models are currently established for the virtual laboratory.

## Limitations

- Actuator dynamics, response time and failure modes require separate definition.
- Power consumption modeling may be required for power management scenarios.
- Some actuators may require specialized physical models not available in current simulators.
