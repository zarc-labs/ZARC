# Native QEMU regression campaign (candidate)

IDC-05/06/08/15/17, WP05/49 partial. Reuse the existing pinned Zephyr QEMU
native batch provider and independent artifact verification. Run the existing
logical fixture two to four times on each supported ARM Cortex-M3 and RV32
board; compare parsed observations, pin source and compare recorded tool identity
within each target and Zephyr revision across targets. Preserve every run's ELF,
UART, console and provider record in its own new output directory. Report actual
ELF-byte equality separately from logical equality; a differing ELF hash is not
proof of differing behavior and a matching observation is not hardware equivalence.

```sh
PYTHONPATH=src:. python -m engineering.simulation.qemu_native_campaign \
  --source-root "$ZARC" --source-commit "$COMMIT" --zephyr-workspace "$WEST_WS" \
  --sdk "$ZEPHYR_SDK" --arm-qemu "$ARM_QEMU" --riscv-qemu "$RV32_QEMU" \
  --output "$NEW_OUTPUT" --repeats 2
PYTHONPATH=src:. python -m unittest discover -s tests/simulation -t . -p test_qemu_native_campaign.py -v
```

Provision both QEMU binaries, west, pinned Zephyr and SDK beforehand using the
existing provider instructions. The orchestrator does not download tools, use
mock fallback, or publish a completion record on a failed run. Retain the output
outside the checkout and toolchain. Caller must independently retain the final
record digest and verify tool provenance; self-produced hashes are not independent
attestation. Only a trusted stable local environment is supported. Unit tests
mock execution dispatch and verify synthetic artifact files through the existing
parser and verifier. Actual native execution on both targets remains mandatory;
no timing, peripheral, physical, product or independent acceptance is inferred.
