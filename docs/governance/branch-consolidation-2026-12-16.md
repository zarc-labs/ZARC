# Branch consolidation — 2026-12-16

The original product main revision is `71554e77d64122f5c492c827a23f1ec5e6803aa9`. All open product PRs observed in the consolidation had been merged. The following preserves the exact branch tips and distinguishes active work from historical snapshots. It does not assert release, hardware, runtime, or licensing acceptance.

- The four temporary verification workflow branches are preserved through merge-parent ancestry without activating their obsolete workflows.
- The superseded claim branch records a claim in a different register format. The canonical live task-register already has this task in IN REVIEW with evidence; do not overwrite that row or activate the one-time claim workflow.
- The live task-register branch remains the authoritative coordination branch and must remain live. Main's existing register is a historical/product-tree representation, not a replacement for the live register. See [live instructions](https://github.com/zarc-labs/ZARC/blob/task-register/docs/governance/master-task-register.md).
- The licensing candidate remains an active unmerged branch. Full tree comparison found 1,483 changed paths (1,478 clean file-level changes and five overlapping changes). The candidate includes broad SPDX and REUSE changes and a branch-specific drift report. Existing licensing policy requires artifact-level authority/provenance and distribution verification; those checks have not been independently completed here. Do not mark the candidate merged or delete it. Retain the exact source for a separately reviewed migration. The branch base is f2fdb1697c9c66fadb3218de92f05d16ae4dc545.
- No full test suite was executed in this session. No tags or historical commits were rewritten.

| Original branch | Exact head | Disposition |
|---|---|---|
| `archive/pr-1329-before-rebase-65d5c6f` | `65d5c6f3c2c4d739b48c7d62cc52ba9549831239` | Already contained in main history |
| `governance/claim-zl-zr-aud-zr-20261216-06` | `402c2ed85013fe8c04835efd5891ad5ef78bb447` | Historical revision preserved in ancestry; not installed |
| `licensing/first-party-apache-headers` | `624807e3570e554718e9f6228bb19410779ea1cb` | Active, pending scoped licensing reconciliation |
| `ops/verify-consolidated-ci-repair-20261215` | `5c80af02210505a5b79ccb7dcfc980f4d558bf6f` | Historical revision preserved in ancestry; not installed |
| `ops/verify-master-register-1329-67e48d1` | `9e9d2f1e306e62584c50f489319fb98d02b030a2` | Historical revision preserved in ancestry; not installed |
| `ops/verify-memory-image-coverage-20261215` | `d996be647b999d59f29adc055562bd3bf0b7ce15` | Historical revision preserved in ancestry; not installed |
| `ops/verify-memory-startup-capacity-20261215` | `c66c0a5019dbb4b5ebb3daa1d90f087b5566549a` | Historical revision preserved in ancestry; not installed |
| `register/claim-zl-zr-aud-zr-20261216-06-0134` | `7c283e8e7b46e373efeba1317cdce1599eb5c301` | Already contained in main history |
| `register/claim-zl-zr-aud-zr-20261216-06-20261216t0133` | `e32fee959601197a139e78fbd90d65972f049f5b` | Already contained in main history |
| `task-register` | `ac4078dafac35a18a2260e8092fff36547578aa1` | Active, retained |
