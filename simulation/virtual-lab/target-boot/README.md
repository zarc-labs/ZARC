# Selected target boot qualification: VHL criteria 1–4

This campaign adds native ZARC core boot probes for the three target CPU
profiles not covered by the reduced five-node P01 demonstration.

| ECU | Candidate board | CPU | Execution path |
| --- | --- | --- | --- |
| ECU-BODY-001 | qemu_cortex_m3 | Cortex-M3 | QEMU lm3s6965evb |
| ECU-PWR-001 | mps2/an386 | Cortex-M4 | QEMU mps2-an386 |
| ECU-SAF-001 | qemu_cortex_r5 | Cortex-R5 | Upstream Xilinx QEMU board runner |

These are proposed reference models, not approved production board selections.
CMake refuses a role/CPU mismatch. The same compiled source includes the
existing native ZARC core and checks a literal wire vector, admission/replay,
runtime lifecycle and real target kernel sleep before emitting its role marker.
No host replacement, physical actuation or functional safety claim.

Run on a trusted Linux host with pinned Zephyr 4.2.0 workspace and checksum
verified Zephyr SDK 0.17.2, including the required QEMU executable:

    python simulation/virtual-lab/target-boot/run.py --workspace /path/to/west --sdk /path/to/sdk --out /tmp/zarc-target-boot

A missing emulator is a failure, especially the Xilinx R5 variant; generic
QEMU may not be substituted. Each target has its own new output directory,
build log, ELF, linker map, configuration, device tree, optional HEX/BIN,
raw UART and result. The runner compares artifact hashes before/after boot
and records tool identities and source revision. Direct M3/M4 ELF loading
uses the retained artifact. R5 uses the upstream board run target; full
loaded-memory equivalence is not proven. The CI retains failed outputs too.

The P01 Renode workflow already builds and executes the M7 zones and
ARM64 Linux HPC candidate. Those results are separate and do not yet
constitute an admitted six-ECU campaign. These three new probes are not
complete body, power or safety application deployments. Physical identity,
board selection/model admission, target-specific drivers, full deployable
software, repeatable exact-revision integrated boot evidence, RISC-V
portfolio admission and independent review remain open. No frozen SRS,
inventory acceptance status or full-scope gate is altered.

## Selected runtime and evidence integration

The role service is compiled into the native boot probes. It models bounded
bench request eligibility, invalid or stale input refusal, maintenance hold,
low supply refusal and explicit fresh zero rearm. The R5 role is a read-only
observer and never grants output eligibility. These are candidate logical
services, not complete role-specific driver bindings or safety functions.

For retained P01 artifacts and independent target evidence from exactly one
commit, run:

    python simulation/virtual-lab/target-boot/aggregate.py --root . --targets /path/to/retained/targets --commit <sha> --out build/vhl-six-role-evidence.json

The target directory contains body, power and safety subdirectories with
result.json, UART and original build artifacts. Reconciliation re-executes
the existing P01 evidence gate and checks actual retained bytes and unique
role/CPU markers. It deliberately does not claim simultaneous six-node
execution or physical readback. The recovered auxiliary model and its
shared-battery adapter remain model-level simulations with no native wiring.

## Native session and vehicle model campaign

After building all three target probes once, run the retained ELF sessions
on the same checkout and pinned workspace:

    python simulation/virtual-lab/target-boot/session.py --targets /tmp/zarc-target-boot --workspace /path/to/west --sdk /path/to/sdk --commit "$(git rev-parse HEAD)" --out /tmp/zarc-target-session
    python simulation/virtual-lab/target-boot/vehicle_campaign.py --targets /tmp/zarc-target-boot --workspace /path/to/west --sdk /path/to/sdk --commit "$(git rev-parse HEAD)" --out /tmp/zarc-vehicle-session

The first campaign runs all three native firmware sessions concurrently and
compares their real UART observations against a fixed independent scenario.
The second loads the single canonical vehicle-plant `p01-profile.json` under
`simulation/virtual-lab/models/vehicle-plant/`; no target-boot copy is maintained.
It feeds prior electrical/network model observations to those same
native applications, retaining role status and gating only simulated window
load. It covers initial hold, fresh-zero rearm, maintenance, LIN observation
loss and recovery. The R5 application is a read-only observer. The existing
CAN FD, LIN, FlexRay and Ethernet/TSN reference models share the plant logical
grant; they are not native bus controllers or physical clock synchronization.
No physical device or network socket is used. Both runs retain raw UART and
require unchanged original build artifacts. Missing or divergent native
records fail the selected campaign. These source additions do not qualify
production hardware or close full-scope acceptance.

Each accepted sample records actual guest uptime, local cycle delta and
observed stack free space. These are native local measurements, not WCET,
physical performance or synchronization accuracy. The native session also
withholds input after a valid nonzero sample and requires each target to
emit a local kernel-clock timeout before testing fresh-zero recovery. The
five-second timeout is a selected bench liveness assumption, not an approved
vehicle deadline.

That guard is only meaningful if guest time advances with host time. On the
R5 profile two emulation defaults prevented it: the board declares a 5 MHz
system timer that the pinned emulator clocks at 120 MHz, and the upstream
board runner adds `-icount shift=3,align=off,sleep=off`, which lets virtual
time run ahead of host time while the loop idles. Measured against host
monotonic time, guest time ran 23.7x fast from the frequency alone and 35x to
75x fast, load dependent, with icount enabled, so the guard expired between
back-to-back grants. `firmware/r5-host-clock.conf` and its overlay correct
the TTC frequency and run the R5 profile without icount; the same measurement
then reports 1.00x to 1.05x, and grant 11 still has to produce a real
TIMEOUT. The M3 and M4 profiles are launched directly without icount and
need no correction. This is emulated clock fidelity, nothing more: the
lab still makes no real-time, jitter or deadline claim.

## Retained vehicle observations

    python3 simulation/virtual-lab/visualization/vehicle_observations.py --trace /tmp/zarc-vehicle-session/vehicle.jsonl --snapshot /tmp/studio.json

The read-only table and 3D browser viewer are maintained in [ZARC-Studio](https://github.com/zarc-labs/ZARC-Studio/pull/141). Use the exact source revision and retained trace with the viewer. Native role observations and model provenance remain distinct; no actuator commands are sent. Missing/incomplete captures are not success evidence.
