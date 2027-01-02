<!-- SPDX-License-Identifier: Apache-2.0 -->
# Hardware-free SDV demonstration roadmap review — 2027-01-02

Baseline: ZARC pre-main `64bff41d0b6662662baf586a49d598e634c5e2ca`;
main `e958fe66aa407bda2f9157cc48615257f89bee61`. Scope: the shared
hardware-free demonstration strategy defines WP01–WP10, not WP11–WP20.
Internal work packages using the same numbers are not assumed equivalent.
This targeted assessment reads the admitted offline implementation, its
focused regressions and its documented limitations; it is not every-file
semantic acceptance, independent peer qualification or production approval.

| Roadmap WP | Implemented and exercised scope | Remaining scope / evidence |
|---|---|---|
| 01 Project | `virtual_engineering_project`, `virtual_engineering_history`: provider/component references, variants, exact parameters, versioned project and revision history import, comparison | Reconcile existing project families; broader architecture descriptors and dependency metadata; demonstrate shared Studio consumer |
| 02 Providers | `provider_catalog`, `virtual_engineering_technology`, version/scope/limitations and explicit availability posture | Actual independent native observations and broader platform/provider semantics; report declarations separately from actual observations |
| 03 Results | Project-bound experiment records, logical time, exact values, lossless measurement document, incomplete outcome retention | Independent platform specimens, broader experiment lifecycle, recorded native observations |
| 04 OAIF | `oaif_native`, `oaif_measurement_document`, `oaif_measurement_comparison` and exact measurement regressions | Remaining applicable document families and independently verified mapping; consolidated release acceptance |
| 05 Adapters | JSON/CSV, MAT, Protobuf, ARXML name inventory, VSS flat descriptions, SSV scalar parameters, FMI metadata, static OpenDRIVE/OpenSCENARIO/OpenLABEL, ROS declaration, build metadata campaign | MDF independent reader and broader subsets; Arrow/Parquet dependency and evidence; full versioned external semantics; no universal conformance claim |
| 06 Vehicle model | Fictional reference architecture with component relationships, logical specimen scenario and non-actuating measurements | Broader reference topology and environmental model catalogue; Studio presentation |
| 07 Experiments | Exact pairwise comparison, sweep planning, history, descriptive statistics; new multi-candidate cohort with completeness and tolerance reporting | Actual independent repeats, richer lifecycle and cross-platform reference evidence; authored sweep is not observed execution |
| 08 Studio contract | Portable deterministic lab/project/experiment records, normalized datasets, candidate trace links; new standalone cohort report artifact | Pinned paired Studio consuming tests and shared model reconciliation; no claim that Studio currently consumes the cohort |
| 09 Evidence | Separate modes/outcomes and artifact digests; failure/incomplete reporting; cohort report preserves not-run records | Trace all applicable controlled requirements to verified evidence, actual tool/revision provenance and independent observations; no acceptance implied |
| 10 Demo | Reproducible reference lab and exchange campaign using benign fictional fixtures, Windows host calculation | AAOS emulator, Linux and Zephyr independently observed specimens, virtual guest evidence; cross-host matrix; consolidated release verification |

## Reference demo acceptance boundary

The reproducible offline reference project and multiple bounded interchange
subsets exist, with independent arithmetic expectations. No dedicated hardware
is required by the offline suite. The example's AAOS, Linux, Zephyr and virtual
platform entries are expressly not-run; a local Python host calculation does
not establish those observations. PyArrow was not available on the inspected
Windows CPython 3.14.10 host. A current peer-specific Studio consuming result,
complete cross-host matrix, full release verification and externally qualified
platform evidence are not established by this assessment. The frozen OAIF
contract and controlled acceptance records are unchanged.

The legacy lab bundle's compatibility catalogue is part of its versioned
derived payload. Its original scope is deliberately retained for wire
compatibility. The separate technology catalogue and actual exchange campaign
carry broader current subset information; their existence does not establish
qualification for the omitted standards. Any future consolidated bundle
catalogue must use an explicit compatibility migration, not silently rewrite
historical version-1 bundles.
