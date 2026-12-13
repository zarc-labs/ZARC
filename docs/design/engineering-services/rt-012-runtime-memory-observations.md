# RT-012 runtime memory observations

Status: candidate implementation; acceptance NOT RUN.

The controlled ZARC-RT-012 acceptance criterion requires separate flash and RAM
headroom accounting for an approved laboratory target, including reserved
sections, maximum stack and pool allocation, linker maps and runtime
observations. The existing ecu_resources module provides static ELF and declared
allocation accounting. This increment adds a separate supplied-sample summary
in runtime_memory.summarize_runtime_memory.

## Input and output contract

The caller supplies a plan with schema zarc.runtime-memory-plan/1, exact
source commit, image, allocation and workload digests, a clock identifier,
start/end timestamps in milliseconds, maximum sampling gap, and a named
inventory of stack, heap and pool regions with allocated byte limits.

The observation object uses schema zarc.runtime-memory-observations/1 and
contains the plan digest and a list of region_id, time_ms, used_bytes samples.
Both input digests must match separately supplied expected fingerprints. Each
region's timestamps must strictly increase; samples must lie within the
declared window. Unknown regions, duplicate inventory and malformed values are
refused. A missing region, missing endpoint or excessive sampling gap produces
INCOMPLETE; an observed peak over the declared limit takes precedence.
An explicitly empty, digest-matched sample list retains every declared region
as INCOMPLETE with unknown peaks and timestamps, never zero measured usage.
Malformed inventories and mismatched digests are still refused.
The output includes each region's observed peak, sample count, first and last
sample, maximum gap and declared limit, and is bound by a canonical digest.
No input is changed.

The test module tests exact capacity, deterministic output, missing inventory,
sampling gaps, over-budget observations, invalid samples and digest mismatch.
Run from a full checkout with the documented PYTHONPATH:

    python -m unittest tests.simulation.test_runtime_memory -v

## Remaining RT-012 obligations

This function neither measures a target nor establishes the authority of the
caller-supplied plan. Actual target stack/heap/pool collectors, continuous or
appropriately qualified peak instrumentation, clock correlation, approved
allocation/linker-map provenance, physical reference budget measurement and
independent verification remain open. The observed maxima are not guaranteed
bounds on unsampled peaks. Do not combine independent peaks as simultaneous
RAM usage. The 20 percent static headroom decision remains separate.
