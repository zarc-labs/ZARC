# QEMU native evidence verification (candidate)

IDC-06/08/16, WP05/49. Verify the existing `qemu_provider.execute` output
without executing any supplied artifact. Require an externally retained record
SHA-256 and exact source commit. Rehash the retained ELF and UART, check the
ELF32 little-endian executable header and ARM or RISC-V machine identifier,
and reuse the established logical UART oracle. Optionally compare the exact
QEMU executable bytes against the recorded digest. No external dependencies.

```
PYTHONPATH=src:. python -m engineering.simulation.qemu_native_evidence OUTPUT \
  --expected-commit COMMIT --expected-record-digest DIGEST --binary QEMU
PYTHONPATH=src:. python -m unittest discover -s tests/simulation -t . -p test_qemu_native_evidence.py -v
```

A successful result means artifact consistency only. The ELF header is not a
full ELF validator or proof that these bytes executed. Toolchain identity,
record authenticity and externally retained digest trust remain caller duties.
Use a stable, trusted evidence directory; concurrent writers are out of scope.
The report is read-only, with no simulator or actuator control authority. Tests
use synthetic ELF headers and UART fixtures, not a native simulator run. No
physical equivalence, timing, independent approval or requirement acceptance.
