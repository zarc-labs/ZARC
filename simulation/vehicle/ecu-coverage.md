# Fixture ECU coverage inventory

The selected vehicle scenario contains four roles and two firmware variants
on one STM32H743ZI model. The architecture specifies platform classes, not
a complete selected production ECU bill of materials. This inventory covers
the current four roles, not an invented vehicle-wide ECU catalog.

For each of 24 capability categories, each role and variant receives a
separate row: 192 rows. The selected fixture operations cover boot/lifecycle,
local uptime, UART capture, CAN FD scenario traffic, sensor GPIO input,
body GPIO output, body PWM command and gateway malformed-frame rejection.
The remaining categories require explicit profile and per-ECU allocation.
A board fixture reference is not an ECU-instance result.

Generate the unexecuted inventory from a clean checkout, or supply a digest
verified vehicle exchange envelope for the exact checkout:

```sh
python -m engineering.simulation.ecu_coverage --output build/ecu-coverage.json
python -m engineering.simulation.ecu_coverage --bundle build/vehicle-exchange --expected-digest "$MANIFEST_DIGEST" --output build/ecu-coverage-executed.json
```

The latter checks the existing complete native envelope, binds each selected
row to the exact role ELF, both captures and manifest, and labels only scoped
observations. It does not prove full peripheral coverage, electrical
fidelity, independent acceptance or physical timing. The synchronized classic
CAN experiment remains separate from the four-ECU fixture. A complete
product catalog, model admission, role-specific negative and recovery tests,
resource and timing measurements and any additional ECU images remain open.
