<!-- SPDX-License-Identifier: Apache-2.0 -->
# Review-register re-publish churn — measured cost, accepted with reason (2026-12-24)

- Record type: dated observation record, not a gate input and not an approval.
- Provenance: `DELEGATED_AGENT_EXECUTED_2026-12-24`, transcribing actor `DELEGATED_AGENT`. No human
  acted as author, reviewer or approver of this record. No certification or acceptance is claimed.
- Finding keys: stable `Z4::Z4-016`; register id at authoring time `PRD-080` (numeric ids move when the
  register is consolidated; the stable key is the durable one).
- Tree this record was measured against: ZARC `main` = `pre-main` = `27994bcd6bfbc629b348055bcaeadd65d79fbc08`.
  Every figure below was produced by the commands quoted in this file, in that tree.

## 1. What was measured

The tip commit is itself a register-only re-publish. `git show --numstat HEAD` at that tree:

```
27994bcd6bfbc629b348055bcaeadd65d79fbc08
chore(governance): re-publish the every-file review register over this tree
Thu Dec 24 17:31:04 2026 +0100

1	1	docs/governance/audit-snapshots/2026-12-18-exact-revision-review-register.json
```

Churn over the last 40 commits on `main`, two independent ways:

```
$ git log --format=%s -40 | grep -ci "review register"
12
$ git log --format=%s -40 | wc -l
40
```

and, without relying on commit subjects, by counting commits whose entire diff is the register file:

```
for c in $(git log --format=%H -40); do
  files=$(git show --numstat --format="" $c | wc -l)
  reg=$(git show --numstat --format="" $c | grep -c "exact-revision-review-register.json")
  [ "$files" = 1 ] && [ "$reg" = 1 ] && echo "$c"
done | wc -l          # -> 12
```

Both methods give **12 of the last 40 commits (30 %)**. Wider window, same subject method, as a control
that the 40-window is not an artefact of a quiet stretch: `git log --format=%s -100 | grep -ci "review register"`
→ **25 of the last 100 (25 %)**.

The register is tree-bound, as expected: a read of
`docs/governance/audit-snapshots/2026-12-18-exact-revision-review-register.json` gives
`revision_binding = "TREE"` and `summary = {tracked: 2992, content_accessed: 2, metadata_only: 2990,
semantic_review_complete: false, approval: "PENDING"}`.

## 2. The mechanism that already exists, and what it does not remove

`docs/governance/expert-review-remediation-2026-12-19.md:225-242` records the correction that ended the
earlier rule, including its own measurement of the same shape at `dd5561e5`: "24 of the last 60 non-merge
commits on `main` changed only `docs/governance/audit-snapshots/2026-12-18-exact-revision-review-register.json`".
`.github/workflows/verify-architecture.yml:56-59` states the same thing and declines to gate on it:

> because `review_register.py` gained a TREE revision binding so one commit can carry a change and its
> register instead of the register needing a final commit. The count above is a dated observation, not a
> gate input; nothing here asserts it.

So a single commit *can* carry a change and its register. The churn survives anyway because of the two
limits that record kept, both of which bind a wave rather than a commit: a new tracked path returns
`TRACKED_PATH_WITHOUT_ROW` until the register is re-published, and the register's rows are computed from
the whole tree, so a re-publish taken mid-wave describes that mid-wave tree and not the tree the wave
finally lands. A wave therefore ends with one re-publish that describes exactly the tree it lands in. The
12 subjects above show that convention being followed, e.g. "republish the review register as this wave's
last change" (`40ff458f7`, `bf3e8ed31`, `34de5535b`).

## 3. Disposition

The churn is **accepted as a cost of the register's honesty property**, for this band and until a written
owner decision changes the generator:

- Accepted: one register-only commit per landed wave (measured 12/40 at `27994bcd6`, 25/100).
- Reason: the register attests the per-file review state of the exact tree that carries it. A register
  that describes a different tree than the one published is worse than an extra commit; the alternative —
  folding every wave's register into its change commits — requires generator behaviour (`review_register`
  commit folding) that is owner-gated, not a documentation edit.
- Not changed by this record: no generator behaviour, no predicate, no threshold, no gate input.
  `.github/workflows/**` was not edited. `verify-architecture.yml` was not edited. The register itself was
  not hand-edited and remains generator-owned bookkeeping (`REGEN` at integration).
- Not claimed: that the churn rate is acceptable as a trend, that the register's review coverage is
  adequate (`content_accessed 2` of `tracked 2992`, `semantic_review_complete false`, `approval PENDING`
  are reported above unchanged), or that any CI verdict follows from this note.

Re-measure before quoting this section anywhere else; these are tip-relative counts and they decay as
`main` moves.
