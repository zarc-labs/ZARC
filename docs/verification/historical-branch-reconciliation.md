# Historical branch reconciliation

<!-- SPDX-License-Identifier: MIT -->

Snapshot: 2026-12-10, main `d7f7b0c97166840a39f93b341608543868e45d3f`. Development history reconciliation only; not technical acceptance.

All 13 corresponding historical PRs are recorded merged. Compared archive changes relative to their merge bases with the pinned main tree. 169 changed-path instances: 130 byte-identical, 39 differing, none absent. Rechecked the differing files by scope. The 24 shared library/test CMake differences were additions to module lists: all archive-added source modules, installed headers and CTest entries appear in the pinned main lists. The eight older smoke workflow variants retain their 24 Python suite names in the current 27-name list and retain host CTest. PR 795's native review, smoke and VHL definitions still trigger on main pushes (Renode definition identical); the VHL workflow's repository-level state is disabled_manually and is a separate execution blocker. The changed advisory test in PR 800 only adds zero initialization of three locals. PR 803's architecture workflow adds aggregate and owner-decision tests; the integration status and aggregate inventory now reflect all 27 restored gate files rather than the old deferred set. No test-execution result is inferred from this file-level review.

| Archive ref | Exact commit | Paths | Identical | Disposition |
| --- | --- | ---: | ---: | --- |
| `archive/pre-rebase-pr-788-fc0d3cbb` | `fc0d3cbbf8f913f6cf58c683e43c1849e16e47ee` | 5 | 3 | Safety monitor; library, headers and CTest retained |
| `archive/pre-rebase-pr-789-7bebba53` | `7bebba537ff48c901506366f07ae110546f504ce` | 10 | 7 | Update admission and plan; build and smoke coverage retained |
| `archive/pre-rebase-pr-790-daacf4dd` | `daacf4dd82ef6584ed5e5eb48b3f3b38fb3ed947` | 5 | 3 | AI gate; build registration retained |
| `archive/pre-rebase-pr-790-e457446e` | `e457446e14bf62cd37191103152342ba4c041396` | 7 | 4 | AI gate plus fixture and smoke coverage retained |
| `archive/pre-rebase-pr-791-e9296904` | `e9296904052707948ad318778fbd074088facf28` | 10 | 7 | Access policy and security lifecycle; build and smoke coverage retained |
| `archive/pre-rebase-pr-792-c0ada65c` | `c0ada65c3650c48d2851af12415acc725b32d7e7` | 16 | 13 | Host adapter, binding, services and relocation; build and smoke coverage retained |
| `archive/pre-rebase-pr-793-5a7a9e85` | `5a7a9e85d7b65f8cfce46b3d28fe081b254b268b` | 19 | 16 | Transport, zonal traffic, routing, network management and LIN; build and smoke coverage retained |
| `archive/pre-rebase-pr-795-3ace7e16` | `3ace7e16b2cde4f2c367cc97969f97ce4601e022` | 4 | 1 | Main push triggers retained; VHL execution disabled separately |
| `archive/pre-rebase-pr-796-4a72d75c` | `4a72d75cd638a6ec69fefaa730a58cfe3032286d` | 22 | 19 | Contract semantics, descriptors, ownership, reset, placement and actuators; build and smoke coverage retained |
| `archive/pre-rebase-pr-797-dbd55953` | `dbd55953ab177e33c7ad05b6572822fdfec91226` | 19 | 16 | Lock policy, power, time, sampling and device; build and smoke coverage retained |
| `archive/pre-rebase-pr-798-584eb779` | `584eb7796ddd8d9560fd11fb62a8a08abb378d40` | 19 | 16 | Diagnostic catalog, domain, interoperability, IPC and identity; build and smoke coverage retained |
| `archive/pre-rebase-pr-799-6802a2b7` | `6802a2b7a3437ced1686fe0c808f917584b0b451` | 15 | 13 | Guest lifecycle, broker quota, HAL and telemetry; build registration retained |
| `archive/pre-rebase-pr-800-c9115083` | `c9115083f00990ca37802ccc870e93609b6b042e` | 14 | 11 | Model deployment, budget, identity and inference; advisory fixture now zero-initializes locals |
| `archive/pre-rebase-pr-803-4f7d1598` | `4f7d15984ec3810f3194e847d722cf06920bd25f` | 4 | 1 | Architecture and clause gates retained; 27-gate inventory supersedes old deferred set |

The archive history is joined through explicit merge parents; current-main content is retained except for this reconciliation record. No archive ref, published tag or historical commit is deleted. This records a maintainer-level content disposition, not independent review or a claim that the old and new builds have identical behaviour.

## Separate deferred audit branch

`fix/audit-register-batch-2` at `bebd0d1e74e68f7277248490f5720d983d8193cb` is excluded. Its PR #768 was closed in favor of the five-file subset #774, leaving 161 paths deferred. At the pinned main, 5 of 166 changed paths match, 149 differ and 12 are absent at the old path. Selective porting and exact-revision testing are required; do not mark the branch fully reconciled or merge it wholesale. See [#825](https://github.com/zarc-labs/ZARC/issues/825) and [#826](https://github.com/zarc-labs/ZARC/issues/826).
