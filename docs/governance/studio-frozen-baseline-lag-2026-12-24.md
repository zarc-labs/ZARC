<!-- SPDX-License-Identifier: Apache-2.0 -->
# Frozen Studio baseline: recorded lag and re-anchor condition (2026-12-24)

- Record type: dated observation and disposition record. Moves no pin, changes no threshold, gates nothing.
- Provenance: `DELEGATED_AGENT_EXECUTED_2026-12-24`, transcribing actor `DELEGATED_AGENT`. No human acted as
  author, reviewer or approver of this record; no certification or acceptance is claimed.
- Finding keys: stable `X1::X1-019`; register id at authoring time `PRD-051` (numeric ids move on register
  consolidation; `PRD-051` also names an unrelated packaging row in an older id map, so the stable key governs).
- Trees measured: ZARC `main` = `pre-main` = `27994bcd6bfbc629b348055bcaeadd65d79fbc08`; ZARC-Studio `main` =
  `0ae7930308a437a42ac9bb1716f83c4b0bed94cb`.

## 1. What the pin record held before this change

`.github/zarc-studio-pin.json` carried `studio_commit = c738e7ca1e97a67ea90dc3f9d65e76531994be8d`,
`max_commits_behind_main = 50`, and one `frozen_baselines` entry
`verify-studio-journeys.yml:legacy-browser = 9ba97ed85997a7c002fce5f4be40e25dc737a5fb`, with the file's `"//"`
note saying frozen entries "hold deliberately fixed historical revisions whose content no longer exists on
Studio main; those workflows warn instead of failing on drift".

Measured against Studio `main` in a Studio checkout of this session:

```
$ git merge-base --is-ancestor c738e7ca1e97a67ea90dc3f9d65e76531994be8d 0ae79303   # -> 0 (reachable)
$ git rev-list --count c738e7ca1e97a67ea90dc3f9d65e76531994be8d..0ae79303          # -> 18   (inside budget 50)
$ git merge-base --is-ancestor 9ba97ed85997a7c002fce5f4be40e25dc737a5fb 0ae79303   # -> 0 (reachable)
$ git rev-list --count 9ba97ed85997a7c002fce5f4be40e25dc737a5fb..0ae79303          # -> 2780
```

So the live pin is inside its stated budget and the frozen baseline is 2780 commits behind, as the finding
states. The finding's premise that the frozen entry has *no stated reason* is only half right: the reason is
already written in two places — the file's `"//"` note above, and the enforcement itself, which treats a
frozen overshoot as a warning rather than an error:

```
$ sed -n '56,62p' .github/scripts/verify-studio-pin.sh
if (( lag > max_behind )); then
  if [[ "$severity" == error ]]; then
    printf '::error::Studio pin %s is %s commits behind main %s; refresh studio_commit in .github/zarc-studio-pin.json in this repository\n' "$commit" "$lag" "$head_sha"
    exit 1
  fi
  printf '::warning::Frozen Studio baseline %s is %s commits behind main %s; this is intentional for a pinned historical baseline - see frozen_baselines in .github/zarc-studio-pin.json\n' "$commit" "$lag" "$head_sha"
fi
```

What was genuinely missing was the second half of the acceptance: *what re-anchoring it on*. That is now
recorded per entry as `frozen_baseline_dispositions` in the same file.

## 2. What changed, and why it is safe to record it there

A sibling key `frozen_baseline_dispositions` was added to `.github/zarc-studio-pin.json` carrying, for the
one frozen entry: the exemption (with the script lines that implement it), the measured lag and command, the
re-anchor condition, and the re-anchor authority. `studio_commit`, `max_commits_behind_main` and
`frozen_baselines` are byte-for-byte unchanged.

The file is not parity-locked and not digest-locked, and the new key is inert:

- `docs/governance/automation-surface-pin-register.json` holds 50 pin keys, all under `.github/workflows/`
  (asserted programmatically: zero keys outside that prefix), and the string `zarc-studio-pin` occurs nowhere
  in it, so this file carries no content pin.
- The only reader of the pin document in Python is `.github/scripts/verify_studio_pin_green.py:365-367`,
  which returns `document["studio_commit"]`; `:61-62` states it "only audits the live `studio_commit`" and
  "never reads `frozen_baselines`".
- Workflow readers address fixed key paths: `["studio_commit"]`
  (`.github/workflows/verify-repository-inventory.yml:22`, `.github/workflows/verify-offline-review-gates.yml:369`,
  `.github/workflows/verify-studio-paired-native.yml:25`) and
  `["frozen_baselines"]["verify-studio-journeys.yml:legacy-browser"]` (`.github/workflows/verify-studio-journeys.yml:44`).
  No consumer enumerates the document's top-level keys and no test asserts its key set.

## 3. What this does not do

- `studio_commit` was not refreshed and the frozen `9ba97ed8` revision was **not** re-anchored: re-anchoring
  the frozen baseline changes the comparison basis of `.github/workflows/verify-studio-journeys.yml` and is an
  owner re-pin, not a record correction. `pre-main` was not touched.
- No lag budget was introduced for the frozen entry and `max_commits_behind_main` was not raised or lowered.
  Nothing that a gate reads became less strict; the record only states the condition under which the warning
  path at `verify-studio-pin.sh:61` stops being the intended state.
- Re-measure before quoting: the lag figures are relative to whichever commit is Studio `main` when you look.
