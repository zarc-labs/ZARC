# Technical implementation assessment

The existing implementation register and unit execution reconciler are the source
of the generated assessment. The controlled assessment records are in
`implementation-assessments.json`. Each record identifies the exact requirement
and acceptance text, candidate link, reviewed file identities, reviewed base,
technical disposition, finding and review method. Technical review records describe their inspected scope and limitations; they are not independent approvals or complete requirement acceptance. Each record also declares the digest algorithm behind its reviewed file identities, below.

Run from a clean checkout after the existing unit execution command:

```sh
python -m engineering.tooling.pipeline.assess_implementation --execution build/coverage/test-execution.json --out build/coverage/implementation-assessment
```

### Evidence pin identity and the freshness gate

Each record's `reviewed_files` field maps a path to the digest of the bytes that were
actually inspected. `pin_algorithm` states which digest function produced the value, so
the claim is checkable rather than merely plausible:

| `pin_algorithm` | Hex length | Meaning |
| --- | --- | --- |
| `git-blob-sha1` | 40 | Git blob SHA-1 of the bytes committed at `reviewed_base`. |
| `sha256-blob-bytes` | 64 | SHA-256 of the bytes committed at `reviewed_base`; not a Git object ID. |

A record declares exactly one algorithm and every pin in its `reviewed_files` field uses
it. A declared algorithm that contradicts the recorded lengths, or an unknown one, is
refused outright. A record with no declaration at all is kept stale through
`HISTORICAL_IDENTITY_FORMAT_REQUIRES_REVIEW`: that reason code is retained deliberately,
because an identity format that cannot be established proves nothing, and the honest
remedy is a new review record rather than a re-hashed pin.

`engineering.tooling.pipeline.verify_assessment_pins` is the gate. It runs on every main
push and every pull request as [verify-assessment-pins.yml](../../../.github/workflows/verify-assessment-pins.yml),
and refuses: a pin that does not reproduce from the bytes committed at its own declared
`reviewed_base`, a path absent at that base, a base that does not name a commit, and an
undeclared, unknown or contradictory algorithm. The same tool maintains
[implementation-assessment-pin-drift.json](implementation-assessment-pin-drift.json),
which enumerates the pins whose recorded bytes differ from the checkout under review
(at the `88b4c24d` baseline: 1313 changed and 64 retired paths across 422 of 426 records).
Any movement in that inventory fails the gate until the ledger is explicitly regenerated
with `--refresh-ledger` from a clean checkout, so a bulk pin refresh cannot quietly make
the gate green. The ledger holds only recomputable drift facts and deliberately no commit
ID, so an unrelated commit does not stale it and the refresh is byte-stable for a tree
that has not moved.

**A pin records which bytes were reviewed. It is not a re-test, a re-qualification or a
re-verification of any behaviour, and the gate executes nothing.** Retiring a stale pin
means writing a new record that names the revision actually re-inspected and the digests
of the bytes that review read; the gate never rewrites a pin or a `reviewed_base` on a
reviewer's behalf. One record is stated as not validating instead of being re-pointed:
`ZARC-SUP-016` pins `LICENSE` with the SHA-256 of CRLF working-copy bytes, which matches
no committed revision of that file in this repository, so its `pin_validation` block
records the mismatch together with the identity genuinely present at the base rather than
minting a digest that nobody computed. Historical `tools/...` pins are likewise left
pointing at the revision where they were read; those paths are counted as retired in the
drift ledger instead of being silently re-aimed at their current `src/...` locations.

The report contains 426 rows, explicit review status, exact-revision unit
outcomes, design/source/test references and next actions. Unreviewed and
stale records remain open. A changed requirement, acceptance criterion,
candidate link, allocation (including scope, gate, component, interfaces, ADRs and verification strategy) or reviewed file identity invalidates the affected review. Schema version 2 records the allocation snapshot separately from the original source review base. The report also checks all secondary interface-catalog anchors against their recorded reasons; unreviewed drift fails generation.
The optional `--require-complete` flag fails when reviews remain pending; it
does not establish product acceptance. The development workflow generates
the report without this flag during the staged assessment.

Generated files include the technical assessment JSON, traceability CSV,
open acceptance worklist, 30 component design worklists, 28 interface design
worklists and a summary report. These worklists are not completed detailed
designs or approved ICDs. Each requires actual engineering decisions, review
and relevant verification. No parent assessment is inherited by a clause.
The independent and physical evidence gates remain unchanged.

The normal verification workflow also generates `build/coverage/implementation-register/bidirectional-trace.json`. The index maps controlled needs, requirements, independently scoped clauses, architecture allocations, candidate designs, source and test paths, test selectors and reserved verification identifiers in both directions. Missing candidate links and selectors remain explicit; test execution and acceptance are not inferred from links. This complements rather than replaces the technical assessment and exact-revision execution reports.

The register also derives `deep-obligation-trace.json` for every controlled
requirement and clause. It binds architecture capability/subsystem,
disposition, evidence plan, exact tracked artifact blobs, technical review
state and explicit open-point codes to the current source revision. Reverse
indexes support change impact by artifact, ADR, capability, subsystem,
scope, parent context and gap. Clause PLAN- identifiers are derived
engineering work items, not additions to the frozen verification register.
They never inherit parent test execution or acceptance. The existing
unit selectors are reconciled by the unit execution report independently
of native workflow anchors. The normal verification workflow joins exact-revision unit outcomes via the
existing completion reconciler. Native workflow execution is still separate.
The register-only workflow explicitly reports execution not joined. Neither
authorizes acceptance. Open points remain visible until actually resolved.


### Candidate link preflight

If retired or missing tracked paths prevent strict implementation-register
generation, use the existing source-discovery module's raw preflight mode:

```sh
python -m engineering.tooling.pipeline.source_discovery_inventory --candidate-preflight --out build/coverage/candidate-preflight.json
```

The report is pinned to the clean checkout's Git revision. It lists missing
design, source, test and workflow paths by obligation, counts missing workflow
test references, and reverses the explicit source links for tracked native
runtime files. The command writes the report and exits nonzero when any path
is missing. It does not repair or replace the controlled register, validate
workflow jobs or selectors, claim execution, or determine semantic coverage.
Use a new output path on each run. Historical workflow references must be
reconciled individually with actual current job and test anchors; do not
substitute a generic smoke workflow or infer acceptance.

Initial scoped review at `6520250c502c29108e3da129ab7cd31c01b787a6`:
all 426 candidate records name absent primary workflow paths; 140 workflow
test references also name absent workflows. The source and test reference to
`simulation/providers/verify_vss.py` in ZARC-ADOPT-019 is absent.
The following candidate native links require review and current execution
anchors before updating the canonical records:

| Obligation | Existing native behavior | Remaining work |
| --- | --- | --- |
| ZARC-NET-010 | `redundant_observation.c` and `test_redundant_loopback.c`: two local paths, duplicate suppression, loss and restoration | Approved path contract and physical peer evidence |
| ZARC-SYS-015 | `replica_observation.c` and `test_redundant_replica.c`: grant, deadline and agreement | Actual single-owner failover and synchronization |
| ZARC-CON-029 | `native_e2e.c`: bounded framing, checksum, epoch and sequence | Approved profile, native test mapping, residual-error analysis |
| ZARC-SVC-015, ZARC-SVC-025, ZARC-SVC-026 | `diagnostic_event.h`: qualification, storage conditions, history and availability | Admitted policies, actual caller and persistence verification |
| ZARC-SVC-016 | `diagnostic_session.h`: selected bounded local read-only session | Complete applicable protocol integration and independent peer |

The C++ execution interface and optional native trust provider also require
reverse trace review. None of these observations changes controlled acceptance.


### Current versus retired verification anchors

The canonical candidate register retains former workflow paths in
`retired_workflow` and former selectors in `retired_workflow_test_refs`.
A null current `workflow` explicitly means current workflow assignment is
open. Historical paths and selectors are not joined to current execution.
The original retired source/test paths are retained for discovery rather
than presented as tracked current files.

This migration retains 426 original primary workflow references and
140 former workflow selectors. 44 obligations have a current primary
workflow after scoped host-anchor reconciliation; 382
remain open. 78 current native workflow selectors are source anchors,
not execution results. Old native-target selectors are not relabeled host
tests. The selected E2E test and local read-only diagnostic session are
added to existing smoke and SDK test execution respectively. All controlled
assessments with changed candidate links require explicit re-review; prior
pins and acceptance are not rewritten. The preflight exits nonzero while
current workflow assignments remain open.

### Native reconciliation increment after PR 770

The six portfolio outcomes now have scoped native implementation links to
`portfolio_evidence.h` or `portfolio_lifecycle.h` and invoked portable host
fixtures. The evidence helpers do not establish supplier measurements,
physical behavior, actual deployment or independent approval. The existing
C/C++ host logical execution implementation is linked to ZARC-ENG-013. The
optional OpenSSL verification provider is linked to the supported subset of
ZARC-ASR-014; two-provider migration remains open. The native-review workflow
now executes the optional trust-provider regression separately from the
default SDK build and runs selected host contract suites. These host suites
are not production native implementations. Exact current test anchors are
recorded separately from retired ones. 74 obligations have current workflow
references at this increment; 352 remain explicitly open.
Assessment identities are intentionally not promoted. Review changed
candidate links against the controlled acceptance criteria before any verdict.

### Existing smoke workflow reconciliation

A further 16 obligations link to tests in modules already scheduled by
the smoke job, with 62 exact current source selectors. No new test execution
is inferred; the linked job is a candidate verification path. Total current
workflow references: 90 of 426; 336 remain open.


### Exact unit selector execution and initial function-level trace

The candidate-units job executes deduplicated explicitly linked Python
unit selectors and retains exact-checkout outcomes using the existing
record_unit_execution report schema. 261 formerly open obligations now
have a scheduled workflow, not an execution verdict. 351 of 426
obligations have current workflow assignments; 75 remain open.
The first 20 explicit native definition anchors cover 8
obligations. They are validated against the tracked candidate source paths
and exposed in the forward and reverse trace. These narrow source anchors
do not establish build inclusion, reachability, semantic completion, or
acceptance. Native implementation and hardware/independent evidence remain
separate. No historical assessment pins are silently refreshed.


Initial linked-only execution discovered and ran 830 explicit tests:
813 completed without an error or skip, five errored, and 12 skipped.
The first run also exposed a tooling-catalog mismatch that has been
corrected. The standalone verifier fixture now references its current
source path. CI selects the existing pinned verification Protobuf and
platform dependency files, plus the exact CPU PyTorch version already
required by the inference fixture; retain install reports. Transitive
platform/inference dependencies are not fully hash-locked and no
production dependency admission is claimed. Retired workflow fixtures,
missing target tools, or missing external verification prerequisites
must remain explicit nonpassing evidence until reconciled.

### Linked-unit prerequisite reconciliation

The second linked run executed 830 selectors without test errors; six
were skipped, leaving the strict development evidence gate failing.
The SDK pair preflight that the synchronized workflow used to embed is a standalone
script, exercised against synthetic filesystem fixtures without claiming synchronized
target execution. That workflow was withdrawn at `ef59a7b5` and has since been
restored, so the fixture regression runs again as part of its first job. The candidate
unit job provisions Clang/LLD and Poppler for existing target-image and
publication tests, retaining installed direct package versions.
No skipped case is converted into a pass.

### Post-PR 773 native reconciliation

The merged portable real-time allocation, measurement and accelerator helpers
now have requirement-scoped definition anchors and exact host test selectors.
The portfolio helpers and optional trust implementation also have definition
anchors. The portable headers are included in the existing selected C SDK
install list; Zephyr-specific adapters are not advertised by that SDK.
The existing RT-001 dependency-audit fixture is scheduled in native-review.
4 additional obligations now have scoped workflow assignments (355/426).
40 additional function anchors were recorded. Host fixture and source
coverage do not establish target enforcement or full acceptance. The actual
Zephyr builds, driver bindings, physical timing and independent approvals
remain open; reviewed assessment pins are not rewritten.


### Native simulator verification recovery

The native-review workflow restores the existing Zephyr native_sim runtime
fixture suite using the current shared provisioning scripts and the previously
selected Zephyr v4.2.0 source identity. The job retains revision, compiler,
workspace, configuration and Twister artifacts; this is host simulation, not
physical target qualification. 12 selected native test anchors are bound to
that job; 56 further explicit definition anchors cover newly merged native
adapters and selected existing interfaces. Optional zbus, PM, SMP, DMA, trigger,
watchdog and host-outbox functions with no current target fixture are not
promoted to executed evidence. 356 of 426 obligations now have current
workflow assignments and 70 remain open. No acceptance or historical
assessment pins are changed.

### Restored isolated binding and host-outage verification links

The restored native binding and synchronized simulation workflows now carry
three previously unassigned candidate obligations: ZARC-CON-010,
ZARC-RT-004 and ZARC-SYS-001. Six exact source selectors were checked against
the actual job and its invoked Robot or Twister fixture. The historical
references remain retained. The CAN FD fixture verifies readiness, bounded
send/receive and selected isolated request/reply behavior; it does not prove
full provider lifecycle or independent conformance. The native-app fixture
models a blocked host transport context, six local dispatches, two counted
outbox drops and recovery/drain. Its timing bound is a virtual fixture bound,
not physical host/link-outage or product acceptance evidence.

359 of 426 obligations now have current workflow assignments and 67 remain
open. These links do not refresh historical assessment identities or promote
acceptance. Execution remains bound to actual recorded workflow results.


### Measurement and workflow references

A current workflow selector identifies a declared job and a source anchor in
the tracked test inventory. Confirm the job actually ran the applicable
fixture on the measured configuration before joining an execution result.
Retained historical workflow paths remain available for review when the
current assignment is open.

In a G1 campaign that uses reviewed resource-source pins, bind each measured
stack or pool and queue to its source SHA-256 in the plan's
`resource_sources.memory` and `resource_sources.queue` maps. The maps must
cover the entire measured inventory. A resource row from a different source
is refused even if its counter, campaign epoch and trace checksum are otherwise
consistent. Source matching preserves the connection to the recorded
instrumentation. Physical origin and authority still require independent
review.

### Discovery-only trace completeness

Source-only candidate records are retained as discovery work, not validated
source/test mappings. The forward trace now exposes their raw discovery link
and the reverse inventory keeps discovery source, design, test and workflow
roles separate. Deep trace pins discovery artifacts and reports open primary
workflow and native per-file definition-anchor review. A missing definition
anchor is a review task, not proof of missing functionality; source-only
links do not change the assessment or acceptance state. A declared primary
workflow also remains execution-not-joined when no workflow selector exists.

### Revision-bound trace refresh at 7313f483

The [obligation ledger](traceability-audit-7313f483.csv), [reverse artifact ledger](traceability-reverse-audit-7313f483.csv) and [summary](traceability-audit-7313f483-summary.json) record the exact pre-change main tree, 7313f483f1a0d4260bbe9ab1faddca5fc875d755. This is a structural screen of all 426 obligations and 2125 tracked artifacts, not completed semantic source review. It preserves historical assessments and does not change controlled acceptance. The audit branch additionally links CON-033 to the scoped Studio MDF 4.10 writer and separately pinned reader, with the two exact mdf-peer fixture selectors; no execution is joined. General interchange, loss mapping and independent acceptance remain open. Use the existing generators on the actual merge revision; these snapshots are historical and must not be used as live status.

### Follow-on review at e21dfb9b

The main branch advanced by two commits after the pinned 7313f483 audit. Those commits changed five files in the native recording, desktop and demonstration documentation scope; the historical ledgers remain pinned to their original tree. ADOPT-046 now includes the run-bound scalar recorder, desktop owner lifecycle and six exact additional unit selectors, including observed edge roles, missing legacy edge samples, rewritten/incomplete grant refusal and the distinction between declared network membership and observed endpoint evidence. Corrected the obsolete Studio body/power label. The completed-run fixture is synthetic; it does not demonstrate a live native run, raw bus capture, synchronized clocks or physical validation. Source identities and execution outcomes must be reconciled in the current generated register. CON-033's scoped MDF workflow is push/dispatch only, so the associated peer jobs are not established on this draft PR. No acceptance or historical review record was promoted.

### Follow-on review at 4420bdb5

Reconciled the audit branch with main at `4420bdb5e800edf3568874dd7a6fc5fe5d5805ef`. Retained main's more precise Studio label and the parallel sustained-acquisition implementation. ADOPT-046 and ADOPT-047 now explicitly trace the new sustained acquisition, recording, deterministic replay and host-only refusal fixtures. The `p01-host` workflow invokes the fixture module; the actual optional sustained native campaign is a separate manual workflow input. No actual execution is inferred. All 426 candidate IDs and their referenced paths were structurally checked against this main tree; no missing paths were found. 63 obligations still lack test artifacts, 66 lack primary workflow assignments and 66 lack selectors. The earlier full inventory remains a historical snapshot, not a current semantic review. No historical assessment or controlled acceptance is promoted.

### Configuration-bound assurance evidence packs

EVD-003 and EVD-003.1 now have specific candidate source and independent clause test mappings, rather than broad discovery-only paths. Four isolated host regressions passed on source blob `a932d9adbccbe0d55eec24c0e8f9e0be01508a95` and test blob `23f44f394f06f18eeff491e906ee36cc6aa979d0`, confirmed identical to the committed files. The reviewed source commit is `8391e25982ab507b07a6d9f0c981090e80dca619`. This is a scoped partial disposition; the actual domain work products, selected product configuration, assessor, independent conclusions and integrated execution remain open. No acceptance or certification is inferred. See [design](../profile-evidence-packs.md).

### Model recovery and hardware lifecycle trace increment

ADOPT-062 now traces the corrected native model deployment source, exact definition anchors and three host fixture selectors. The selected C executable passed on GCC and Clang with strict warnings and UBSan; the tested source/header/test blobs were checked against commit `4981b2c0d6eeffaf2d4520cc732206100c8dd356`. No durable device or production approval claim. ADOPT-010 now traces the existing dedicated hardware change evaluator, design and nine scoped host regressions. Those hardware lifecycle tests were inspected, not executed in this session. Vendor and physical qualification gates remain open. Both dispositions are PARTIAL.
