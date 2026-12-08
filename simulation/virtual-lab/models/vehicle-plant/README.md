# Virtual lab vehicle plant model

Vehicle dynamics and environment simulation for closed-loop virtual vehicle testing.

## Scope

The vehicle plant model represents the physical vehicle behavior that responds to actuator outputs and generates sensor inputs. This includes vehicle dynamics, power systems, thermal behavior and environmental conditions.

## Current position

- **Vehicle dynamics**: Plant simulation — integration required
- **Power / Wakeup / Sleep**: Hardware state models — incomplete

## Governing principle

The vehicle plant model must provide physically plausible responses to actuator commands and generate realistic sensor inputs. This enables closed-loop testing where the complete ZARC system operates as it would in a physical vehicle, without software substitution.

## Status

- Vehicle plant simulation is not yet integrated with the virtual laboratory.
- Power state and wakeup/sleep models are incomplete.

## Limitations

- Vehicle dynamics fidelity depends on the selected plant simulation tool.
- Multi-domain simulation (mechanical, electrical, thermal) may require co-simulation.
- Plant model validation against physical vehicle behavior is a separate qualification activity.
