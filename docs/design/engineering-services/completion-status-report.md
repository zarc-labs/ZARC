# ZARC Main Integration - Completion Status Report

**Historical snapshot.** The figures below were reconciled at main `00476201`
during PR #693 and describe that tree only. They are *not* current: the
candidate-link register now covers all 426 obligations instead of the 347 mapped
when this snapshot was taken, and the totals move with every register change. For
figures computed from the register as it stands, see [requirements gap analysis](../../verification/requirements-gap-analysis.md)
(`python -m engineering evidence gap-analysis --check` fails when that file is stale).

Snapshot of main 00476201981d095080c562a1be27e8d463a020fe, reconciled during PR #693 integration.

| Measure | Recorded status at `00476201` (historical) |
| --- | --- |
| Controlled obligations | 426 (380 requirements + 46 clauses) |
| Explicit candidate mappings | 347 |
| Unmapped obligations | 79 |
| Product acceptance | NOT RUN |
| Exact-revision CI | Not verified by this reconciliation |
| Independent verification | Not established by this reconciliation |
| Physical validation | Not established by this reconciliation |

The newer main candidate mappings, assessment records, historical reconciliation and trace regression remain authoritative. The PR's gap documents are retained as planning inputs rather than implementation or test evidence. The original PR's zero-stale and 100% implementation claims were not supported by its row-level records; no acceptance or assessment freshness has been promoted. Test counts from the original PR are not independently validated and are omitted from this status summary.

See the [gap analysis](unmapped-obligations-gap-analysis.json) and [closure plan](unmapped-obligations-closure-plan.md). Further software work and external evidence must be decided per obligation.

The historical assessment reconciliation remains unchanged until its rows, pins and summaries can be re-evaluated consistently. Exact-revision CI, independent review and physical qualification require separately recorded evidence.
