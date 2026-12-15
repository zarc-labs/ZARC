# Scoped OAIF consumer trace review — 2026-12-15

Engineering review only; not a controlled requirements amendment or acceptance.
This audit covers nine directly related obligations, not the entire baseline.
The authoritative register, trace and approval were retrieved from
e6665dec82f3da97c686650473e7506e2ca41f61 and parsed without changing any record. The
current terminology revision has status PENDING, signer null and signature
null. All nine requirement records are DRAFT, with NOT RUN evidence in both
the register and trace. The verification methods agree.

Source identities:
- `docs/requirements/5.0.0/requirements.csv`: `ca1cb795f040ca570d81c2a241ca0770ec75cb7a`
- `docs/requirements/5.0.0/trace.csv`: `2de7ab245fb60030bf156d7d7eb1c797afcaf5db`
- `docs/requirements/5.0.0/approval.json`: `caf64f6261756d0e332fe61703adc0c9655809bd`
- `docs/requirements/5.0.0/README.md`: `2f633bb46e5228bd8ceed03b6e11d1f61f384081`

| Requirement / verification ID | Review evidence (limited scope) | Remaining acceptance gap |
| --- | --- | --- |
| ZARC-INT-001 / V-ZARC-INT-001 | Provider characterization, single-contract and four-profile graph preview; 56 Node + 504 native evaluations per compiler in graph campaign. | Selected real peer/transport, published binding scope, normal/mismatch/loss/recovery cases and admitted network fixture where claimed. |
| ZARC-ADOPT-021 / V-ZARC-ADOPT-021 | Synthetic exact-digest provider identity, feature and role/direction constraints. | Independent existing peer/gateway, authorized mappings, selected protocol/version/addressing/role and applicable network fixtures; rights. |
| ZARC-SVC-001 / V-ZARC-SVC-001 | Native descriptor and governed replay review of identities, dependencies and states. | Reconcile every selected descriptor with authorized service catalog, access/resource budgets and mandatory readiness. |
| ZARC-SVC-011 / V-ZARC-SVC-011 | Native copy preview and governed-service 32-request replay; deadline, refusal, cancellation and cascades distinguished. | Approved transition table, actual native state effects, all allocated transitions, bounded completion; no silent state translation. |
| ZARC-SVC-028 / V-ZARC-SVC-028 | Studio isolated review import and explicit visibility limits; no actual authority grant. | Complete allocated object catalog, validity and access classification; authorized local view, browser and project verification. |
| ZARC-SVC-008 / V-ZARC-SVC-008 | Diagnostic projection and collector source committed; original OAIF diagnostic validator covered by standalone CI. | Complete actual ZARC producer/validator comparison; multi-service approved allocation, protected-data exclusion and explicit missing synchronization. |
| ZARC-CON-032 / V-ZARC-CON-032 | Diagnostic capture loss/clock source preservation implemented; portable clock ordering explicitly not established. | At least two actual selected endpoints, restart/loss/uncertainty, allocated control budgets and protected data constraints. |
| ZARC-RT-025 / V-ZARC-RT-025 | Native numeric fixture and exact-reference campaign source are present. The previously reported isolated execution count was not independently reproduced by this baseline audit; complete current-revision numeric execution remains NOT RUN. | Approved selected CPU/compiler configurations and floating context; full target evidence. |
| ZARC-RT-012 / V-ZARC-RT-012 | Memory review projection of supplied/host observations only; no target budget conclusion. | Approved G1-C-LAB linker map, flash and RAM budgets, reserved sections, stack/pool high water and separate 20% headroom calculations. |

The requirements README makes the current register authoritative and
explicitly separates historical evidence from this revision's acceptance.
Review-only host tests are not product acceptance or an authorization
basis. In particular SVC-028 is a visibility/authorization obligation,
not a lifecycle state-machine requirement, and RT-012 is a target
flash/RAM headroom obligation, not a generic memory-observation requirement.
This corrects overly broad shorthand associations in earlier review notes.
The existing controlled baseline, manifest, trace, signature state and
historical tags remain untouched. Independent qualification is NOT RUN.
