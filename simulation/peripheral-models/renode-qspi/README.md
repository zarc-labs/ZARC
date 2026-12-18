# Native QSPI external NOR reference

WP21 / IDC14. Actual Zephyr flash driver through the STM32H753 reference
platform's quad MSPI controller and Renode v1.17.1 STM32H7_QuadSPI /
ISSI_IS25WP virtual external flash. Dedicated virtual scratch sectors only.
Use a separate Zephyr workspace pinned to fd3e8135dc0a70df86397f514b91455da911a3c2
(the board and MSPI controller driver are newer than the existing v4.2.0 pin).
No change to the older controlled workspace or hardware target admission.

From the provisioned workspace:

    west build -b stm32h7_renode_reference_platform -d "$ZARC_ROOT/build/renode-qspi" "$ZARC_ROOT/simulation/peripheral-models/renode-qspi"

From the ZARC root, using the pinned Renode distribution:

    renode-test --results-dir build/renode-qspi-results simulation/peripheral-models/renode-qspi/qspi.robot

Firmware checks erase, program, readback, adjacent-sector preservation
and guard bytes using the external NOR driver. Robot requires the exact
completion marker. The H753 board is not the existing H743ZI fixture.
Confirm selected quad configuration in generated DTS and .config; retain
actual firmware ELF, map, tool versions, Robot output and UART logs.
Native build and execution NOT RUN at authoring. No OSPI, XIP, DMA,
endurance, physical signal integrity or production qualification claim.
Never run on a physical board without explicit erase authorization.

## qspi.robot gating disposition (M-02, 2026-12-18)

`qspi.robot` has no workflow executor and is recorded DEFERRED in
`simulation/lab-suite-gating.json` (enforced by
`tests/simulation/test_lab_suite_gating.py`): it requires the separate Zephyr
pin fd3e8135dc0a70df86397f514b91455da911a3c2 and the
stm32h7_renode_reference_platform board rather than the controlled v4.2.0 /
nucleo_h743zi fixture, which this README itself excludes from the controlled
workspace ("No change to the older controlled workspace"). Admission needs a
controlled-workspace decision first; the suite stays on disk unchanged.
