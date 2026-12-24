# Engineering Platform Alpha — controlled implementation worklists

Architecture 3.0.0-draft.1 remains a draft. The active 3.0.0 requirements revision is pending approval.
Run the independent review generator first, then:

```sh
python -m engineering pipeline generate-implementation-register --out build/alpha-register
```

The generated JSON and CSV include all 382 requirements and 46 clauses,
30 component worklists and 28 ICD worklists. Candidate links identify selected H0, engineering services, native runtime and virtual scenario implementations.
They do not assign a PASS, calculate a misleading implementation percentage,
or inherit clause closure from parent requirements. All unassessed rows
remain visible. The exact acceptance text and allocation are carried forward
unchanged. Accountable engineering review must evaluate source, tests and
actual evidence against each row; a link alone is not a review.

The [work package register](work-packages.md) records dependency order and
exit criteria. The [core design increment](native-core.md) and
[engineering services design](engineering-control.md) are
candidate design inputs, not approved interface specifications. The generator does not treat a design or implementation link as verified until actual review and evidence are recorded.

## Candidate implementation links

The [candidate implementation links](candidate-implementation-links.json) identify specific partial functions and tests outside the original H0 scope, including native core, configuration, policy, signed update and simulation. The implementation register validates tracked source, design, test and workflow references. A link is not a full requirement assessment; each link records its remaining obligations. Do not infer clause completion from parent links or treat a workflow reference as an executed result. Issue #378 tracks the outstanding complete assessment and revision-bound test trace.

## Runtime header surface status

Every header under `src/runtime/core/include/zarc/` resolves to exactly one
surface status: derived from consumption when something includes it, or declared
in a machine-readable `ZARC-SURFACE:` marker when nothing does. The check is:

```sh
python -m engineering verification header-status-surface
```

`consumed` means a tracked C or C++ source includes the header. `candidate`
means nothing includes it yet and it is held deliberately, with the remaining
obligation recorded in [candidate implementation links](candidate-implementation-links.json)
under the requirement ids the marker cites. `retired` means nothing includes it
and no candidate link retains it, so it waits only on removal. A header with no
consumers and no marker is a failure: silence is no longer a status. Safety-adjacent
headers must carry a marker even when consumed, so a supervision interface
cannot leave the record by quietly acquiring an includer. Because a marker
records agreement with the tree rather than intent, a `candidate` header that
later gains a consumer is reported so the designation is updated, and a header
claiming `consumed` with no consumer is reported too.

| Header | Status | Cited |
| --- | --- | --- |
| `zephyr_dma_boundary.h` | candidate | ZARC-RT-023 |
| `zephyr_pm_guard.h` | candidate | ZARC-RT-021 |
| `zephyr_progress_watchdog.h` | candidate | ZARC-RT-016 |
| `zephyr_smp_channel.h` | candidate | ZARC-RT-022 |
| `zephyr_timing_marker.h` | candidate | ZARC-RT-010, ZARC-RT-022 |
| `zephyr_trigger_capture.h` | candidate | ZARC-RT-024 |
| `zephyr_health.h` | consumed | ZARC-RT-015, ZARC-RT-034 |

These are the six safety-adjacent supervision headers named by audit finding
ARCH-REV-000003, plus `zephyr_health.h`. None of the seven is in the installed
native SDK header set, so none is delivered SDK surface. `zephyr_health.h` is
consumed by the `rt-015` Zephyr ztest application, which exercises its report and
independent supervisor, and by `zephyr_indicator_probes.h` and
`zephyr_progress_watchdog.h`. That application is gated to
`native_sim/native/64`, so the designation records a source consumer, not an
executed target verdict; ZARC-RT-034 keeps the approved physical response bound
open.

The designations were not changed to removal because each header is named in
`source_paths` of a candidate link, and `generate_implementation_register`
refuses to run when a candidate source path is not tracked. Five of the six also
carry per-symbol `native_source_anchors` pinning their definition text; the
timing marker is held as a whole file only. Deleting one would therefore break a
recorded requirement obligation rather than clean up dead code. A genuine
retirement goes through an entry in the
[architecture decision records](../../architecture/adr/) plus
`CHANGELOG.md`, and the marker must be changed to `retired` first.

This section records which headers are wired, not whether supervision works.
Consumption is counted as direct inclusion, so a header pulled in only by another
candidate header still reads as consumed; proving reachability from a compiled
translation unit belongs to the native build graph, not this check. No
Zephyr-capable build, Renode or QEMU run was available where the designation was
made, so no target behaviour of these wrappers is demonstrated here.

## Development authorization

Development authorization and review decisions are governed by the [architecture review record](../../architecture/review-record.md) and [coordination issue](https://github.com/zarc-labs/ZARC/issues/406). Development authorization does not constitute a completed or independently verified ICD, design worklist, implementation or product acceptance verdict. All requirement-specific verification and change-control obligations remain in force.

## Reading the assessment records: pin keys are revision-bound identities

[`implementation-assessments.json`](implementation-assessments.json) carries one
`reviewed_files` map per record, keyed by a repository path and valued by a content
digest. **Those keys are historical identities pinned to the record's own
`reviewed_base`, not live paths in this checkout.** Measured at this revision: 883
distinct keys across the 428 records, of which 10 resolve to nothing in the working
tree — `docs/architecture/5.0.0/**` and `docs/requirements/5.0.0/**`, namespaces that
existed at the pinned bases and were folded into the versioned layout later. 227 of the
428 records mention `5.0.0` at all, so a consumer that resolves keys against `HEAD`
will silently drop most of the evidence base.

Consequences for a reader or portal consumer:

- Resolve a key at the record's `reviewed_base`, not at `HEAD`. That is exactly what
  [`.github/workflows/verify-assessment-pins.yml`](../../../.github/workflows/verify-assessment-pins.yml)
  does, and it is why a green run there means "the pin reproduces from the bytes
  committed at the revision the record claims", never "this path exists today".
- `implementation-assessment-pin-drift.json` enumerates the permitted difference
  between those pinned bytes and the current tree. A key whose target moved is
  reconciled through that ledger, not by editing the assessment.
- **Do not "correct" a historical key to a current path.** Rewriting `docs/requirements/5.0.0/clauses.csv`
  to the path that exists today would claim the digest was computed over bytes it never
  saw, which is the failure mode the whole revision-bound design prevents.
- A green pin gate is not a verdict: no test, qualification or acceptance result is
  derived from it. The record's `disposition` and the reviewer's own evidence carry that.
