# Declared memory placement and protection admission

Candidate implementation of the configuration-admission portions of
ZARC-PL-013 and ZARC-PL-019. The versioned Python contract
`engineering.platform.memory_placement.check_memory_placement` binds a
caller-selected exact target, profile and image to declared inventory and
linker-map SHA-256 references. It accepts a bounded, non-aliasing bank and
placement inventory, rejecting contradictory ranges, unavailable banks or
protection capabilities, missing declared startup dependencies, incompatible
cacheability and insufficient declared bandwidth or endurance.

Banks declare flash, RAM, TCM or external memory, access properties, optional
MPU/MMU protection and DMA protection. Placements declare the required
properties, privilege separation and limits. External banks require a named
startup dependency. False executable/writable flags on a placement mean no
such capability is requested, not proof of hardware enforcement of NX or
read-only access. Zero bandwidth/endurance requirements mean no minimum
requested. Null bank endurance is unknown, not unlimited.

Run the portable contract tests with
`PYTHONPATH=src:. python -m unittest tests.platform.test_memory_placement -v`.
The admission report retains exact declaration identity and validated
placements. SHA-256 fields are supplied references, not verified evidence
files. The contract does not program protection, configure hardware, parse
linker maps, observe startup, or measure bandwidth/endurance. Actual target
configuration linkage, physical measurements, benign isolation verification
and independent review remain open. No acceptance or physical verification
is inferred from declaration admission.


## Retained linker-map and inventory reconciliation

The optional `engineering.platform.memory_linker_evidence.reconcile_memory_linker`
entry accepts an independently pinned `zarc.memory-linker-review/1` document
containing the existing placement plan and a one-to-one mapping from every
declared placement ID to an explicitly selected GNU ld output-section name.
The expected review fingerprint uses sorted compact UTF-8 JSON with no
non-finite numbers. The target inventory bytes must match the plan's inventory
digest and exactly reproduce the target/profile/image, capabilities, startup
dependencies and banks under `zarc.memory-target-inventory/1`. The retained
linker map bytes must match the plan's map digest. The selected top-level
output section VMA and byte length must match each reviewed placement; both
inline and wrapped GNU ld output-section rows are supported. Indented input
sections, missing/duplicate selected sections and other map dialects are not
substituted. A successful scoped match does not establish all output sections,
LMA or ELF coverage, build authenticity, physical startup, protection
enforcement or measured resource limits. Physical and acceptance verdicts
remain NOT RUN.

Run `PYTHONPATH=src:. python -m unittest tests.platform.test_memory_linker_evidence -v`.


## Pinned ARM image reconciliation

`engineering.platform.memory_image_evidence.reconcile_memory_image` accepts
a separately pinned `zarc.memory-image-review/1` envelope binding the selected
source revision, actual ELF SHA-256 and nested linker review. It invokes the
existing linker/inventory validator and ARM ELF32 program-header parser.
Every nonempty virtual load range and every file-backed physical load range
must lie in a single available declared bank. ELF writable/executable segment
flags cannot exceed the bank capability declarations. Selected linker VMA
ranges must be fully covered by the union of admitted virtual load ranges.
Overlapping and adjacent intervals, including a same-address load image and
virtual range, count only once in each bank. Zero-file segments do not consume
load-image bytes. The output retains per-segment bank assignment and static
per-bank occupancy before other allocations.

This is a restricted static image reconciliation: not complete ELF section
identity or map LMA reconciliation, not proof of actual loaded addresses or
build authenticity, and not approval of headroom. Non-loadable sections,
reserved/stack/pool/heap accounting and actual runtime watermarks still
require an applicable reviewed profile and separate observations. Existing
runtime, physical and acceptance states are not promoted.

Run `PYTHONPATH=src:. python -m unittest tests.platform.test_memory_image_evidence -v`.

## Selected runtime memory watermark reconciliation

The new `engineering.platform.memory_runtime_evidence.reconcile_memory_runtime`
reuses the exact pinned ARM ELF, linker and memory-bank reconciliation. Its
independently pinned `zarc.memory-runtime-review/1` binds a run ID, the
image review, selected stack/heap/pool reservations and the retained capture
SHA-256. A `zarc.memory-watermark-capture/1` document names the same source,
image digest, target/profile/image, run ID and reservation-list digest.
Each admitted region contains its reserved byte count and 1–4096 retained
used-byte samples; peaks are derived, not inferred from allocation size.

Reservations must be disjoint, within declared available writable memory,
and either fully covered by writable ELF VMA ranges (no double count) or
additional and disjoint from static load ranges. The report retains per-bank
selected occupancy and a candidate 20% free-space check, missing-region
status, observed peaks and reservation exceedances. Missing observations or
an exceedance cannot yield a selected budget match. The supplied capture
and reservation list do not establish completeness of all runtime allocation,
actual measurement collection, producer authenticity, approved headroom,
physical qualification or product acceptance. Target-side collection and
independent qualification remain separate. Run the fixture regression with
`PYTHONPATH=src:. python -m unittest tests.platform.test_memory_runtime_evidence -v`.

## Timestamped selected memory evidence

The optional `reconcile_timed_memory_runtime` entry joins the existing
memory runtime reconciliation and RT-012 sampling-window summary. Its
separately pinned `zarc.timed-memory-runtime-review/1` envelope contains
the runtime review and expected canonical digests of the timestamped plan
and observations. The latter must reference the identical source, ELF
and reservation-list digest. Region names, kinds, limits and ordered
sample values must match the retained capture. The existing timed profile
supports stack, heap and pool reservations; unsupported kinds are not
silently converted or omitted. The scoped combined budget result requires
both the existing selected accounting check and complete, within-budget
sampling windows. Incomplete windows, exceeded limits and missing evidence
do not establish a successful combined check.

This remains supplied-sample evidence; collection, clock correlation,
all-allocation coverage, approved headroom and physical acceptance remain
unverified. Run `PYTHONPATH=src:. python -m unittest tests.platform.test_memory_runtime_evidence -v`.
