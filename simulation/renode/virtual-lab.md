# ZARC virtual hardware lab

This lab combines existing native Zephyr/Renode fixtures in one revision-bound development campaign. It uses the STM32H743ZI board model and the same target firmware configuration intended for later board comparison. It is not a physical board substitute, a production vehicle runtime or independent qualification. All results retain SIL scope and requirement acceptance NOT RUN.

## Run the lab

For GitHub-hosted execution, use **Actions → Virtual lab campaign → Run workflow**.
Choose `smoke` for the smallest run, `vehicle` for the four-node baseline/revised
builds, `peripherals` for the peripheral matrix, `ecosystem` for QEMU/SIL Kit/VSS
and synchronized simulation, or `full` to launch all suites. The campaign runs on
GitHub-hosted Ubuntu workers and uploads a summary plus each called workflow's
existing test evidence. `full` starts several hosted jobs and can consume
more Actions minutes and artifact storage than a single suite. No simulator is
installed on the user's workstation for this route.

The campaign is finite CI execution, not a persistent interactive virtual
machine. A green run demonstrates only the checks actually completed, and no retained
artifact of a green campaign is recorded in-tree at this revision; the report
continues to mark requirement acceptance NOT RUN and does not claim physical
vehicle equivalence.

**Supported platform and prerequisites.** `simulation/renode/lab.py` refuses any host
whose `sys.platform` is not `linux`, then requires a pre-provisioned Renode 1.17.1
portable distribution with `renode-test`, a Zephyr v4.2.0 workspace, Zephyr SDK 0.17.2
(`arm-zephyr-eabi`) and `west` on `PATH`. The five-node campaign additionally needs
`qemu-system-aarch64`, SIL Kit 5.0.8, Buildroot, `ip`, `sudo` and `sha256sum`. None of
those tools was available on the audit host, which is Windows, so the local lab path is
unexercised here and no in-tree artifact evidences a completed campaign. The exact
version pins, the guard locations and the unresolved blocker are recorded in
[the Renode README](README.md) and in
[docs/verification/emulator-evidence-scope.md](../../docs/verification/emulator-evidence-scope.md).

Use a Linux host or Linux virtual machine, a clean Git checkout, the Zephyr v4.2.0 workspace, SDK 0.17.2 (arm-zephyr-eabi), and the Renode 1.17.1 portable distribution with its Robot dependencies installed. Follow the pinned installation in [the smoke workflow](../../.github/workflows/verify-renode.yml). Use paths without spaces. The runner does not provision external dependencies, use sudo, flash devices or connect to a physical vehicle.

List the cases:

```sh
python simulation/renode/lab.py --list
```

Execute the first native smoke test, replacing the example paths with your installed tool directories:

```sh
python simulation/renode/lab.py --case smoke \
  --zephyr-workspace /opt/zephyr-workspace \
  --renode /opt/renode \
  --sdk /opt/zephyr-sdk \
  --output /tmp/zarc-lab-smoke
```

Use repeated `--case` options for a selected campaign or `--all` for all 19 local cases. Each selected case gets a separate detached Git worktree in the new output directory, so ELF files, Robot logs and variant outputs cannot overwrite a preceding case. Local runs execute sequentially to avoid conflicts in emulator ports and shared Zephyr tooling; the existing CI peripheral and vehicle matrices execute independent jobs in parallel.

The lab retains the worktrees for inspection. After copying the desired results, remove each with `git worktree remove --force /tmp/zarc-lab-smoke/smoke/checkout` (this removes generated files in that worktree). Never use that command on a working tree containing your own edits.

## Prototype inventory

| Subsystem | Local cases | Observable |
| --- | --- | --- |
| CPU and Zephyr | smoke | Boot, codec, scheduled wakeups |
| Digital and analog I/O | gpio, pwm, adc, adc-voltage, pwm-duty, dac | Native driver results, simulated input and output |
| Memory and reset | flash, watchdog | Erase/write/read and native reboot |
| Embedded buses | i2c, spi | Controlled mock response |
| Vehicle communications | can, can-network, canfd, canfd-peer, ethernet | Native loopback or isolated peer exchange |
| Integrated node | integrated | Repeated native UART and GPIO observations, analog stimulus sweep, offline visualization |
| Four-node vehicle | vehicle-baseline, vehicle-revised | Sensor, gateway, body and observer; malformed frame rejection; 50% versus 25% bench duty command |

A separate existing SIL Kit job verifies an isolated virtual CAN exchange with external tooling; it is deliberately excluded from the local runner because it requires privileged Linux setup and dependency provisioning. The separate time-grant experiment remains available under [provider lockstep](../providers/lockstep/README.md). Neither establishes a synchronized cross-provider message contract.

## Results and limitations

The top-level summary identifies the source commit, selected cases, native results and tool versions. Each case retains the console log, exact firmware and model digests, resolved workspace identity, Robot report and raw outputs under its isolated checkout. Missing native reports, missing or reordered declared test cases, failed assertions, build failures or timeouts prevent PASS. Compiler identity and ELF section reports are retained for static footprint comparison; they are not dynamic memory measurements. An interrupted campaign retains INCOMPLETE in its summary. The lab records only the selected run and does not infer a result for unselected cases.

The GPIO and integrated cases also generate the existing offline replays; the four-node cases validate both complete native UART capture sets, compare logical replay, and retain a digest-bound lab-replay.json report for subsequent use with the existing telemetry tools. Both vehicle variants also use the shared native execution script from the vehicle workflow to capture and compare body and multi-role live streams with native UART, record fixture provenance, and retain interface observations and diagnostic correlation. The lab summary binds the resulting evidence digests. Selecting both vehicle cases (including `--all`) now runs the same cross-variant engineering exchange script previously described by the withdrawn `verify-vehicle-demonstrator.yml` workflow. Both native cases must pass on the campaign revision before exchange begins. The script generates and compares repeat envelopes, verifies the recipient envelope, produces the offline presentation and recipient review, measures ECU static resources and fixture coverage, and exports four portable scenes. Outputs remain under `vehicle-baseline/checkout/build`; `exchange-result.json` and the top-level summary bind their digests. A failed exchange fails the campaign. One selected variant leaves exchange NOT RUN. The local recipient check does not establish OS network isolation; the isolated namespace requirement remains part of the campaign procedure and no tracked workflow runs it. Local vehicle cases require curl and the existing loopback ports 8766 and 8767 to be available.

Next extensions require explicit model and test implementation: LIN and additional ECU targets, DMA/cache interference, timing and memory measurements, richer sensor and actuator models, cross-provider message exchange with time authority, and physical correlation. Native model results do not prove electrical characteristics, physical timing, safety, security or production readiness. No physical procurement or deployment is part of this lab.
