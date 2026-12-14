# Virtual lab model tree — candidate scope record

MODEL_SCOPE: behavioural-approximation, not protocol-conformant.

This directory holds host-side Python stand-ins written for the P01 virtual
hardware lab scenarios. Most of it is **not** wired into any admitted campaign,
and none of it is a protocol-conformant model. This file states that plainly;
`model-scope.json` in this directory records the same facts in machine-readable form and
`python -m engineering.tooling.simulation.verify_model_scope` fails when the two
drift away from what the repository actually imports.

## Integration status

"Integrated" below means a non-test file outside this tree reaches the subtree by
import, `runpy.run_path`, a `sys.path` insert or a CI step. Everything else is
candidate code.

| Path | Status | Reached by |
| --- | --- | --- |
| `vehicle-plant/` | integrated | `src/engineering/simulation/p01_demo.py`, `src/engineering/simulation/p01_project.py` exec `vehicle-plant/p01_thermal.py` by path; `simulation/renode/p01_plant.py`, `simulation/renode/p01_feedback.py`, `simulation/renode/verify_p01_plant.py`; `simulation/virtual-lab/target-boot/vehicle_campaign.py`; CI in `.github/workflows/verify-renode.yml`, `.github/workflows/verify-vhl-target-boot.yml`, `docker/entrypoint.sh` |
| `peripherals/` | unintegrated (candidate only) | no production importer; `vehicle-plant/p01_integrated_vehicle.py` inside this tree, plus lab test files |
| `sensors/` | unintegrated (candidate only) | no production importer; `vehicle-plant/p01_integrated_vehicle.py` inside this tree, plus lab and `tests/test_vhl_host_models.py` |
| `actuators/` | unintegrated (candidate only) | no production importer; `vehicle-plant/p01_integrated_vehicle.py` inside this tree, plus lab and `tests/test_vhl_host_models.py` |
| `processors/` | documentation-only (candidate only) | nothing; the directory holds only `README.md`, no model source at all |
| `fault_injection.py` | unintegrated (candidate only) | nothing at all — no production, test or in-tree reference; a fully orphaned file |

`vehicle-plant/p01_integrated_vehicle.py` is itself reached only from
`simulation/virtual-lab/tests/test_integrated_vehicle.py`, so the sensors,
actuators and peripherals subtrees remain unreachable from any campaign even
though an in-tree file imports them.

## No protocol behaviour

- `peripherals/can.py` is a queue plus a state label. Its error-passive and
  bus-off thresholds are `>10` and `>20` on a single counter, against the CAN 2.0A
  / ISO 11898-1 separate TEC/REC counters with error-passive above 128 and bus-off
  above 255, and it has no bit timing, arbitration, bus load, error frames or
  bus-off recovery. See `peripherals/README.md` for the full divergence table.
- The FlexRay event fixture lives outside this tree in
  `simulation/providers/flexray/main.cpp`. It is not a protocol provider either:
  it injects frames on a 1 ms SIL Kit step grid with synthetic `cycleCount` values
  and models no cycle, macrotick or slot timing.

## Two different "virtual lab" things

They are not the same component and must not be cited for each other:

| Name | What it is | Integration |
| --- | --- | --- |
| `simulation/virtual-lab/models/` | this candidate model tree | mostly unintegrated, see the table above |
| `src/engineering/simulation/virtual_lab.py` | the `FunctionalVehicleLab` host module (integer logical ticks, declared resources, no CPU emulation) | genuinely imported by `native_ecu.py`, `native_ecu_live.py`, `native_ecu_renode.py`, `provider_session.py`, `local_exchange/studio_desktop.py` and bundled by the studio packaging tools |

## Declared ECU inventory position

`simulation/virtual-lab/inventory/ecu-instances.json` declares **6 ECU instances**
(`instances` has 6 entries and `counts.total` is 6). The file's **7** is the number
of top-level JSON keys (`schema`, `description`, `status`, `acceptance`,
`instances`, `counts`, `limitations`), not an instance count. All 6 are
`firmware_artifact: NOT BUILT`, `binary_identity: NOT VERIFIED`,
`deployment_status: PENDING`, under `status: PROPOSED` and `acceptance: NOT RUN`.
`src/engineering/tooling/simulation/validate_vhl_inventory.py` re-checks the count
against `counts.total`; `verify_model_scope.py` re-checks the declared numbers.

## Naming decision

The classes (`CANController`, `CANBus`) and the FlexRay fixture's executable name
`zarc-flexray-event-probe` were **not** renamed. Renaming would churn four lab test
modules, an in-tree model file and a stdout token that
`src/engineering/simulation/studio_provider_inputs.py` matches byte for byte, while
changing no capability. Instead each component now carries the machine-readable
`MODEL_SCOPE: behavioural-approximation, not protocol-conformant` designation, and the
word "provider" is defined out of existence in
`simulation/providers/README.md`. Nothing here was renamed to sound more capable.

## Boundaries

- This tree runs on the development host. It executes no target firmware, boots no
  image and is not evidence about target behaviour.
- `simulation/virtual-lab/verification/protocol_validation_report.json` is
  forbidden tooling; see `tests/test_vhl_integrity.py`.
- Changing what imports anything under this tree requires updating `model-scope.json`
  and the table above in the same change; the gate reports the mismatch otherwise.
