# Virtual lab sensor models

Candidate virtual sensor models for the reference vehicle topology.

## Scope

Virtual sensor models represent physical sensors that provide input to the ZARC system, including temperature, pressure, position, speed, acceleration, camera, display and audio sensors.

## Current position

- **Camera / Display / Audio**: Peripheral and sensor models — incomplete
- **Vehicle dynamics**: Plant simulation — integration required

## Governing principle

Virtual sensors must generate physically plausible stimuli that exercise the target firmware sensor drivers and ZARC signal processing in the same way physical sensors would. Sensor models must be externally controllable for scenario-based testing.

## Status

- No sensor models are currently established for the virtual laboratory.
- Integration with vehicle dynamics plant simulation is required.

## Limitations

- Sensor accuracy models, noise characteristics and failure modes require separate definition.
- Camera, display and audio sensor models may require specialized simulation tools.
- Sensor model validation against physical sensor behavior is a separate qualification activity.
