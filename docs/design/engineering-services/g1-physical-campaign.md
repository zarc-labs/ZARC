# G1 physical campaign evidence assessment

Candidate implementation for ZARC-RT-010, ZARC-RT-012, ZARC-RT-013,
ZARC-SVC-028 and ZARC-SVC-029. Requirement acceptance NOT RUN.

Use engineering.platform.physical_campaign.assessment with an externally
reviewed plan digest, independently acquired timing rows, and a physical
evidence package. The reviewer must verify the plan, artifact bytes, source
revision, board identity, workload, calibration and authorization before
relying on the arithmetic. The plan digest is not a signature or proof of
authority. Do not construct it from the supplied evidence at the trust boundary.

The timing trace uses canonical ASCII sequence,release_ns,completion_ns
lines, each ending in LF, starting at sequence zero. The measurement window
is half open; capture the last completion even if after the window. This
candidate supports one periodic benign task with an approved fixed period
and maximum positive release jitter. Independent acquisition must detect
all releases and completions, clock changes, resets and data loss.
A conservative uncertainty overlap is HOLD. Independent response-time
analysis remains a separate approval, not a WCET proof.

Record nonoverlapping flash/RAM allocations from the linker map and
approved available budgets, including reservations and full stack/pool
allocations. Verify runtime high-water trace covers the allocated stacks
and pools; the checker does not parse the linker map or measure the hardware.
For each allocated queue, use the actual lifetime/nominal campaign peak and
usable capacity; saturation is a separate RT-005 campaign.
Existing native queue metrics are an available source, not a physical verdict.

For each indicator domain record owner, unit, interval, tolerance, source
and independent sample timestamps, integer measurements, and loss count.
An unavailable allocated metric is HOLD with reason. A single comparison is supplemental; candidate PASS also requires a complete
stream of paired observations for every allocated interval. Continuous
instrumentation and independent verification remain target-dependent.

Reuse the default-denied observation catalog with the reviewed inventory
and policy. Verify product inventory completeness and authorization basis
externally; the catalog result remains REVIEW_REQUIRED.

Run candidate unit tests with PYTHONPATH=src:. python -m unittest
tests.platform.test_physical_campaign -v (on one shell line).
Fixtures are synthetic and never physical qualification evidence.

## Scoped profiling capture review (ADOPT-048 / RT-033)

The [matched profiling and normalized capture design](rt-033-profiling-comparison.md) documents the separate bounded development checker. It verifies declared trace identity, raw-byte digest, sample inventory, event order, loss/overflow and declared timestamp uncertainty. The four exact test selectors are linked under both ADOPT-048 and RT-033 in the [candidate implementation register](candidate-implementation-links.json). These fixtures do not replace the independently acquired full-window timing or physical resource evidence required above, and do not establish native provider translation fidelity, calibrated energy measurements or acceptance.

## Native capture and analysis tooling

The optional capture attached to zarc_zephyr_periodic records native release
and completion ticks with a fixed ring. Drain via the locked reader; any
overflow, overlapping release, invalid clock or failed completion latches a
fault. The internal tick stream is supplemental, not the independent clock
required by RT-010. The lab GPIO marker adapter is available; no physical pin or target workload
is selected here. The virtual test is discovered by the existing Twister job.

The resource header provides actual stack scanning and optional Zephyr slab
and thread execution statistics. A disabled feature is unavailable, not zero.
The target composition must explicitly allocate these features and budget
their overhead. Other physical indicator providers remain board-dependent.

The response_time_analysis module calculates a bounded fixed-priority
response-time recurrence for the stated single-core scheduling model.
It requires reviewed execution bounds, blocking and jitter and cannot
establish WCET or approve its own assumptions.

The retired offline streaming assessment command is preserved as a [historical script](https://github.com/zarc-labs/ZARC/blob/69bcacce7b4f9faa0a9d655793781e1e10d76ee9/tools/assess_g1_physical_campaign.py). It expects independently
acquired canonical timing CSV, plan and evidence JSON, a separately
reviewed plan digest and a principal established by the trusted caller.
A zero command exit only means no arithmetic HOLD, not qualification.

The CLI requires --indicators with one JSON object per line. Trace identity
is the SHA-256 of canonical sorted compact ASCII JSON rows with LF. Each
allocated indicator has exactly one pair per half-open sampling slot; unavailable
rows carry a reason and hold the result. Missing slots, invalid values and
nonzero loss counts cannot produce a candidate pass.

## Full-window resource reconciliation

RT-012 and RT-013 now require memory and queue JSON-lines traces as well as
their summaries. The reviewed plan supplies resource_interval_ns and
campaign_epoch. Each allocated high-water resource has a cumulative counter,
capacity, current use, source digest, loss count and sequence in each
half-open interval, plus a terminal snapshot at stop_ns. RAM/flash resource
identifiers are prefixed with the region and a dot; queue identifiers match
the plan. Counter decreases, epoch changes, capacity changes or lost records
cannot produce a candidate pass. The terminal counter must match the summary.
The acquisition source must measure peaks at mutation boundaries rather
than infer them from point samples; board-level integration remains open.
The command requires --memory-trace and --queue-trace.

## Authenticated plan decision

The CLI now requires --decision, --signature, --public-key and
--trusted-key-sha256 instead of a caller-entered plan digest. A detached
Ed25519 decision binds the full plan digest, target, configuration and
five requirement identities. The trust anchor must be provisioned
independently by the authorized owner, not taken from the evidence package.
The signed plan includes inventory, policy, workload, budgets and analysis
references. This authenticates the decision bytes, not the physical
measurements, reviewer role delegation or product acceptance. Tests use
ephemeral development keys; no production approval is created.

## Supporting artifact byte checks

Supply --workload, --configuration, --response-time-analysis,
--instrument-calibration, --linker-map and --separate-saturation-report.
The CLI checks actual file bytes against the corresponding SHA-256 values.
The reviewed response-time analysis input is JSON with schema
zarc.fixed-priority-response-input/1, task_id and tasks, using the
fixed-priority analyzer's task allocation fields. The selected task must
match the approved campaign period and deadline and bound release jitter.
A recomputed analysis HOLD also holds RT-010. This does not establish
the truth of execution bounds or independently approve the assumptions.
Calibration and saturation files are byte-checked, not semantically
certified, and must be inspected by the appropriate reviewer.

## Independent instrument edge reconciliation

The CLI additionally requires --instrument-edges, a normalized independent
instrument export, and instrument_edges_sha256 in the evidence record.
Rows are ASCII index,timestamp_ns,event,count with LF terminators. Index
starts at zero and increases by one per event. BEGIN is the approved
window start; RELEASE and COMPLETE identify mapped marker transitions for the selected
single outstanding task; END follows the last completion at or after the
window end. Count must be zero; the END count is the instrument loss total.
Clock reversals, unpaired edges, overlaps, missing end, sequence errors,
nonzero loss and digest mismatch refuse the result. The derived pairs must
exactly match the canonical timing CSV. No instrument model, physical
pin allocation or calibration is assumed by this parser. The actual device
export, normalization procedure, marker placement, instrumentation overhead
and loss reporting must be independently approved and physically verified.

## Native lab timing marker

The optional zarc_zephyr_periodic_attach_marker binding emits an active-high
release transition from timer expiry, and an inactive completion transition
from the actual worker completion boundary. The GPIO adapter in
zephyr_timing_marker.h configures a dedicated active-high local pin.
An approved direct GPIO driver must support bounded nonblocking ISR-safe
writes; an external bus expander is not suitable. Composition must establish
exclusive ownership, pin identity, overhead, and independent calibration.
A marker write failure, overlap, or stop with an outstanding release
latches capture loss. The stop cleanup transition is not a task completion.
The independent instrument normalization maps rising to RELEASE and falling
to COMPLETE for this adapter; the operator must reconcile target capture
faults and completion status before accepting an instrument trace.
The native simulation tests exercise marker transitions and failure
propagation via a fixture callback, not electrical behavior.

## Native ingress occupancy acquisition

The optional zephyr_measured_ingress.h binding instruments the selected
thread-context native slab/message-queue ingress. A nonwaiting mutex
serializes enqueue/dequeue/snapshot operations and retains the actual
queue high-water count, capacity, epoch, accepted, consumed and refused
counts after draining. Detectable native occupancy mismatches, counter
exhaustion or lock contention latch invalid evidence. Saturation requires
a separate instance or run; the peak cannot be silently reset.
The binding requires exclusive queue/slab ownership: a balanced bypass
between observations is not detectable, and direct access, blocking
receivers and ISR use are prohibited. The underlying uninstrumented API
remains unchanged. The Twister fixture exercises nominal and saturation
instances separately and checks detectable bypass invalidation. It is
virtual evidence only. Physical queue selection, all-route coverage,
mutex overhead, workload and actual nominal campaign remain open.

## Native indicator sampling

The dedicated observation-thread sampler uses a fixed allocation table and
fixed record ring. Per-metric IDs bind domain, owner, unit, source and
sampling interval to reviewed composition. Delayed polls count missing slots;
they never fabricate catch-up samples. Retention overflow drops the new
record and counts the loss. Invalid/unavailable readings retain explicit
reasons, not a valid zero. A latched fault ends sampling for that instance.
Retained records keep their individual reasons and may be drained for
disposition. Retain the fault and loss accounting with them. A replacement
uses fresh storage and a distinct owner-assigned epoch. Native probes expose stack high-water bytes,
slab peak blocks, thread execution cycles, task completion count and health
fault bits. CPU cycles are not utilization. The target must select native
features and unit conversions, schedule the separate observation owner,
provide admitted bounded drivers for remaining domains, and allocate
observation overhead and export resources. The virtual tests are not
physical correlation evidence. A valid snapshot does not imply health.


## Target placement binding

For a G1 campaign whose reviewed plan includes target placement, record a
`placement` object containing `board_serial`, `firmware_sha256` and the
selected `services`. Pass the original UTF-8 bytes of the independently
retained `zarc.g1-target-placement-observation/1` record as
`placement_observation`. The observation carries the expected target, source
commit, configuration SHA-256, board serial, deployed firmware SHA-256 and
complete observed service list. It also identifies the reviewed plan SHA-256,
campaign epoch, start and stop times. The evidence record carries
`placement_observation_sha256`.

The assessor verifies the observation bytes and refuses wrong-target,
wrong-build, missing or different service placement before it evaluates the
timing and allocation measurements. Legacy campaigns without a placement
allocation report placement as NOT ASSESSED. The retained record must still
be traced to the physical target and reviewed by the independent owner.


## Runnable allocation response-time projection

The optional `analyze_runnable_manifest` entry in the existing response-time
analysis module derives tasks from a validated, independently pinned runnable
allocation manifest and a separately pinned, complete jitter inventory.
It admits only periodic thread allocations with unique nonnegative priorities
in the selected fully preemptive, lower-number-is-higher-priority single-core
model. Unsupported contexts, missing bounds and incompatible deadlines are
refused rather than omitted. The resulting digest-bound record retains the
projected task list, input identities and unchanged PASS/HOLD analysis.
Allocated CPU and blocking bounds are assumptions, not measured WCET or proof
of the native scheduling model. Independent interference and physical review
remain required; acceptance remains NOT RUN. Run
`PYTHONPATH=src:. python -m unittest tests.platform.test_runnable_response_analysis -v`.
