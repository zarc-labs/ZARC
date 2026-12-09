# Cross-compiled reference-vector firmware

WP04/WP05 candidate; isolated functional fixture, not a production ECU image.
The existing 21-role Python reference generates 504 input/output vectors from
24 complete logical frames. The portable C verifier checks all expected output
values and provides volatile `zarc_vector_result` (1 match, 2 mismatch) and
`zarc_vectors_checked` symbols for a future emulator observer. The host build
executes the verifier; Clang/LLD then builds freestanding ELF32 images for
Cortex-M3 and Cortex-M4 (Thumb), and RV32IM. A minimal startup sets the stack from the ARM
vector table or RISC-V startup code; no OS, peripherals or network are used.
The target program loops after recording its result unless the optional
isolated QEMU semihosting result channel is enabled. These are inspection
images, not a native provider integration or a synchronized vehicle campaign.

From the repository root, with local cc, clang and ld.lld installed:

```sh
PYTHONPATH=src:. python -m engineering.simulation.reference_target_campaign build/target-vectors
PYTHONPATH=src:. python -m unittest tests.simulation.test_reference_target_campaign -v
```

Record the exact ELF hashes, machine and entry points, generated vector digest
and host result. Verify the result symbols on an admitted emulator before
claiming target execution. Target execution and acceptance remain NOT RUN;
no physical, production, timing, protocol or safety qualification; C0.
