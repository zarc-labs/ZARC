<!-- SPDX-License-Identifier: Apache-2.0 -->
# Hardware-free virtual SDV lab: offline reference package

The reference demonstration is a fictional mathematical specimen, with
independent expected lengths of 1, 1.5 and 2 metres and a variant offset by
0.1 metre. The variant represents its samples in centimetres. The resulting
OAIF measurement documents use the frozen semantic and timing contract;
the logical sample index is not a physical timing measurement.

## Reproducible local demonstration

Run the examples/virtual-sdv-lab/generate.py example with the ZARC engineering
package available on the Python import path and provide the full source revision
as the --source-revision argument. The example writes one JSON bundle to
standard output. The revision is a caller-provided label, not a verification of
the checkout. No external platform is launched or required. The bundle is
deterministic for identical inputs and can be admitted again with
import_lab_bundle. The latter recomputes comparison and summary records and
rejects disagreements rather than accepting a report as proof of execution.

The reference includes eight explicitly not-run platform observations (AAOS,
Linux, Zephyr, QEMU, Renode, FMI, AUTOSAR and ASAM). Only the two mathematical
specimens produce results. Neither the reference nor an imported report
establishes physical or independent peer qualification.

Projects can now retain every technology catalogue platform label (including
legacy aliases and individual Ubuntu, Debian, ThreadX and Xen names) as authored
provider descriptions. No additional availability or execution is inferred.
Existing projects and the version-1 reference lab retain their prior provider
records and compatibility payload. The separate technology catalogue remains
the source for the expanded descriptive capability inventory.

## Work-package disposition

| Package | Increment | Residual work |
|---|---|---|
| WP01 | Existing project model reused | Consolidate remaining project families and Studio peer evidence |
| WP02 | Capability and limitation catalog plus not-run platform records | Independently observed native provider evidence |
| WP03 | Experiment summaries, result catalog and failure retention | Native lifecycle evidence |
| WP04 | Exact OAIF measurement unit editing and round-trip | Other applicable OAIF document families and independently qualified peers |
| WP05 | ZARC measurement-table CSV and OAIF measurement JSON | General third-party format adapter qualification |
| WP06 | Fictional reference architecture and sample scenario | Broader reference model catalogue |
| WP07 | Exact comparison and bounded authored parameter sweep plans | Additional statistics and independent experiment evidence |
| WP08 | Versioned portable project, result and report bundle | Studio consuming peer not verified |
| WP09 | Mode, outcome, scope and qualification labels; recomputed report | Formal requirement acceptance and independent evidence |
| WP10 | Reproducible Python example and regression suite | Consolidated verification and genuine native platform observations |

## Interchange subset

The CSV envelope is **ZARC-specific**. Its header is
`zarc.measurement-table/1,ordinal,json`; the first record carries the original
OAIF JSON metadata and later rows carry ordered measurement objects. It uses
UTF-8, ordinary CSV quoting and the active Python CSV field limit. It does not
claim to implement arbitrary automotive CSV dialects. Within the admitted subset
it preserves the exact rational values, unavailable states, unit identities,
uncertainty, clock metadata and measurement order. No conversion to lossy
floating point or inferred timestamp alignment is performed. Unsupported format
families are explicitly unqualified in the lab compatibility catalogue.

The bundle format `zarc.virtual-engineering-lab/1` is an application envelope,
not an extension of OAIF. It contains authored project, experiment records,
comparison requests and computed results, provider catalogue, format compatibility
and outcome counts. Consumers must distinguish declarations from observations.

## Verification

Local focused tests on Python 3.14.10: eleven virtual project/lab tests and
twenty-five existing OAIF native tests passed. Tests include independently
calculated rational differences, missing observations, large signed ticks,
CSV and bundle round trips, version/order refusals, failure retention and
parameter sweep planning. This is a staged subset, not a consolidated run.
Candidate requirement links remain the partial links documented in
virtual-engineering-project.md. No controlled acceptance register is changed.
