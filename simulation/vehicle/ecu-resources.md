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

## Declared allocation accounting (ZARC-RT-012)

The same command optionally takes `--allocation <json>` and
`--allocation-sha256 <canonical-object-sha256>`. Supply schema
`zarc.virtual-memory-allocations/1`, the verified report's source_commit
and manifest_sha256, and one row per variant/ecu_role. Each row has an
allocation containing elf_sha256, linker_map_sha256, regions (flash and
ram lists of half-open byte-address intervals), and explicit reserved,
stack and pool interval lists. Stack and pool intervals must be in RAM.
All load and extra intervals must fit a declared region. Disjoint budget
regions and union counting avoid duplicate accounting; a region crossing
is refused rather than silently split. The exact integer comparison
checks remaining bytes * 5 >= budget bytes separately for flash and RAM.
Basis points are rounded down for display only. The existing report is
unchanged when the optional inputs are absent. The allocation manifest
is independently pinned by the caller and each allocation binds the ELF
digest. The linker map identity is supplied, not independently verified
against a map file. Allocations are declared candidate inputs, not an
approved physical target budget; runtime high-water and final acceptance
remain unmeasured/NOT RUN. Tests cover the 20 percent boundary, overlap,
one-byte shortfall, mismatched pins, out-of-range and wrong-memory
allocations and report inventory.

## Supplied runtime memory observations

See [RT-012 runtime memory observations](../../docs/design/engineering-services/rt-012-runtime-memory-observations.md) for the separately pinned stack/pool sample summarizer and its regression cases. These supplied observations are not physical measurements or proof of continuous high-water bounds.
