# Selected native runtime verification campaign

This additive gate is intended for the integration coordinator's existing
pinned native simulator job, after the two original lockstep firmware images
and their SHA-256 files have been produced on the same clean candidate checkout.
It does not replace existing tests, reduce coverage or alter branch protection.

Use the existing Zephyr v4.2.0 workspace (exact commit
`413b789deb391d3a37d06b463288a5fe765ee57e`), SDK 0.17.2, Renode v1.17.1
external-control client (`e91f8232b77f0b73d8f0804da6d2b231be4af046`), and
checksum-verified SIL Kit 5.0.8 archive. The former combined gate workflow was
withdrawn from the tree, so provision them by hand. Provision the actual
Renode executable, `renode-test`, the registry and Zephyr-compatible ARM and
RV32 QEMU binaries before isolating the network. The script does not download
software or change the workflow. Use a disposable clean checkout and keep
all original workflow evidence.

Export `ZARC_EXPECTED_COMMIT` (exact candidate HEAD), `WEST_WORKSPACE`,
`ZEPHYR_SDK_INSTALL_DIR`, `RENODE_CLIENT`, `SILKIT_PREFIX`, `REGISTRY`,
`QEMU_BINARY`, `QEMU_RISCV32_BINARY`, and the existing `LD_LIBRARY_PATH` and
`PATH`. QEMU paths must be absolute, share a directory, and use the native
`qemu-system-arm` and `qemu-system-riscv32` names. Invoke:

    bash simulation/providers/runtime-lockstep/run-native.sh

Then execute the second script inside the same type of disposable loopback-only
network namespace already used by the original lockstep job, with the exported
environment explicitly preserved and the unprivileged repository owner as the
execution identity. The namespace must have no IPv4 or IPv6 routes and no
interfaces other than loopback. Do not execute against external simulators or
physical devices.

    bash simulation/providers/runtime-lockstep/run-native-isolated.sh

The selected campaign requires all of:

- Host protocol regression and native guest build; actual QEMU single-guest
  and two-guest typed message exchange, restart and shutdown, with exit zero.
- Ten exact Renode clock grants under SIL Kit and all native firmware markers.
- Actual Renode CAN request, SIL Kit relay, QEMU guest transform and native
  Renode reply, with exact grant relationship and native firmware oracle.
- Actual Zephyr native application tests on Cortex-M3 and RV32 (one runnable,
  passing console testcase per board; ELF, kernel config and handler log).
  Twister 4.2 reports fully qualified board identities; the verifier requires
  the exact Cortex-M3 and RV32 board targets. Each original `.config` is
  copied byte-for-byte to a nonhidden `kernel.config` for artifact retention.
- Unchanged exact candidate and input artifact hashes before/after execution.

Retain `build/runtime-native-evidence/`, `build/runtime-lockstep-evidence/`,
`build/runtime-combined-evidence/`, both Robot result directories, and the
three guest ELFs/maps/configs as applicable. `summary.json` records artifact
hashes and the selected campaign result only. It never indicates complete
requirements or product acceptance. A missing tool, build, run, marker, test
report or input fails the gate; a failure may leave partial diagnostic logs.
The parser does not independently authenticate the execution environment or
producer of the logs. QEMU guest logical time is not its emulator hardware
clock; Renode reset capability, universal schemas, physical timing, full
hardware isolation and remaining independent review are separate gaps.

At authoring, the parser's synthetic evidence unit tests and Bash syntax
checks were executed on the host. The actual native campaign is NOT RUN:
the pinned SDKs and simulators were not available in the authoring sandbox.
