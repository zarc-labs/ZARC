# Recorded synchronized replay campaign (candidate)

IDC-06/08/15/16; WP03/05/06/17/49 partial. Reuse the existing native
Renode/SIL Kit ten-grant classic-CAN payload experiment. After at least two
runs, retain each run's trace, UART and ARM ELF bytes in directories named
`run-<id>` (lowercase letters, digits and hyphens). Each directory must contain
exactly `trace.txt`, `uart.txt` and `firmware.elf`. Keep a `manifest.json` in
the common root, with schema `zarc.synchronized-replay-campaign/1`, exact
`source_commit`, declared `toolchain_sha256`, and `runs`: a list of records
with `id`, `trace_sha256`, `uart_sha256`, `elf_sha256`. All digests are lowercase
SHA-256. Retain the expected manifest digest independently.

```
PYTHONPATH=src:. python -m engineering.simulation.synchronized_campaign ROOT \
  --expected-commit COMMIT --expected-manifest-digest DIGEST
PYTHONPATH=src:. python -m unittest discover -s tests/simulation -t . -p test_synchronized_campaign.py -v
```

The report compares logical grant and payload observations using the existing
native-capture oracle, verifies the same firmware bytes, and retains each
native request timestamp rather than normalizing away variation. The timeline
is for recorded-only visualization; publication/delivery grants are logical
boundaries, not measured physical message timestamps. No reverse authority.
Distinct directory names and matching digests cannot authenticate executions;
the toolchain digest is declared, and the ELF header is not a full ELF validator.
Only a stable trusted evidence directory is supported. Unit tests use synthetic
captures; native repeat executions and independent acceptance are required.
