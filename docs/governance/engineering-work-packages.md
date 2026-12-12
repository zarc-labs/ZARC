# Approved paired engineering implementation scope

Scope decisions explicitly approved in the project conversation on 12 December 2026. This is a scope record, not a signature, a replacement for the controlled ZARC requirements baseline, or an acceptance verdict. Each completion check is prospective until supported by exact-revision executed evidence.

| WP | Priority | Approved scope | Completion check |
| --- | --- | --- | --- |
| WP-01 | Critical | All five vehicle architectures, configurable ECU allocation and synchronized native emulation | For distributed, domain, zonal, centralized and hybrid configurations: build the admitted topology, exercise actual virtual ECUs and cross-ECU communication, verify time/order and update the live 3D view using native observations. |
| WP-02 | Critical | One-hour continuous runtime qualification, resource monitoring, recording and replay verification | Run 3600 matched one-second grants continuously; retain actual duration, host resource observations, recording seal and exact replay comparison. Distinguish logical duration from wall time. |
| WP-03 | Critical | Single authoritative engineering project identity across all perspectives | Bind requirements, architecture, configurations, sources, build, simulation, debugger, diagnostics, measurement, calibration, verification and evidence to the exact saved revision. Refuse stale results. |
| WP-04 | Critical | Automated per-ECU firmware generation, compilation and virtual deployment using Zephyr and Linux | Generate, compile and virtually deploy each selected ECU using provisioned Zephyr/Renode and Linux/QEMU; verify image identities and actual inter-ECU communication. |
| WP-05 | High | C, C++, Rust and Python language servers with persistent indexing and semantic refactoring | Exercise actual language servers for all four languages, indexing persistence, live diagnostics, completion, definitions, references, rename and semantic refactoring, including stale-edit refusal. |
| WP-06 | High | Synchronized multi-ECU virtual debugging using GDB, LLDB and Python debuggers | Exercise authorized virtual targets with synchronized execution, coordinated breakpoints, call stacks, variables, watches, registers, bounded memory inspection and communication traces. |
| WP-07 | Critical | One-click automated engineering workflow with independent stage execution and verification | Exercise one-click and individual configure, generate, build, virtual deploy, simulate, debug, measure, record, replay, verify and evidence stages; verify dependency failure, cancellation and result inspection. |
| WP-08 | High | Adaptive performance optimization across low-end computers, laptops and workstations | Detect hardware capabilities, exercise adaptive GPU rendering and CPU fallback, bounded resource allocation and benchmark CPU, GPU, RAM, storage and communication on representative configurations. |
| WP-09 | High | Intelligent automatic recovery, checkpointing, reconnection, restoration and controlled execution resumption | Inject interruptions, validate checkpoint identity and cleanup, reconnect, restore project and resume only an admitted compatible state without fabricated success. |
| WP-10 | Critical | Exhaustive engineering verification, complete traceability, dependency review and zero unresolved defects within approved scope | Review both exact trees, requirements, dependencies, licenses, architecture, actual native and regression results, performance and recovery; reconcile all known in-scope defects and synchronized published documentation. |

## Completion boundary

All ten packages must be implemented, reviewed and verified together. Merge reviewed changes to main, preserve published tags and history, reconcile in-scope defects, publish consistent documentation and retain revision-bound reproducible evidence. Physical ECU deployment, external automotive certification, enterprise collaboration and seven-day endurance qualification are excluded. No acceptance or signing decision is implied by this record.

The machine-readable scope is in `engineering-work-packages.json`. The corresponding record in the paired repository must have identical bytes. Existing requirement IDs, approval manifests and verdicts are not changed.
