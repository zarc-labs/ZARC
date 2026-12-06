# Static ECU resource observations

The four-role, two-variant vehicle verification workflow now measures the
actual eight verified ARM ELF images after validating the existing native
evidence envelope. The report binds each image and source commit, lists
PT_LOAD program headers and counts distinct file-backed load address,
virtual load memory and zero-fill ranges. The ranges can overlap across
metrics and are not additive. This is a static load-image observation, not
an approved flash/RAM budget or a runtime measurement.

Run from a clean checkout after the existing verified exchange workflow:

```sh
python -m engineering.simulation.ecu_resources --bundle build/vehicle-exchange --expected-digest "$MANIFEST_DIGEST" --output build/ecu-resources.json
python -m unittest tests.simulation.test_ecu_resources -v
```

The parser admits bounded little-endian ELF32 ARM executables only. Tests
use synthetic headers to check overlap, zero-file ranges, malformed
headers, out-of-bounds segments and wrong machine types. Other formats
require separate admission. For static measurement only, zero-file-byte
load segments have no file mapping to check for offset/address congruence;
all segment bounds and power-of-two alignment checks still apply. The
observed native sensor memory-only vector is included in regression tests.
This admission is not a general ELF loader or ELF conformance claim.
No real ELF measurement or native pass is
inferred from those unit vectors. Per-role linker region allocation,
reserved sections, stack/pool high-water observations, interference and
approved budgets remain open under ZARC-RT-012 and applicable placement and
runtime obligations. No acceptance or physical timing claim; C0.
