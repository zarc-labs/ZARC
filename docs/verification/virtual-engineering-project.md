<!-- SPDX-License-Identifier: Apache-2.0 -->
# Offline virtual engineering project exchange

This is an additive engineering-library increment based on ZARC revision
`7c598618b70ef1c4707e344921aa8b6d950e2207`. No normative OAIF files or
controlled acceptance records are changed. The `zarc.*` envelopes are ZARC-local
versioned formats, not newly invented OAIF document types.

| Work package | Implemented offline subset | Remaining qualification |
|---|---|---|
| WP01 | Project, component, relationship, parameter, variant and scenario validation; deterministic serialization and project comparison | Studio consumption and full existing project model reconciliation |
| WP02 | Declared provider catalog, version, fidelity, timing semantics, artifact formats and limitations separate from scenario | Independent native provider observations, device coverage and availability |
| WP03 | Experiment record with project identity, scenario, component, provenance mode, tool version, completion or refusal and selected measurements; exact result comparison | Independent execution and broader experiment lifecycle |
| WP04 | Admitted OAIF 7 measurement JSON import/export and explicit affine cross-document comparison, using the existing OAIF library | Other OAIF document families, external native peers and consolidated verification |

## Library entry points

`engineering.local_exchange.virtual_engineering_project` exports
`validate_project`, `resolve_scenario`, `provider_catalog`, `compare_projects`,
`import_project`, `export_project`, `validate_experiment`, `import_experiment`,
`export_experiment` and `compare_experiments`. Inputs are JSON-shaped records;
the test fixture shows each field. All references are local to the authored
project; a changed project digest requires a new experiment record. Parameters
are exact OAIF rational values with authored unit labels, not automatically
converted quantities. Scenario seeds are descriptive inputs, not evidence that
an external simulator consumed them. An experiment document is admitted with
the existing measurement-document, semantic-library and timing schemas. The
comparison requires the existing explicit clock, quantity, frame and affine
mapping; no cross-provider equivalence or interpolation is inferred.

Provider names (including AAOS, Linux, Zephyr and QEMU) are descriptive only.
Provider catalog availability and verified formats remain unassessed. Imported
`reported-host` and `reported-emulator` modes are assertions from the submitter,
not authenticated observations; `synthetic`, `modeled` and `replayed` are separate
provenance modes. A failed or not-run experiment cannot carry a measurement
payload. External qualification is always NOT RUN. The module does not run,
configure or deploy any platform.

## Candidate trace links (partial evidence only)

| Requirement | Local evidence | Limitation |
|---|---|---|
| ZARC-ENG-004 | Project digest and section/order comparison | No approval or change application workflow proven |
| ZARC-ENG-007 | Project comparison leaves evidence applicability NOT ASSESSED | No acceptance gate disposition |
| ZARC-ENG-010 | Provider fidelity, timing and limitations declared separately | No measured independent capability verification |
| ZARC-ENG-034 | Declared formats distinct from verified formats | No independently qualified peer |

These are candidate links, not requirement acceptance. The controlled
requirements, clauses and existing historical evidence are unchanged.

## Local verification

Focused regression file: `tests/test_virtual_engineering_project.py`.
It uses the existing fictional cross-document OAIF fixture, checks round trips,
reference and version refusals, evidence posture and an independent exact
expected difference of 1/10. The locally staged subset passed six new tests and
25 existing OAIF native tests on Python 3.14.10. This is not a full checkout
or hosted consolidated verification; no release or hardware acceptance follows.
