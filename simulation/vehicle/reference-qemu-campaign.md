# QEMU reference-vector execution candidate

The fixed cross-compiled vector verifier has an optional semihosting result
channel. The campaign builds fresh Cortex-M3, Cortex-M4 and RV32IM images, pins each
provisioned emulator binary, runs the ARM lm3s6965evb, ARM mps2-an386 and RISC-V virt machines
without network devices or interactive monitors, and requires successful
process termination plus the exact 504-vector result marker for all three images.
Firmware and emulator fingerprints are rechecked around execution. Captured
stdout and stderr are retained in the new output directory.

Run from a full checkout with Clang, LLD, cc and both QEMU system emulators
provisioned and independently approved (substitute their approved SHA-256s):

```sh
PYTHONPATH=src:. python -m engineering.simulation.reference_qemu_campaign \
  build/qemu-reference --arm-sha256 APPROVED_ARM_DIGEST \
  --riscv-sha256 APPROVED_RV_DIGEST
```

This executes a fixed vector verifier, not independently booting vehicle
nodes, native inter-ECU communication, target OS services or live synchronized
vehicle control. No physical or product acceptance is inferred. The target
execution path is unverified in an environment without QEMU; compiler and
harness tests are separate from emulator execution. C0.

## CI development execution

The synchronized simulation workflow invokes this fixed campaign after its existing native runtime checks, using the already provisioned SDK QEMU pair and the recorded exact source revision. It executes in a separate network namespace with no external interfaces, retains all three ELF images, stdout/stderr, compiler package versions, emulator hashes and the campaign JSON. These CI-derived tool digests identify the provisioned candidate executables; they are not independent tool approval. Missing dependencies, unexpected output or nonzero exit fail the job. No claim is made before the actual run succeeds.

The Cortex-M4 binding uses the MPS2 AN386 model described in the official
QEMU board documentation (https://www.qemu.org/docs/master/system/arm/mps2.html).
It extends CPU-level fixed-vector portability coverage, not the dedicated
power-management ECU, its peripheral inventory, or the full vehicle network.
