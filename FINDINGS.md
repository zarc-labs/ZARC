# QEMU native campaign CI legs — findings (branch `rel6-qemu`)

Worktree: C:\workspace\zonal-lab\rel6\zarc-qemu, HEAD = 206bc036 (= origin/main), clean.

## Baseline observations (already gathered)

1. `python -m unittest tests.simulation.test_qemu_native_campaign -v` at HEAD is
   `Ran 6 tests in 0.559s / OK`. So the four reported problems are NOT all live at HEAD:
   PR #1810 (commit a6512bed "Interop: align QEMU campaign fixtures with pinned Zephyr
   evidence") already landed and turned the module green.
2. PR #1810 did two things (see `git show a6512bed -- tests/simulation/test_qemu_native_campaign.py`):
   - fixture `zephyr_commit="b"*40` -> `zephyr_commit=ZEPHYR_COMMIT` (legitimate: this is what
     makes `test_capture_tamper_refused` reach the UART digest check),
   - expected regex `test_toolchain_drift_refused` CHANGED from `"Zephyr revision changed"`
     to `"invalid record identity or status"` (tests/simulation/test_qemu_native_campaign.py:119).
     That is exactly the forbidden class of change: the assertion was moved onto the shallower
     refusal that the fixture hits instead of making the intended deeper refusal reachable.

## Root cause (confirmed, with proof)

- `src/engineering/simulation/qemu_native_evidence.py:69-72` — `verify()` hard-pins
  `record["zephyr_commit"] == ZEPHYR_COMMIT` and raises
  `"invalid record identity or status"`.
- `src/engineering/simulation/qemu_native_campaign.py:48` calls `verify()` for every retained
  record, and only afterwards, at lines 50-52, does the cross-run comparison
  `require(zephyr == record["zephyr_commit"], "Zephyr revision changed between runs")`.
- Because `verify()` already forces every accepted record's `zephyr_commit` to the single module
  constant `ZEPHYR_COMMIT` (src/engineering/simulation/qemu_provider.py:22), every accepted
  record carries the same value, so campaign.py:52 is dead code: the drift refusal is
  unreachable by construction (a genuine production ordering bug), NOT a fixture-only defect.

## Plan

- Restore the original expected regex `"Zephyr revision changed"` in the drift test (undo the
  #1810 weakening, no other assertion touched).
- Fix the production ordering in `qemu_native_campaign.run`: perform the cross-run Zephyr
  identity comparison on the retained record before `verify()` can mask it, keeping every other
  refusal (`record == returned`, `verify`, board check, tool identity, observations) intact and
  still ahead of any results publication / campaign.json write.
- Mutation proof: perturb ONLY the `zephyr_commit` drift field and show
  `test_toolchain_drift_refused` goes red; likewise perturb the uart.txt capture bytes to show
  `test_capture_tamper_refused` goes red.

## Reproduction of the reported CI text (pre-#1810 fixture, run against current production)

`git show a6512bed^:tests/simulation/test_qemu_native_campaign.py > tests/simulation/test_qemu_native_campaign.py`
then `python -m unittest tests.simulation.test_qemu_native_campaign`:

```
ERROR: test_both_targets_repeated_and_evidence_retained ... ValueError: invalid record identity or status
ERROR: test_native_dispatch_failure_retains_first_run_without_report ... ValueError: invalid record identity or status
FAIL: test_capture_tamper_refused ... AssertionError: "UART digest mismatch" does not match "invalid record identity or status"
FAIL: test_toolchain_drift_refused ... AssertionError: "Zephyr revision changed" does not match "invalid record identity or status"
Ran 6 tests in 0.273s
FAILED (failures=2, errors=2)
```

This is the exact 2 failures + 2 errors reported from the hosted log, and it confirms the
diagnosis: the old fixture wrote `zephyr_commit="b" * 40`, which is not the pinned revision
`ZEPHYR_COMMIT = "413b789deb391d3a37d06b463288a5fe765ee57e"`
(src/engineering/simulation/qemu_provider.py:22), so the identity gate at
src/engineering/simulation/qemu_native_evidence.py:69-72 refused every record before any deeper
check ran. No backend/toolchain evidence was invented; the fixture only had to name the revision
the provider itself pins.

## Changes made

1. `src/engineering/simulation/qemu_native_campaign.py:47-55` (PRODUCTION, genuine ordering bug):
   the cross-run comparison `require(zephyr == record["zephyr_commit"], "Zephyr revision changed
   between runs")` was placed AFTER `verify(folder, ...)`. Because verify() pins
   `record["zephyr_commit"] == ZEPHYR_COMMIT` (qemu_native_evidence.py:70), every record that
   survives verify() carries the same constant, so that refusal was unreachable dead code and any
   real Zephyr drift was only ever reported as the generic "invalid record identity or status".
   The drift comparison now runs on the retained record immediately after the
   `record == returned` check and before `verify()`. Nothing is published or counted before
   verify() has accepted the record; `campaign.json` is still written only after all four runs
   verify (qemu_native_campaign.py:69-72). No acceptance path is added: both orderings refuse,
   the new one refuses earlier and with the specific, documented diagnostic
   ("...compare recorded tool identity within each target and Zephyr revision across targets",
   simulation/providers/qemu-native-campaign.md:5-7).
2. `tests/simulation/test_qemu_native_campaign.py:119`: restored the ORIGINAL expected regex
   `"Zephyr revision changed"`, undoing the weakening that PR #1810 introduced when it retargeted
   the assertion onto the shallower identity refusal. No assertion was relaxed, deleted, reordered
   or skipped; no tolerance widened; the capture-tamper assertion (`"UART digest mismatch"`,
   line 108) and every other assertion are untouched.

## Verification (verbatim final tallies)

`export PYTHONPATH="$PWD/src:$PWD"`, run from C:\workspace\zonal-lab\rel6\zarc-qemu

- `python -m unittest tests.simulation.test_qemu_native_campaign -v`
```
Ran 6 tests in 0.828s

OK
```
  (all six tests report `ok`; 0 failures, 0 errors, 0 skips)

## Mutation proof that the fix is not vacuous

Each experiment perturbs ONE thing, runs the module, then restores from a copy; exactly one
method goes red in each case.

A. Production guard neutralised only (`require(zephyr == record["zephyr_commit"], "Zephyr
   revision changed between runs")` -> `pass`):
```
FAIL: test_toolchain_drift_refused
AssertionError: "Zephyr revision changed" does not match "invalid record identity or status"
Ran 6 tests in 0.831s
FAILED (failures=1)
```
   So the drift test really depends on the campaign-level drift refusal firing.

B. Capture tamper removed only (uart.txt rewritten with its own untouched bytes instead of
   `b"not a capture"`):
```
FAIL: test_capture_tamper_refused
AssertionError: ValueError not raised
Ran 6 tests in 1.323s
FAILED (failures=1)
```
   So the capture test really depends on the tampered UART bytes; it does not pass by catching
   some unrelated earlier refusal.

C. Production ordering reverted only (`git show HEAD:...qemu_native_campaign.py`, test assertion
   kept as the restored `"Zephyr revision changed"`):
```
FAIL: test_toolchain_drift_refused
AssertionError: "Zephyr revision changed" does not match "invalid record identity or status"
Ran 6 tests in 1.024s
FAILED (failures=1)
```
   This is the proof that the fixture alone cannot reach the deeper check and that the ordering
   change in step 1 was required (as opposed to #1810's approach of moving the assertion onto
   the shallow message).

Both files were restored after A/B/C and the module re-ran `OK`.

## Refusals

- Did not weaken, skip or reorder any assertion, and did not broaden any `assertRaisesRegex`
  message. In particular I did NOT keep PR #1810's substitution of
  `"invalid record identity or status"` for `"Zephyr revision changed"`: that made the negative
  path assert the shallower refusal and left the intended check unreachable.
- Did not fabricate a Zephyr revision or UART digest to satisfy the deeper check; the fixture uses
  the pinned constant exported by the provider module.
- Did not touch the 2 unrelated pre-existing issues outside this file; see below.

## Out-of-scope observation

`python -m unittest discover -s tests/simulation -t . -v` while the worktree was DIRTY reported
`Ran 1048 tests in 110.557s / FAILED (failures=1, errors=7, skipped=96)`. Six of those are
`require(not command(["git","status","--porcelain","--untracked-files=no"], source), "tracked
source is not clean")` (src/engineering/simulation/lockstep_native_campaign.py:44) triggered by my
own uncommitted diff, i.e. an artefact of running before committing; the tally after committing is
recorded in the addendum below.

### Addendum — suite tally on the clean committed tree (HEAD 9acb9d85)

After committing, with `git status --porcelain` empty:

- `python -m unittest tests.simulation.test_qemu_native_campaign` ->
```
Ran 6 tests in 0.120s

OK
```
- `python -m unittest discover -s tests/simulation -t .` ->
```
Ran 1048 tests in 84.866s
FAILED (failures=1, errors=7, skipped=96)
```

The tally is unchanged from the dirty-tree run, so my diff is not implicated, and none of the 8
remaining tests import `engineering.simulation.qemu_native_campaign`
(`grep -l qemu_native_campaign tests/simulation/test_{distributed,portable}_topology_build.py
tests/simulation/test_reference_{host_campaign,live_scene,studio,twin}.py
tests/simulation/test_staged_migration_native.py` -> no matches). They are the
"actual native compilation" legs failing on this Windows host for want of a C toolchain /
compiled fixture, i.e. backend unavailability, and are out of scope here:
```
ERROR: test_actual_per_ecu_native_host (test_distributed_topology_build)  required regular artifact missing
ERROR: test_actual_portable_core_build (test_portable_topology_build)     required regular artifact missing
ERROR: test_compiled_host_roles_match_reference (test_reference_host_campaign)  FileNotFoundError: ...\zarc-host-*\fixture
ERROR: test_verified_recording_and_separate_read_routes (test_reference_live_scene) FileNotFoundError: ...\zarc-host-*\fixture
ERROR: test_actual_compiled_run (test_reference_studio)
ERROR: setUpClass (test_reference_twin)  FileNotFoundError: ...\zarc-host-*\fixture
ERROR: test_native_replacement_and_fallback (test_staged_migration_native) FileNotFoundError: ...\zarc-staged-native-*\receiver
FAIL: test_live_compiled_observation_before_final_match (test_reference_studio) AssertionError: False is not true
```
Converting these to skips/passes would violate "never convert backend unavailability to success",
so they were left untouched.
