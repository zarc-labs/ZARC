# ZARC-RT-019 — candidate runnable context reconciliation

The host engineering function reconciles one build-bound approved context list with startup and steady-state observations and an exact build memory report. It rejects duplicate or malformed identities, missing or unexpected contexts, owner/kind/stack allocation mismatches, omitted or additional stack reservations and inconsistent totals. Context IDs are normalized by the selected native collector; independent stack-owning contexts have positive reservations, whereas a callback or interrupt may use separately allocated stack. The kernel and ISR reserves exclude per-context stacks to avoid double counting. The input reports must come from the actual admitted build and authorized observers. This function does not collect native contexts, establish observation completeness or verify approval authenticity. Those obligations, physical evidence and acceptance remain open. No frozen requirement files are modified.


## Independently pinned retained context records

For callers retaining reviewed input snapshots, `reconcile_pinned_contexts`
requires four independently selected canonical JSON SHA-256 values under the
keys `approved`, `startup`, `steady` and `memory`, in addition to the existing
build identity. It reuses the bounded reconciliation and refuses any input
whose digest differs. The returned `zarc.pinned-runtime-context-reconciliation/1`
record includes the matched input identities and unchanged reconciliation,
with its own canonical record digest. A structurally refused reconciliation
is never promoted by a digest match. Supply stable caller-owned snapshots;
this does not establish collector completeness, approval authenticity,
physical execution or acceptance.

Run `PYTHONPATH=src:. python -m unittest tests.platform.test_runtime_contexts -v`.


The retained-file command is `PYTHONPATH=src python -m engineering.platform.runtime_contexts`.
Supply `--build-sha256`, the four paths `--approved`, `--startup`, `--steady`,
`--memory`, and their corresponding `--<name>-sha256` canonical JSON
digests (not hashes of the file formatting). Each local JSON input is limited
to 4 MiB, must be a regular non-symlink file and must not contain duplicate
object fields. Use stable local files. The command emits one JSON report on
stdout with exit 0 for MATCH or 1 for REFUSED reconciliation. Invalid input
or an identity mismatch yields exit 2, a diagnostic on stderr and no report.
These exit codes indicate evidence consistency only, not product acceptance.


## Runnable allocation integration

`engineering.platform.runnable_allocations.reconcile_runnable_manifest`
derives the approved RT-019 context projection directly from the validated
runnable allocation manifest. The caller provides independent canonical JSON
SHA-256 pins for the entire manifest, startup, steady and memory documents.
The full manifest pin covers timing, priorities and resource allocations even
when they are not included in the context projection. The existing pinned
context reconciliation supplies the nested review and preserves mismatches.
A matching report does not establish approval authenticity, native collection
completeness or physical acceptance. Supply stable snapshots.
Run `PYTHONPATH=src:. python -m unittest tests.platform.test_runnable_allocations tests.platform.test_runtime_contexts -v`.
