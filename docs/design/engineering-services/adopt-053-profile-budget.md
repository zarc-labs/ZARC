# ZARC-ADOPT-053: configuration-specific profile resource budgets

Candidate software implementation for CMP-030, scope P, gate G2. The frozen
requirement calls for workload-derived startup, RAM, flash, CPU, latency,
jitter, energy and headroom budgets before profile admission. This candidate
provides a deterministic fail-closed evaluator and machine-readable result,
not an approved product budget or physical qualification.

## Inputs and verdict

The plan schema is `zarc.profile-budget/1`: profile and target identifiers,
configuration and workload SHA-256 identities, and a metric mapping. Every
metric must either have an allocation (applicable true, owner, unit, limit,
measurement method) or an explicit accountable exclusion (applicable false,
owner, reason). Missing allocations block. Units are ns for timing, bytes for
RAM/flash, ppm for CPU/headroom, and microjoules for energy. Headroom is a
minimum; other limits are maxima. The intended workload owner supplies actual
limits and methods; no default limits are represented as approved.

RAM/flash additionally carry regression baseline configuration/artifact
digests, byte count and maximum permitted growth in the plan. A separate
approval record (`zarc.profile-budget-approval/1`) binds the canonical plan
digest, decision, approver and record identity. Missing, rejected or
mismatched approval blocks. A measurement envelope
(`zarc.profile-budget-measurements/1`) binds the same plan, configuration,
workload and target. Records contain a metric, unit, approved method,
environment, artifact digest and conservative integer lower/upper bounds.

Measurements crossing a limit are uncertain; proved violations are exceeded.
Startup, latency, jitter and energy require physical evidence for an otherwise
within-budget candidate; HOST/SIL cannot establish their physical bounds.
Size regression is assessed separately and can block even when the absolute
allocation is met. An entirely excluded plan cannot return a candidate pass.
The output retains every metric and its disposition; a SHA-256 covers the
canonical result. A declared physical observation or approval is not proof of
authenticity. Independent approval, instrument calibration, raw evidence
provenance, admitted workload and real hardware remain outside this evaluator.

## CLI and verification

Run from the checkout with `PYTHONPATH=src:.`:

    python -m engineering.platform.profile_budget --plan PLAN.json --plan-sha256 PLAN_PIN \
      --approval APPROVAL.json --approval-sha256 APPROVAL_PIN \
      --measurements MEASUREMENTS.json --measurements-sha256 MEASUREMENT_PIN

File pins are SHA-256 of exact input bytes. Approval/measurement plan
references use the canonical JSON digest returned by fingerprint, not the
file digest. Optional absent approval or observations yield a blocked result.
Exit 0 means candidate within supplied bounds, 1 means blocked/exceeded, and
2 indicates malformed or mismatched input. CI can use this exit status with
its actual measured size artifacts; the existing engineering-services test
discovery runs the synthetic regressions. Real profile measurements and
approved baseline artifacts must still be provided by the platform owner.

Tests: `python -m unittest tests.engineering_services.test_profile_budget -v`.
Synthetic fixtures demonstrate the evaluator only. No actual product approval,
physical qualification, deployment authority or requirement acceptance is
asserted. Acceptance remains NOT RUN.
