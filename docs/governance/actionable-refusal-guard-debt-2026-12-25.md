<!-- SPDX-License-Identifier: Apache-2.0 -->
# The guard-helper refusal debt surface: a second fall-only ceiling pair, carried here for the first time

Provenance: `DELEGATED_AGENT_ZARC_W8_ZARC_GOVREC_2026-12-25` (wave 8, lane `zarc.govrec`).

Date: 2026-12-25. Revision measured: `13d08877362038751c19d36312524d0fb9ac77a5`
(`git rev-parse HEAD` in the lane worktree; branch `fixw8/zarc.govrec`).
Recorded by: `DELEGATED_AGENT <delegated-agent@localhost>`.
Status: **non-normative dated observation**. It records no approval, review, sign-off or
certification, and it is not evidence that any file was semantically reviewed.

## 1. What this record is for

`tests/test_actionable_refusal_pattern.py` holds **two** fall-only ceiling pairs, not one. The
actionable-refusal debt carried by the campaign register covers only the raise-statement census
(307 reachable / 1,407 tree-wide). The second pair counts a population the raise-statement census
cannot see at all -- short refusal texts routed through a guard helper instead of a `raise` -- and
before this commit no tracked governance record named those two numbers.

`grep -rn -i 'guard_reachable\|GUARD_TREE\|guard ceiling' docs/` → 0 lines (before this commit).
`grep -o 'GUARD_[A-Z_]*' docs/governance/master-task-register.csv` → no output, i.e. no register row
names the guard ceilings either. The figures lived only inside the test module and its commit.

## 2. Measured at this revision

| quantity | value | command (run in this worktree at the tip above) |
| --- | --- | --- |
| reachable guard ceiling | 290 | `grep -n 'GUARD_REACHABLE_CEILING' tests/test_actionable_refusal_pattern.py` → `:47`, assertion at `:230` |
| tree-wide guard ceiling | 938 | `grep -n 'GUARD_TREE_CEILING' tests/test_actionable_refusal_pattern.py` → `:48`, assertion at `:233` |
| guard population actually measured now | 290 reachable / 938 tree-wide | `PYTHONPATH=src:tests python -B -c "import tests.test_actionable_refusal_pattern as t; print(t.guard_style_refusals())"` → `(290, 938)` |
| raise-statement figures | 307 reachable / 1,407 tree-wide | `python -B -c "import json;print(json.load(open('src/engineering/tooling/quality/raise-message-census.json',encoding='utf-8')))"` → `reachable_sources 225, recorded_ceiling 307, sources_scanned 552, unactionable_reachable 307, unactionable_tree 1407`; the tree figure re-derived live: `sum(len(t.counted(p)) for p in census.tracked_python('src/engineering'))` → `1407` |
| gate state at this tip | green, at the ceiling | `PYTHONPATH=src python -B -m unittest tests.test_actionable_refusal_pattern -v` → `Ran 14 tests in 20.553s / OK` |
| test blob | `01f8768bea32203de4038e1b520356ea9726d86e` | `git rev-parse HEAD:tests/test_actionable_refusal_pattern.py` |
| introducing commit | `816e9f3be` | `git log --oneline -S 'GUARD_TREE_CEILING = 938' --all -- tests/test_actionable_refusal_pattern.py` |

The measurements are host-local: this host runs CPython 3.14.10 while the workflows pin 3.12.16, so
the counts and the 14-test run are a host reading, not the CI figure. The counting rule is the
repository's own (`engineering.tooling.quality.raise_message_census` plus `scan_guard_style`), not a
substitute probe.

## 3. Why the surface matters (arithmetic, not rhetoric)

The measured counts equal both ceilings exactly, which is what a fall-only ratchet looks like when it
is full: `assertLessEqual(guard_reachable, 290)` and `assertLessEqual(guard_tree, 938)` pass with zero
headroom, so the very next short guard message fails the gate. The claim "adding a guard refusal is
free because the census only sees `raise`" is therefore false; the gate sees it, silently, at a
ceiling that no register row carried.

Combining the two independently-counted populations at this revision:

- reachable short-refusal debt: 307 raise-statement + 290 guard-routed = **597**, so the uncarried
  half is 94.5 % of the carried figure (the register's "roughly a doubling" is accurate here).
- tree-wide short-refusal debt: 1,407 + 938 = **2,345**, so the uncarried half is 66.7 % of the
  carried figure, not a doubling.

## 4. What this record does **not** claim

- It does not raise, widen or relax anything. `GUARD_REACHABLE_CEILING`/`GUARD_TREE_CEILING` are
  untouched by this lane; `tests/**` and `src/**` are outside this lane's ownership.
- It does not convert a single guard site. The debt is recorded, not paid down.
- It records no approval, reviewer, sign-off, run id or publication.
- The two populations are disjoint by construction (one is `raise` statements, the other is a
  two-argument guard call whose message is a constant of three words or fewer) but they were counted
  by two different extractors; no claim is made that a converted guard leaves the raise census
  unchanged beyond what `test_the_counter_is_live` and `test_the_converted_module_contributes_no_counted_message`
  already assert.

## 5. Open needs this record exposes

- `CROSS-LANE:` the census authority `src/engineering/tooling/quality/raise-message-census.json`
  (schema `zarc.raise-message-census/1`) carries only `unactionable_reachable` 307 and
  `unactionable_tree` 1407. The guard pair belongs in that JSON so one file is the census authority;
  that path is owned by the `zarc.dx` lane, not by this one.
- `CROSS-LANE:` a keyed register row for the guard surface (the raise census is carried under
  Z2::Z2-004 / PRD-204, which states neither 290 nor 938). Register re-keying is the lead's step.
- CI leg that runs this gate: `docs/verification/test-command-map.json` maps
  `tests/test_actionable_refusal_pattern.py` to
  `.github/scripts/full-python-campaign.sh (unittest-discover)` only -- 1 suite, `aggregate_only: 1`,
  `specialized: 0`. No specialized workflow leg names it (`grep -rn 'test_actionable' .github/workflows`
  → 0 lines).
