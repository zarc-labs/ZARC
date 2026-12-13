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
